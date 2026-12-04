---
title: 模型蒸馏
---

蒸馏 (Distillation) 利用教师模型的输出分布、生成序列或中间表示指导学生模型训练。在经典压缩场景中，蒸馏将庞大教师的能力迁移至低延迟小模型；而在大模型后训练中，蒸馏也被用于把强推理策略、长上下文经验或多个领域专家的能力统一整合到学生模型中，此时教师与学生甚至可以保持相近规模。

```mermaid
flowchart LR
    A[Knowledge Distillation<br/>固定前缀与软分布] --> B[Sequence-level KD<br/>教师生成序列]
    B --> C[On-Policy Distillation<br/>学生 Rollout + 教师评分]
    C --> D[MOPD<br/>多领域教师路由蒸馏]
```

理解四层演进的关键在于辨析三项要素：前缀状态由谁产生、KL 散度方向如何选择，以及教师信号是硬序列、完整词表分布还是 Top-k 近似。

## 实验设计与符号约定

开展蒸馏实验前需统一核对五项前提：教师与学生的词表/Tokenizer 兼容性（若词表不同无法逐 token 对齐 KL，只能退回词表映射或序列级硬蒸馏）、监督粒度（硬序列、全词表分布、Top-k 分布或隐藏状态）、前缀来源、KL 方向与温度系数，以及质量与吞吐收益的联合评测。

| 符号 | 含义 | 形状 |
| :-- | :-- | :-- |
| $B$ | Batch 中的输入数 | 标量 |
| $S_x, L$ | Prompt 长度与对齐后的目标/Rollout 长度 | 标量 |
| $V$ | 共享词表大小 | 标量 |
| $X, Y, M$ | Prompt token、目标/Rollout token 与有效掩码 | $[B, S_x], [B, L], [B, L]$ |
| $Z_T, Z_S$ | 教师与学生输出 logits | $[B, L, V]$ |
| $P_T, P_S$ | 教师与学生词表概率分布 | $[B, L, V]$ |

## Knowledge Distillation

### 温度缩放与软硬目标

[经典知识蒸馏](https://arxiv.org/abs/1503.02531) (KD) 通过温度 $\tau > 0$ 平滑教师与学生的 Softmax 分布 $P_T^{(\tau)}, P_S^{(\tau)} \in \mathbb{R}^{B \times L \times V}$，使非目标候选的相对概率结构暴露给学生，从而提供比 one-hot 硬标签更密集的梯度。常用的逐 token Forward KL 损失及与真实硬标签交叉熵的加权组合为：

$$
D_{b,t}^{\text{FKL}} = D_{\mathrm{KL}}\!\left(P_{T,b,t,:}^{(\tau)} \,\|\, P_{S,b,t,:}^{(\tau)}\right) = \sum_{v=1}^{V} P_{T,b,t,v}^{(\tau)} \log \frac{P_{T,b,t,v}^{(\tau)}}{P_{S,b,t,v}^{(\tau)}}
$$

$$
\mathcal{L}_{\text{soft}} = \tau^2 \frac{\sum_{b,t} M_{b,t} D_{b,t}^{\text{FKL}}}{\sum_{b,t} M_{b,t}}, \qquad
\mathcal{L}_{\text{KD}} = \alpha \mathcal{L}_{\text{soft}} + (1 - \alpha) \mathcal{L}_{\text{hard}}
$$

乘以 $\tau^2$ 用于补偿高温下梯度缩小的尺度差异，推理时恢复 $\tau = 1$。

### Forward KL 与 Reverse KL

$$
D_{b,t}^{\text{RKL}} = D_{\mathrm{KL}}\!\left(P_{S,b,t,:} \,\|\, P_{T,b,t,:}\right) = \sum_{v=1}^{V} P_{S,b,t,v} \log \frac{P_{S,b,t,v}}{P_{T,b,t,v}}
$$

- **Forward KL (Mean-Seeking)**：按教师概率 $P_T$ 加权，惩罚学生遗漏教师高概率区域，在学生容量有限时容易把概率分散到多峰之间的低概率谷底。
- **Reverse KL (Mode-Seeking)**：按学生概率 $P_S$ 加权，惩罚学生在教师低概率处分配质量，倾向让学生聚焦拟合教师最核心的少数模式，在生成蒸馏中常表现更稳定。

### 中间表示蒸馏

当教师与学生层结构可映射时，还可经投影矩阵 $W \in \mathbb{R}^{d_S \times d_T}$ 对齐隐藏状态 $H_S$ 与 $H_T$（如 DistilBERT、TinyBERT），损失为 $\frac{\sum_{b,t} M_{b,t} \| H_{S,b,t,:} W - H_{T,b,t,:} \|_2^2}{\sum_{b,t} M_{b,t} d_T}$。中间层对齐提供更强约束，但也会显著提高显存与教师前向成本。

## Sequence-level KD

离线蒸馏在真实文本前缀上对齐分布，但自回归部署时学生必须基于自身历史生成继续预测，容易产生训练与推理的状态分布偏移。[序列级蒸馏](https://arxiv.org/abs/1606.07947) (SeqKD) 直接让教师针对 prompt 生成完整目标序列 $\hat{Y}$（常以 Beam Search 或高质量采样近似教师分布的众数），随后将 $(X, \hat{Y})$ 作为标准 [SFT](./sft.md) 数据训练学生：

$$
\mathcal{L}_{\text{SeqKD-mode}} = -\frac{\sum_{b,t} M_{b,t} \log p_S(\hat{Y}_{b,t} \mid X_b, \hat{Y}_{b,<t})}{\sum_{b,t} M_{b,t}}
$$

SeqKD 无需导出教师庞大的词表 logits（甚至只需黑盒文本 API），适合快速迁移规范输出风格，但丢失了词表软分布信息，且生成完数据集后依然是静态离线监督。

## On-Policy Distillation

[同策略蒸馏](https://arxiv.org/abs/2306.13649) (On-Policy Distillation, OPD) 将蒸馏转化为类似交互式专家的模仿学习：每轮由当前学生自行采样 rollout 序列 $Y \sim p_S(\cdot \mid X)$，再让教师与学生对同一前缀 $(X, Y_{<t})$ 并行执行一次 Prefill 评分，直接沿学生实际访问到的状态轨迹优化分布散度：

```mermaid
flowchart LR
    A["Prompt X [B, Sx]"] --> B["学生 Rollout Y [B, L]"]
    B --> C[教师与学生对相同前缀并行 Prefill]
    C --> D["获得 logits Z_T, Z_S [B, L, V]"]
    D --> E["计算逐 token 散度与掩码归约 Loss"]
```

$$
\mathcal{L}_{\text{OPD}} = \mathbb{E}_{X}\mathbb{E}_{Y \sim p_S(\cdot \mid X)}\left[\frac{1}{|Y|} \sum_{t=1}^{|Y|} D\!\left(P_T(\cdot \mid X, Y_{<t}),\, P_S(\cdot \mid X, Y_{<t})\right)\right]
$$

Generalized Knowledge Distillation (GKD) 进一步通过超参数 $\lambda \in [0, 1]$ 混合固定数据集与学生在线 rollout。实现上梯度仅通过散度回传而不穿透离散采样过程。工程瓶颈在于每轮需同步学生采样与教师 Prefill，例如在 $B=8, L=1024, V=151936$ 下，单份 BF16 全词表 logits 张量即占约 2.32 GiB，因此大规模系统常通过解耦采样/打分集群、控制版本新鲜度以及传输 Top-k 或采样 token log-prob 降低通信压力。

## MOPD / Multi-teacher OPD

[多教师同策略蒸馏](https://arxiv.org/abs/2606.30406) (Multi-Teacher On-Policy Distillation, MOPD) 用于无损整合多个领域专家的能力，避免顺序 RL 带来的遗忘与权重平均冲突。其典型流程分为三步：

1. **共享起点**：通过通用 SFT 获得统一起始检查点。
2. **并行专家训练**：从同一 SFT 检查点分别训练数学、代码、指令遵循等独立领域 RL 教师。
3. **动态路由同策略蒸馏**：学生同样从该 SFT 检查点出发，在多领域混合 prompt 上自行 rollout，根据每条 prompt 的领域标签 $d_b \in \{1, \ldots, K\}$ 路由至对应冻结教师 $T_{d_b}$（教师维不展开，路由后仍为 $[B, L, V]$），并最小化序列均值 Reverse KL：

$$
\mathcal{L}_{\text{MOPD-RKL}} = \frac{1}{B} \sum_{b=1}^{B} \frac{1}{L_b} \sum_{t=1}^{L} M_{b,t} \sum_{v=1}^{V} P_{S,b,t,v} \log \frac{P_{S,b,t,v}}{P_{T_{d_b},b,t,v}}
$$

为避免物化全词表分布，MOPD 提供了两种轻量化等效实现：

- **Policy-Gradient 形式**：仅需传输采样 token 对应的对数概率差作为无梯度优势 $\hat{A}_{b,t}^{\text{clip}} = \operatorname{clip}\left(\operatorname{sg}[\log P_{T_{d_b}} - \log P_S], -A_{\max}, A_{\max}\right)$，即可直接复用 PPO/GRPO 训练流水线优化 $-\frac{1}{B} \sum_b \frac{1}{L_b} \sum_t M_{b,t} \hat{A}_{b,t}^{\text{clip}} \log P_S(Y_{b,t} \mid X_b, Y_{b,<t})$。
- **Top-k 截断修正形式**：由路由教师返回每步前 $k$ 个词表概率，并通过附加线性修正项消除截断偏置，确保支撑集上最优点依然满足 $P_S = P_T$：

$$
\mathcal{L}_{\text{MOPD-TopK}} = \frac{1}{B} \sum_{b} \frac{1}{L_b} \sum_{t} M_{b,t} \sum_{v \in \mathcal{T}_{b,t}^{(k)}} \left[ P_S(v) \log \frac{P_S(v)}{P_T(v)} - P_S(v) + P_T(v) \right]
$$

实践边界在于「同源教师」前提：各领域教师与学生共享 SFT 初始分布时 Reverse KL 最稳定；若直接接入分布跨度巨大的外部异构教师或领域路由错误，可能引发优化震荡或迁移教师错误。

## 方法对照与故障定位

| 方法 | 前缀或目标来源 | 教师信号形态 | 主要损失 | 主要约束 |
| :-- | :-- | :-- | :-- | :-- |
| Knowledge Distillation | 固定离线数据 | 全词表软分布（或中间层） | 常用 Forward KL | 存在训推状态分布偏移 |
| Sequence-level KD | 教师离线解码序列 | 硬序列 | 学生交叉熵 | 丢失软分布信息，数据静态 |
| On-Policy Distillation | 当前学生 Rollout | 教师在学生前缀上的分布 | FKL / RKL / JSD | 教师在线打分吞吐与词表同步成本 |
| MOPD | 当前学生 Rollout | 按领域路由的对应 RL 教师 | 逐 token Reverse KL | 依赖路由准确、同源初始化与多教师服务 |

| 故障现象 | 优先排查方向 |
| :-- | :-- |
| KD Loss 下降但任务指标不升 | Prompt 分布覆盖不足、教师自身质量限制或学生容量过小 |
| OPD 训练初期即发散 | 学生初始化质量过低、KL 方向或温度配置错误、教师与学生距离过远 |
| Top-k 蒸馏效果明显劣于全词表 | $k$ 值过小、未启用 $-P_S + P_T$ 截断修正或尾部概率质量过高 |
| 多教师平均分升但单域下跌 | 领域路由错配、各域采样配比失衡或不同教师策略冲突 |
| 模型体积缩小但推理未变快 | 推理后端内核支持、Batch 调度与 KV Cache 带宽瓶颈 |
