---
title: 预训练
---

预训练 (Pre-training) 利用大规模、跨领域语料优化统一的语言建模目标，使模型率先掌握语言规律、知识表征、代码模式与上下文学习能力，随后再进入 [有监督微调](./sft.md) 、[强化学习](./rl.md) 或 [蒸馏](./distillation.md) 。这一阶段决定了模型的能力基底，后续对齐阶段则主要塑造成品模型的交互方式与边界。

## 训练流程与符号约定

以 Decoder-only 模型为例，一次完整的预训练数据流如下：

```mermaid
flowchart LR
    A[原始语料] --> B[清洗与去重]
    B --> C[Tokenize 与 Packing]
    C --> D[Next-Token Loss]
    D --> E[反向传播与梯度更新]
    E --> F[验证与检查点保存]
```

工程落地前建议先以小模型和少量样本核对四项基础正确性：相邻 token 的标签右移 (Label Shift) 正确、padding 位不参与损失计算、训练 loss 正常收敛以及检查点可完整恢复续训；随后再叠加混合精度、梯度累积与分布式并行。

下表符号约定贯穿下文：

| 符号 | 含义 | 典型形状 |
| :-- | :-- | :-- |
| $B$ | Micro-batch 中的序列数 | 标量 |
| $S$ | 经 padding 或 packing 对齐后的序列长度 | 标量 |
| $V$ | Tokenizer 词表大小 | 标量 |
| $H$ | 模型隐藏维度 | 标量 |
| $X$ | Token ID 张量 | $[B, S]$ |
| $M$ | 有效 token 掩码（0 或 1） | $[B, S]$ |
| $E$ | Token Embedding | $[B, S, H]$ |
| $Z$ | 模型输出 logits | $[B, S, V]$ |

## 阶段意义

传统自然语言处理需要为分类、抽取、翻译等不同任务设计各自的特征和输出头。预训练把任务适配统一改写为「先学习通用条件概率分布，再通过少量数据激活特定行为」：

- **语言与知识获取**：从大规模连续文本中吸收语法、语义、事实共现与篇章结构。
- **统一生成接口**：对话、代码补全与工具调用均可表达为条件 token 生成。
- **跨任务迁移**：同一基座模型可通过提示词或轻量化微调服务多样化下游需求。

自回归生成模型普遍采用 Decoder-only 目标，原因在于训练与推理共享完全相同的条件概率分解形式，数据构造链路也更直接。

## 自回归语言建模

### 从 Logits 到 Token Loss

对输入 $X \in \mathbb{N}^{B \times S}$，模型输出 $Z = f_\theta(X) \in \mathbb{R}^{B \times S \times V}$。位置 $(b, t)$ 的词表概率分布为：

$$
P_{b,t,v} = \operatorname{softmax}(Z_{b,t,:})_v = \frac{\exp Z_{b,t,v}}{\sum_{u=1}^{V} \exp Z_{b,t,u}}, \qquad P \in \mathbb{R}^{B \times S \times V}
$$

自回归训练使用位置 $t$ 的 logits 预测位置 $t + 1$ 的真实 token。参与计算交叉熵的对齐张量为：

$$
Z^{\text{pred}} = Z[:, 0:S-1, :] \in \mathbb{R}^{B \times (S-1) \times V}, \qquad
Y = X[:, 1:S] \in \mathbb{N}^{B \times (S-1)}, \qquad
M^{\text{loss}} \in \{0, 1\}^{B \times (S-1)}
$$

单个位置的负对数似然与全批次带掩码平均交叉熵如下：

$$
\ell_{b,t} = -\log P_{b,t,Y_{b,t}} = -Z^{\text{pred}}_{b,t,Y_{b,t}} + \log \sum_{v=1}^{V} \exp Z^{\text{pred}}_{b,t,v}
$$

$$
\mathcal{L}_{\text{CLM}} = \frac{\sum_{b=1}^{B} \sum_{t=1}^{S-1} M^{\text{loss}}_{b,t} \ell_{b,t}}{\sum_{b=1}^{B} \sum_{t=1}^{S-1} M^{\text{loss}}_{b,t}}
$$

分母必须按有效 token 数归一化，而不能固定写死为 $B(S - 1)$，否则不同的 padding 比例会直接改变梯度尺度。代码中常通过 `ignore_index=-100` 屏蔽无效位置：

```python
import torch.nn.functional as F

def causal_lm_loss(model, input_ids, labels):
    # input_ids, labels: [B, S]；无效位置为 -100
    logits = model(input_ids).logits               # [B, S, V]
    shift_logits = logits[:, :-1, :].contiguous()  # [B, S-1, V]
    shift_labels = labels[:, 1:].contiguous()      # [B, S-1]
    return F.cross_entropy(
        shift_logits.view(-1, shift_logits.size(-1)),
        shift_labels.view(-1),
        ignore_index=-100,
    )
```

实现时需重点避免两类隐蔽错误：一是标签未右移导致模型直接读取当前答案；二是文档拼接后未屏蔽跨文档边界，让上一篇结尾去预测下一篇开头。

### 困惑度与可比性

按自然对数计算交叉熵时，困惑度定义为 $\operatorname{PPL} = \exp(\mathcal{L}_{\text{CLM}})$。困惑度仅在 Tokenizer、验证集、切块长度与掩码口径完全一致时才具备可比性；词表不同的模型会把同一文本切出不同 token 数，不可直接横向比较 PPL。

## 其他预训练目标

| 目标 | 常见架构 | 计算位置 | 主要适用场景 |
| :-- | :-- | :-- | :-- |
| Causal Language Modeling (CLM) | Decoder-only | 所有有效 next-token 位置 | 通用生成、对话、代码 |
| Masked Language Modeling (MLM) | Encoder-only | 被掩蔽位置集合 $\mathcal{M}$ | 语义表征、分类、抽取 |
| Span Corruption / Denoising | Encoder-Decoder | 解码器目标片段位置 | 翻译、摘要、文本改写 |

其中 MLM 仅对被遮盖位置 $\mathcal{M}$ 计算交叉熵损失：

$$
\mathcal{L}_{\text{MLM}} = -\frac{1}{\sum_{b,t} M^{\text{MLM}}_{b,t}} \sum_{b,t} M^{\text{MLM}}_{b,t} \log P_{b,t,X^{\text{original}}_{b,t}}
$$

## 数据配方与 Packing

预训练语料通常由网页、书籍、论文、代码、数学及多语种语料混合而成。设第 $k$ 类来源的采样权重为 $w_k \ge 0$（满足 $\sum_k w_k = 1$），则实际训练分布为 $p_{\text{train}}(x) = \sum_{k=1}^{K} w_k p_k(x)$。重复过采样某类来源会显著提高其梯度占比与记忆风险，因此需要结合分领域验证集动态调整，完整清洗、去重与污染检查流程见 [数据管线](../data/pipeline.md) 。

为了减少定长序列中的 padding 浪费，常将多篇短文档打包 (Packing) 为长度 $S$ 的连续序列。当要求文档之间完全隔离时，必须构造块对角因果注意力掩码 $A \in \{0, 1\}^{B \times S \times S}$ 并明确插入 EOS 分隔标记，防止跨文档注意力泄漏。

## 优化与规模化

现代 Decoder-only 主线（如 LLaMA 等）通常在 [Transformer 架构](../arch/transformer.md) 基础上结合 RoPE、RMSNorm、SwiGLU 与 GQA/MoE 等设计，并配套 AdamW、学习率 Warmup 与 Cosine/WSD 衰减、梯度裁剪、混合精度及激活检查点。单步全局有效 token 数为：

$$
N_{\text{token}} = N_{\text{DP}} \times B_{\text{micro}} \times N_{\text{acc}} \times \overline{S}_{\text{valid}}
$$

其中 $N_{\text{DP}}$ 为数据并行副本数，$N_{\text{acc}}$ 为梯度累积步数。大规模训练还需保存数据游标与随机数状态以实现断点续训，并按集群规模引入 [分布式训练](./distributed.md) 。

## 持续预训练

持续预训练 (Continued Pre-training, CPT) 在已有基座模型上继续喂入医学、法律、代码或长上下文等连续语料，从而以较低成本注入专业分布与术语（[持续预训练策略研究](https://arxiv.org/abs/2403.08763) ）。设领域语料分布为 $p_d$、通用重放分布为 $p_g$、混合比例为 $\alpha$，其目标为：

$$
\mathcal{L}_{\text{CPT}} = \alpha\,\mathbb{E}_{x \sim p_d}[\mathcal{L}_{\text{CLM}}(x)] + (1 - \alpha)\,\mathbb{E}_{x \sim p_g}[\mathcal{L}_{\text{CLM}}(x)]
$$

以法律领域持续预训练为例：固定总 token 预算后，可分别对照纯领域、领域与通用 3:1 及 1:1 配方，同步监测法律问答、法律建模 loss 与通用基准表现。若仅见法律 loss 下降而通用能力明显回退，说明出现了灾难性遗忘，通常需提高通用重放比例、降低学习率或提前截断步数；且持续预训练本身不负责指令格式与安全拒答，仍需衔接后续 SFT 阶段。

## 故障定位与常见误区

| 现象 | 优先检查方向 |
| :-- | :-- |
| Loss 极快趋近于 0 | 标签是否忘记右移、语料是否存在大量未去重复制样本 |
| Loss 长期不下降 | Label Shift、学习率设置、梯度累积与 Tokenizer 解码一致度 |
| Loss 正常但生成乱码 | 词表或特殊 token 版本错配、半精度溢出、检查点加载故障 |
| PPL 下降但下游任务无改善 | 训练语料未覆盖目标能力、评测需要后训练格式对齐 |
| 多卡结果显著偏离单卡 | Loss 分母是否全局汇总、Sampler 分片是否重复、梯度同步是否生效 |

- **误区纠正**：语料数量增加并不必然带来能力跃升，去重与污染控制同样重要；且对于长度为 $S$ 的片段，片内仅存在 $S - 1$ 个有效的 Next-Token 监督位置。

## 演化路线

| 时间 | 代表工作 | 架构 | 关键贡献 |
| :-- | :-- | :-- | :-- |
| 2018 | [ELMo](https://arxiv.org/abs/1802.05365) | BiLSTM | 上下文相关动态词表示 |
| 2018 | [GPT](https://cdn.openai.com/research-covers/language-unsupervised/language_understanding_paper.pdf) | Decoder-only | 生成式无监督预训练 |
| 2018 | [BERT](https://arxiv.org/abs/1810.04805) | Encoder-only | 双向掩码语言建模 |
| 2019 | [RoBERTa](https://arxiv.org/abs/1907.11692) | Encoder-only | 动态掩码与大规模预训练配方优化 |
| 2019 | [T5](https://arxiv.org/abs/1910.10683) | Encoder-Decoder | Text-to-Text 统一建模范式 |
| 2019 | [BART](https://arxiv.org/abs/1910.13461) | Encoder-Decoder | 去噪自编码生成预训练 |
| 2020 | [GPT-3](https://arxiv.org/abs/2005.14165) | Decoder-only | 大规模上下文学习与少样本泛化 |
| 2023 | [LLaMA](https://arxiv.org/abs/2302.13971) | Decoder-only | 高效开放权重基座架构主线 |
