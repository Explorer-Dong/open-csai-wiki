---
title: Scaling Law
---

训练千亿参数级别的大模型成本极高，一旦参数规模与训练数据配比失衡，就会造成严重算力浪费：参数过多而 token 不足会导致模型欠拟合，数据极多而参数过小则会受限于模型容量上限。扩展定律 (Scaling Law) 通过经验公式刻画模型损失与参数量、数据量及计算量之间的定量关系，为大规模训练预算分配提供可预测的依据。

## 基本变量与计算预算

扩展定律主要考察以下四个核心变量：

| 符号 | 含义 | 说明 |
| :-- | :-- | :-- |
| $N$ | 模型参数量 | 通常指非 embedding 参数或总参数（需统一统计口径） |
| $D$ | 训练 token 数 | 经 Tokenizer 编码与去重后的实际训练 token 总量 |
| $C$ | 训练计算量 | 通常以浮点运算次数 (FLOPs) 度量 |
| $L$ | 交叉熵损失 | 通常取独立验证集上的预测损失 |

对于 Dense Transformer 模型，单次前向传播约需 $2ND$ FLOPs，反向传播约为前向的两倍，因此完整训练计算量可近似估算为：

$$
C \approx 6ND
$$

该近似式忽略了 Embedding、注意力二次项、激活重计算与跨卡通信等细节，但在早期预算规划阶段足以提供量级参考。

## Kaplan 与 Chinchilla Scaling Law

### Kaplan Scaling Law

Kaplan 等人系统验证了在未触及瓶颈的区间内，验证集交叉熵损失 $L$ 随参数量 $N$、数据量 $D$ 和计算量 $C$ 呈幂律下降：

$$
L(N, D, C) = L_\infty + a N^{-\alpha} + b D^{-\beta} + c C^{-\gamma}
$$

其中 $L_\infty$ 为语料本身的不可约熵。在双对数坐标系下，幂律关系呈近似直线（如 $\log L \approx \log a - \alpha \log N$），这使得研究者能够先通过小规模模型实验拟合曲线，再外推预测更大预算下的损失走势。

### Chinchilla Scaling Law

Chinchilla 研究指出早期大模型普遍存在「参数过大、训练 token 偏少」的失衡问题。在固定总算力 $C$ 的约束下，参数较小但训练充分的模型往往取得更优损失与更低的后续推理成本：

| 维度 | Kaplan 时期常见理解 | Chinchilla 之后的工程共识 |
| :-- | :-- | :-- |
| 预算分配策略 | 优先将算力倾斜给更大参数量 $N$ | 同步放大参数量 $N$ 与训练 token 数 $D$ |
| 计算最优配置 | 参数规模往往偏大 | 追求 Compute-optimal（约每参数配比约 20 token） |
| 数据角色 | 语料充足即可 | 高质量、低重复 token 是关键约束 |

## IsoFLOP 预算规划与数据约束

### IsoFLOP 实验流程

实际确定训练配方时，常通过 IsoFLOP 实验在多个固定计算预算下搜索最优配比：

```mermaid
flowchart LR
    A[设定目标算力预算集合 C] --> B[对每个 C 枚举模型尺寸 N]
    B --> C["计算对应数据量 D = C / (6N)"]
    C --> D[训练小规模先导模型并记录验证损失]
    D --> E[拟合各预算下的最优 N* 与 D*]
    E --> F[外推确定目标预算训练配方]
```

外推仅在数据分布、词表、优化器与模型族保持一致时具有较高参考价值；跨架构或跨分布直接套用经验系数容易产生偏差。

### 数据质量与数据受限时代

公开互联网高质量文本并非无限。当模型步入数据受限阶段，单纯重复采样相同语料会导致收益快速递减甚至过拟合。现代规模化训练因此高度依赖严格的数据工程：全局去重、低质量过滤、代码/数学/多语种配比控制、合成数据补足稀缺能力以及评测集去污染。有关数据清洗与质量门禁详见 [数据管线](../data/pipeline.md) 。

## 与 MoE 及测试时扩展的关系

- **与 MoE 的结合**：Dense 模型中每增加参数都会线性抬高单 token FLOPs；[MoE](./moe.md) 通过稀疏激活把总参数量 (Total Parameters) 与单 token 激活参数量 (Active Parameters) 分离，在相同推理或训练 FLOPs 下提供更大知识容量。
- **Train-time 与 Test-time Scaling**：传统 Scaling Law 关注训练期增加 $N$、$D$、$C$；而在推理模型中，[测试时扩展](./reasoning.md) 允许在响应阶段投入更多采样、搜索和验证计算，改变了能力获取的成本分布。

## Loss Scaling 与能力涌现

验证集交叉熵损失平滑下降，并不自动等价于所有下游基准或产品能力同步提升：

```mermaid
flowchart LR
    A[验证集 Loss 下降] --> B[局部 Token 预测更准确]
    B --> C[多数静态基准提升]
    C --> D{复杂能力是否自动保证?}
    D -->|否| E[推理、安全与工具调用需后训练与测试时设计]
    D -->|是| F[语言流畅度与事实覆盖增强]
```

某些高阶能力在训练语料中占比极低，多步逻辑推导对局部误差极为敏感，而安全性、拒绝策略与工具格式则主要依赖后训练塑造。因此 Scaling Law 是算力与数据预算的规划工具，必须配合多维 [模型评测](../data/evaluation.md) 验证真实能力边界。

## 常见误区

| 误区 | 更准确的理解 |
| :-- | :-- |
| 参数量是衡量能力的唯一指标 | 必须与训练 token 数、数据质量及后训练策略联合评估 |
| 语料 token 越多效果一定越好 | 低质量或高度重复的语料边际收益极低，甚至拉低分布质量 |
| Loss 曲线可以直接预测所有基准分数 | Loss 主要反映平均交叉熵趋势，难以直接预测安全对齐、多步推理等表现 |
| MoE 总参数大则训练成本必然翻倍 | 需区分总参数量与单 token 实际激活参数量 |

## 参考资料

- [Scaling Laws for Neural Language Models](https://arxiv.org/abs/2001.08361)
- [Training Compute-Optimal Large Language Models](https://arxiv.org/abs/2203.15556)
- [Scaling Laws for Generative Mixed-Modal Language Models](https://arxiv.org/abs/2301.03728)
- [Beyond neural scaling laws: beating power law scaling via data pruning](https://arxiv.org/abs/2206.14486)
