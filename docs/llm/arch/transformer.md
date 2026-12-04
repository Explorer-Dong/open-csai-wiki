---
title: Transformer 与基础组件
---

> [!tip]
>
> 推荐结合交互式可视化工具理解数据流向：[Transformer Explainer](https://poloclub.github.io/transformer-explainer/) 。

现代大语言模型普遍基于 Transformer 架构。以短序列「我 喜欢 AI」进行自回归预测为例：输入文本首先经 Tokenizer 切分为 token ID，查表转化为连续向量并注入位置信息，再依次穿过带因果掩码的注意力层与前馈网络，最终在输出头预测下一个 token 的概率分布。下面从语言建模的演化出发，系统拆解输入表示、Transformer 核心结构、架构变体与高效长上下文优化。

## 语言模型演化

语言模型的核心目标是估计文本序列的联合概率分布，或根据已有上下文预测下一个 token。给定序列 $x_1, x_2, \ldots, x_n$，自回归语言模型通过链式法则分解概率，并以交叉熵损失进行优化，常用困惑度 (Perplexity, PPL) 衡量平均预测能力：

$$
p(x_1, \ldots, x_n) = \prod_{t=1}^{n} p(x_t \mid x_{<t}), \qquad
\mathcal{L} = -\frac{1}{n} \sum_{t=1}^{n} \log p_\theta(x_t \mid x_{<t}), \qquad
\text{PPL} = \exp(\mathcal{L})
$$

从统计建模到并行自注意力，语言建模经历了以下关键阶段：

| 阶段 | 核心机制与贡献 | 主要局限 | 对现代 LLM 的影响 |
| :-- | :-- | :-- | :-- |
| n-gram | 用前 $n-1$ 个词的条件频率预测下一词 | 上下文窗口固定、数据稀疏严重 | 确立了 Next-Token Prediction 的基本目标 |
| Word2Vec / GloVe | 通过 Skip-gram、CBOW 或共现分解建立连续语义空间 | 静态词向量，无法区分一词多义 | 证明离散符号可映射至低维连续向量空间 |
| RNN / LSTM / GRU | 引入隐藏状态递推与门控机制处理变长序列 | 必须沿时间步串行计算，长距离梯度衰减 | 形成上下文状态传递思路 |
| Seq2Seq + Attention | 解码器在每步动态检索编码器各位置表示 | 早期多与 RNN 绑定，仍受串行约束 | 解决了定长向量信息瓶颈 |
| ELMo | 基于双向 LSTM 生成上下文相关动态表示 | 架构并行度与规模扩展受限 | 开启大规模预训练表征路线 |
| Transformer | 以纯自注意力替代循环结构，全序列并行交互 | 标准自注意力复杂度随序列长度平方增长 | 成为大语言模型的主流基座架构 |

在 [基于 RNN 的文本生成](../../base/ai/natural-language-processing/text-generation.md) 时代，串行计算极大限制了 GPU 并行利用率。[*Attention Is All You Need*](https://arxiv.org/abs/1706.03762) 提出的 Transformer 允许任意两个位置直接交互，加之自回归语言建模目标统一了续写、对话、代码与工具调用接口，使其成为大模型规模化的核心基座。

## 输入表示：Tokenizer 与 Embedding

### Tokenizer 与子词切分

模型无法直接处理原始字符串，必须借助 Tokenizer 将文本映射为整数 token ID 序列。按字符切分会导致序列过长，按整词切分又会产生大量未登录词，因此现代模型普遍采用子词切分算法：

- **BPE (Byte Pair Encoding)**：从字符或字节出发，迭代合并语料中相邻共现频率最高的符号对 $\arg\max_{(x,y)} \operatorname{freq}(x,y)$ 直到达到词表上限（[Sennrich 等人](https://arxiv.org/abs/1508.07909) ）。GPT 系列采用 Byte-level BPE（[论文](https://arxiv.org/abs/1909.03341) ），以 256 个字节作为基础词表，彻底消除了未知 token。
- **WordPiece**：优先合并互信息增益最高的符号对 $\frac{\operatorname{freq}(a,b)}{\operatorname{freq}(a)\operatorname{freq}(b)}$，编码时执行最长子串匹配（如 BERT）。
- **Unigram 与 SentencePiece**：从大词表出发自顶向下剪枝删除对语言模型损失影响最小的子词，并用 Viterbi 算法求最优切分（[Unigram 论文](https://arxiv.org/abs/1804.10959) ）；[SentencePiece](https://arxiv.org/abs/1808.06226) 直接在 Unicode 层面以特殊符号标记词首空格，不依赖特定语言分词器。

因为每个 token ID 绑定词表对应的 embedding 行与输出权重，Tokenizer 与模型权重必须严格配套。训练或部署时还应统一通过 `apply_chat_template` 注入 BOS、EOS 及对话角色分隔符（如 `<|im_start|>`），避免手工拼接模板导致多轮边界错位或静态长度预算估算失真。

### Embedding 与向量空间

词嵌入表本质上是一个形状为 `(vocab_size, hidden_size)` 的可训练查表矩阵 $E$，部分模型会将输入词嵌入矩阵与输出 LM Head 共享权重 (Tied Weights) 以减少参数量（[Press 与 Wolf](https://arxiv.org/abs/1608.05859) ）。当微调需要新增领域特殊标记（如 `<|tool|>`）时，必须同步扩展词表与模型 Embedding 表，并用已有向量均值初始化新行，确保梯度正常更新且不发生越界：

```python
old_vocab = len(model.get_input_embeddings().weight)
model.resize_token_embeddings(len(tokenizer))

with torch.no_grad():
    emb = model.get_input_embeddings().weight
    emb[old_vocab:] = emb[:old_vocab].mean(dim=0)
```

需要区分词级嵌入与语义检索中的句级向量：后者通常由双塔或 Encoder 模型通过对比学习训练（如 [Sentence-BERT](https://arxiv.org/abs/1908.10084) ），计算余弦相似度或点积前必须保持与训练时一致的 L2 归一化设置。

## Transformer 核心结构

### 数据流向与张量形状

原始 Transformer 由堆叠的编码器块与解码器块组成，现代生成式大模型则主要沿用解码器堆叠结构。每个 Block 内部由「归一化 -> 注意力子层 -> 残差连接」与「归一化 -> 前馈网络子层 -> 残差连接」构成：

<img src="https://cdn.dwj601.cn/images/20250512083359691.jpg" alt="Transformer 模型架构" style="zoom: 50%;" />

```mermaid
flowchart TD
    A[Input Token IDs] --> B[Token Embedding]
    B --> C[Positional Encoding]
    C --> D[Transformer Block x L]
    D --> E[LM Head]
    E --> F[Next-Token Logits]

    subgraph D[Transformer Block]
        direction LR
        D1[Norm] --> D2[Attention]
        D2 --> D3[Norm]
        D3 --> D4[FFN]
    end
```

设 Batch Size 为 $B$，序列长度为 $S$，隐藏维度为 $H$，注意力头数为 $A$，单头维度为 $d_h = H / A$。输入经 Embedding 后得到 $X \in \mathbb{R}^{B \times S \times H}$，在注意力层投影为 $Q, K, V \in \mathbb{R}^{B \times A \times S \times d_h}$，生成的注意力分数矩阵形状为 $QK^\top \in \mathbb{R}^{B \times A \times S \times S}$。

### 注意力机制与因果掩码

缩放点积注意力 (Scaled Dot-Product Attention) 通过查询 $Q$ 与键 $K$ 的相似度对值 $V$ 进行加权聚合，除以 $\sqrt{d_k}$ 以防止高维点积方差过大导致 Softmax 梯度饱和：

$$
\operatorname{Attention}(Q, K, V) = \operatorname{softmax}\left(\frac{QK^\top}{\sqrt{d_k}}\right)V
$$

多头注意力 (Multi-Head Attention, MHA) 将表示切分到 $A$ 个独立子空间并行计算后再经 $W^O$ 融合：

$$
\operatorname{MHA}(X) = \operatorname{Concat}(\operatorname{head}_1, \ldots, \operatorname{head}_A) W^O, \qquad
\operatorname{head}_i = \operatorname{Attention}(Q W_i^Q, K W_i^K, V W_i^V)
$$

在自回归解码中，位置 $i$ 只能注意 $j \le i$ 的历史位置，因此需在 Softmax 之前通过上三角掩码 (Causal Mask) 将未来位置置为 $-\infty$：

```python
import math
import torch
import torch.nn.functional as F

def scaled_dot_product_attention(q, k, v, causal=False):
    # q, k, v: [B, A, S, Dh]
    scores = q @ k.transpose(-2, -1) / math.sqrt(q.size(-1))
    if causal:
        s = q.size(-2)
        mask = torch.triu(torch.ones(s, s, device=q.device, dtype=torch.bool), diagonal=1)
        scores = scores.masked_fill(mask, float("-inf"))
    weights = F.softmax(scores, dim=-1)
    return weights @ v
```

而在 Encoder-Decoder 或部分多模态模型中，还会使用 Cross Attention，令 $Q$ 来自解码器而 $K, V$ 来自编码器，实现跨序列条件对齐。

### 前馈网络、归一化与参数估算

- **FFN 与门控激活**：每个 Block 内的前馈网络对各位置独立进行非线性变换。现代大模型普遍将传统两层 ReLU/GELU FFN 替换为 SwiGLU，引入门控投影提升表达能力：

$$
\operatorname{SwiGLU}(x) = \left(\operatorname{SiLU}(x W_g) \odot x W_u\right) W_d
$$

- **归一化与残差**：残差连接缩短了反向传播的梯度路径。现代架构多采用 Pre-LN（在子层前归一化）以及去掉均值平移的 RMSNorm 以提升深层训练稳定性；超大规模预训练通常也会大幅降低或关闭 Dropout。
- **参数量与计算瓶颈**：设词表大小为 $V$，层数为 $L$，FFN 中间维度为 $I$。Embedding 占 $VH$ 参数；每层注意力占约 $4H^2$ 参数；SwiGLU FFN 占约 $3HI$ 参数（当 $I \approx 4H$ 时，FFN 参数量显著高于注意力投影，这也是 [MoE](./moe.md) 优先稀疏化 FFN 的原因）。计算复杂度方面，投影层约为 $O(B S H^2)$，注意力分数矩阵约为 $O(B S^2 H)$，长上下文下二次项 $S^2$ 会迅速成为训练与 Prefill 的主要瓶颈。

## 架构变体：Encoder 与 Decoder-only

根据注意力可见范围与组件组合方式，Transformer 衍生出三条主要技术路线：

| 路线 | 结构特点 | 训练目标 | 典型适用场景 | 代表模型 |
| :-- | :-- | :-- | :-- | :-- |
| Encoder-only | 双向注意力，每个位置可见完整上下文 | 掩码语言模型 (MLM) | 文本分类、命名实体识别、语义检索 | BERT、RoBERTa |
| Decoder-only | 因果注意力，每个位置仅见左侧前缀 | 自回归 Next-Token 预测 | 对话、续写、代码生成、Agent 工具调用 | GPT、LLaMA、Qwen、DeepSeek |
| Encoder-Decoder | 双向编码输入 + 交叉注意力因果解码 | Seq2Seq / Span 还原 | 机器翻译、摘要、文本改写 | T5、BART |

### Encoder 与语义表征

BERT 类编码器采用掩码语言模型 (MLM) 优化被遮蔽位置集合 $\mathcal{M}$ 的重构概率：

$$
\mathcal{L}_{\text{MLM}} = -\sum_{t \in \mathcal{M}} \log p_\theta(x_t \mid x_{\setminus \mathcal{M}})
$$

由于双向结构能够聚合全局语义，Encoder 在理解、重排与检索场景中效率极高。需要注意的是，普通 Decoder-only 模型的末位 token 向量偏重于预测下一词，未经句向量对比微调直接用于语义检索效果往往不佳。

### Decoder-only 与对话微调

Decoder-only 在训练时将 `input_ids` 右移一位作为目标标签，通过因果掩码并行计算全序列交叉熵损失。在多轮对话或指令微调中，通常需要将系统提示词与用户输入对应的标签位置置为 `-100`，使梯度仅作用于助手回复片段：

```python
shift_inputs = input_ids[..., :-1]
shift_labels = input_ids[..., 1:].clone()
shift_labels[non_assistant_mask[..., 1:]] = -100
logits = model(shift_inputs).logits
loss = F.cross_entropy(logits.view(-1, vocab_size), shift_labels.view(-1), ignore_index=-100)
```

## 高效架构与长上下文

### 位置编码演化与长度外推

自注意力计算本身具有排列不变性，必须通过位置编码注入序列顺序：

- **绝对与正弦位置编码**：早期的可学习绝对位置向量 (GPT-2) 仅覆盖预设 `max_len`，超长无法直接外推；原始正弦位置编码虽无额外参数，但在超出训练长度后仍会因未见频率组合而退化。
- **ALiBi**：直接在注意力分数中施加随相对距离 $i - j$ 线性衰减的惩罚项 $\operatorname{score}_{ij}^{(h)} = \frac{q_i k_j^\top}{\sqrt{d}} - m_h(i - j)$，无需额外参数且外推表现平滑（[ALiBi 论文](https://arxiv.org/abs/2108.12409) ）。
- **RoPE (Rotary Position Embedding)**：通过对相邻二维分量施加位置相关的旋转矩阵 $R_m$，使 $Q$、$K$ 内积自然只依赖相对距离 $m - n$：

$$
\begin{bmatrix} x'_{2i} \\ x'_{2i+1} \end{bmatrix} =
\begin{bmatrix} \cos m\theta_i & -\sin m\theta_i \\ \sin m\theta_i & \cos m\theta_i \end{bmatrix}
\begin{bmatrix} x_{2i} \\ x_{2i+1} \end{bmatrix}, \qquad
\langle R_m q, R_n k \rangle = \langle R_{m-n} q, k \rangle
$$

当需要将模型原生上下文窗口（如 4K）外推至更长长度（如 32K）时，直接推理会使超限位置落入未训练过的旋转角度区间。工程上常采用 NTK-aware scaling、[YaRN](https://arxiv.org/abs/2309.00071) 等方法调整基频 $\theta_i$，并必须结合长上下文数据继续训练及短、中、长三档评测，确认没有破坏短文本基础能力。

### 注意力效率与 KV Cache 压缩

训练、Prefill 与 Decode 阶段的性能瓶颈各不相同：

- **IO 感知精确注意力 (FlashAttention)**：标准注意力需反复在 HBM 与片上 SRAM 间读写 $O(n^2)$ 大小的中间矩阵；FlashAttention 通过分块计算 (Tiling) 与在线 Softmax 融合算子，在不改变数学结果的前提下显著降低显存占用并提升吞吐。
- **MHA、MQA、GQA 与 MLA**：自回归推理每生成一个新 token 都需读取历史所有层的 KV Cache，其显存占用近似为：

$$
\text{KV Bytes} \approx 2 \times L \times B \times S \times H_{kv} \times d_h \times \text{bytes}
$$

为了缓解长上下文与高并发下的显存带宽压力，架构设计从独立头 (MHA) 演进到全共享单组键值 (MQA)、分组共享 (GQA)，以及通过低维潜在向量压缩键值缓存的多头潜在注意力（MLA，如 DeepSeek 系列）：

| 机制 | K/V 头共享方式 | 优点 | 取舍与代价 |
| :-- | :-- | :-- | :-- |
| MHA | 每个 Q 头独立对应一对 K/V 头 | 表达能力最强 | KV Cache 显存与带宽开销最大 |
| MQA | 全部 Q 头共享单一组 K/V 头 | 缓存压缩最极致 | 大规模训练下可能出现质量损失 |
| GQA | 将 Q 头分组，组内共享 K/V 头 | 兼顾生成质量与推理吞吐 | 需权衡分组数量 |
| MLA | 将 K/V 压缩为低维潜在表示缓存 | 大幅降低长上下文显存占用 | 投影与结构实现更复杂 |

### 长上下文挑战与非标准路线

配置文件中的 `max_position_embeddings` 仅代表输入长度上限，并不等价于模型能稳定利用全部信息。长文本评测常观察到「Lost in the Middle」现象——模型对序列首尾信息召回率高，而对中段关键事实注意力明显衰减。缓解路径除 RoPE 缩放、滑动窗口注意力 (Sliding Window Attention) 与全局-局部稀疏注意力（如 Longformer、BigBird）外，工程上常结合 PagedAttention 分页缓存与 [RAG](../app/rag.md) 外部检索协同控制上下文长度。

此外，Mamba (Selective State Space Model)、RWKV 与线性注意力等非标准路线尝试消除 $O(n^2)$ 复杂度，将长序列推理推向线性复杂度；但在通用多步推理、强精确回忆与生态成熟度上，现代主流基座模型仍以 Transformer 及其稀疏/高效变体为核心。系统侧推理优化与投机解码详见 [推理优化](../inference/optimization.md) 。

## 常见误区与参考资料

| 误区 | 更准确的理解 |
| :-- | :-- |
| 注意力权重可以直接解释模型因果推理 | 权重反映信息聚合路径，不等同于人类可理解的因果归因 |
| FlashAttention 改变了模型结构或精度 | 它是精确注意力的硬件 IO 优化实现，数学输出等价 |
| KV Cache 能加快训练速度 | KV Cache 用于自回归 Decode 阶段复用历史状态，训练阶段并行计算全序列 |
| 只要修改 RoPE 配置就能获得长上下文能力 | 必须配合长文本训练配方、显存管理与跨位置评测验证 |

- [Attention Is All You Need](https://arxiv.org/abs/1706.03762)
- [RoFormer: Enhanced Transformer with Rotary Position Embedding](https://arxiv.org/abs/2104.09864)
- [FlashAttention: Fast and Memory-Efficient Exact Attention with IO-Awareness](https://arxiv.org/abs/2205.14135)
- [Fast Transformer Decoding: One Write-Head is All You Need](https://arxiv.org/abs/1911.02150)
- [Mamba: Linear-Time Sequence Modeling with Selective State Spaces](https://arxiv.org/abs/2312.00752)
- [The Illustrated Transformer](https://jalammar.github.io/illustrated-transformer/)
- [Transformer Model Tutorial in PyTorch: From Theory to Code](https://www.datacamp.com/tutorial/building-a-transformer-with-py-torch)
- [hyunwoongko/transformer](https://github.com/hyunwoongko/transformer)
