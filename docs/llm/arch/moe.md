---
title: MoE
---

Dense 模型在每个前向步中让所有 token 经过同一套参数，随着参数量扩大，单 token 计算开销同步飙升。混合专家模型 (Mixture of Experts, MoE) 在模型内部配置多个专家网络，每个 token 仅通过路由器激活其中少数几个专家，从而在不成比例增加单 token 计算量的前提下大幅扩大总参数容量。

## 为什么需要 MoE

大模型规模扩大后，Dense 模型的训练和推理成本会快速上升。MoE 旨在将「模型总容量」与「单次计算量」解耦：

- 保持较大的总参数量，提供更高的知识与模式容量；
- 每个 token 只激活少数专家，控制单 token 的 FLOPs 开销；
- 不同专家可在训练中自适应分化以处理不同模式或领域。

这与 [Scaling Law](./scaling-law.md) 密切相关：稀疏激活改变了参数规模与计算预算之间的映射关系。

## Dense 与 Sparse 的计算账本

| 维度 | Dense 模型 | MoE 模型 |
| :-- | :-- | :-- |
| Total Parameters | 总参数约等于每 token 可用参数 | 总参数远大于每 token 激活参数 |
| Active Parameters | 每个 token 经过全部主干参数 | 每个 token 只经过 Top-k 专家与共享层 |
| FLOPs per Token | 随模型宽度和层数线性增长 | 主要取决于激活专家数量与专家尺寸 |
| 通信成本 | 主要来自常规并行策略 | 额外包含 token 分发与专家 All-to-All 通信 |
| 训练稳定性 | 相对平滑 | 存在路由震荡、负载失衡与专家塌缩风险 |

以一个包含 64 个专家、采用 Top-2 路由的 MoE 层为例，其总专家容量约是单专家的 64 倍，但单个 token 仅经过 2 个专家的计算路径。实际系统开销还需计入 Router、Dispatch、All-to-All 通信与负载均衡损失，MoE 本质上是用路由和通信复杂度换取更高的参数容量。

## 基本结构与数学形式

典型 MoE 层由路由器 (Router) 和多个专家网络（通常为前馈网络 FFN，用于替换 [Transformer](./transformer.md) Block 中的 FFN 子层）组成：

```mermaid
flowchart LR
    A[Token 表示] --> B[Router 计算得分]
    B --> C[Expert 1]
    B --> D[Expert 2]
    B --> E[Expert N]
    C --> F[按权重加权合并]
    D --> F
    E --> F
```

给定 token 表示 $x$，路由器先计算各专家的概率分布，选取得分最高的 Top-k 专家集合 $S(x)$ 后再加权求和：

$$
g = \operatorname{softmax}(W_r x), \qquad y = \sum_{i \in S(x)} g_i E_i(x)
$$

其中 $E_i$ 为第 $i$ 个专家网络，$g_i$ 为对应的路由权重。Top-1 路由计算最省但更容易出现负载不均；Top-2 或更高 k 值表达能力更强，通信与计算代价也相应增加。典型的分桶计算逻辑如下：

```python
def moe_forward(x, router, experts, top_k=2):
    scores = router(x).softmax(dim=-1)
    weights, indices = scores.topk(top_k, dim=-1)
    out = x.new_zeros(x.shape)
    for e_idx, expert in enumerate(experts):
        mask = (indices == e_idx).any(dim=-1)
        if mask.any():
            # 实际分布式实现还需按 capacity 截断并经 All-to-All 通信调度
            w = (weights * (indices == e_idx)).sum(dim=-1, keepdim=True)[mask]
            out[mask] += w * expert(x[mask])
    return out
```

## 路由、负载均衡与专家粒度

### 负载均衡策略

若路由器只追求当前步局部最优，容易把大量 token 集中路由到少数热门专家，导致热门专家过载而冷门专家得不到更新。常见控制手段包括：

- **Auxiliary Loss**：在总损失中加入辅助平衡项，约束各专家接收 token 的实际比例 $f_i$ 与路由分配的概率质量 $p_i$：

$$
\mathcal{L}_\text{balance} \propto E \sum_{i=1}^{E} f_i p_i
$$

- **Capacity Factor 与 Token Dropping**：限制每个专家单批最多处理的 token 数量，超出容量的 token 直接丢弃或绕过该层。
- **Router Jitter 与 Z-loss**：在路由得分中加入轻微扰动缓解早期塌缩，并通过 Z-loss 约束 router logits 的数值幅度以稳定训练。

### 专家粒度设计

现代 MoE 在基础 FFN 路由之上演化出更细粒度的组合形式：

- **Routed Expert**：由路由器按 token 动态选中的专家。
- **Shared Expert**：所有 token 必定经过的共享专家，用于兜底保留通用表示能力（如 DeepSeekMoE 路线）。
- **Fine-Grained Expert**：将大专家拆分为更多小专家并提高 Top-k，从而提升组合灵活性。
- **Hierarchical MoE**：先路由到专家组，再在组内选择具体专家。

## 通信并行与系统难点

分布式环境中，不同专家通常切分到不同加速卡上，形成专家并行 (Expert Parallelism, EP)。每一层 MoE 都需要执行「Token 路由 -> All-to-All 分发 -> 专家计算 -> All-to-All 归并」的跨卡通信：

```mermaid
flowchart LR
    A[Token Batch] --> B[Router]
    B --> C[All-to-All Dispatch]
    C --> D[Expert Compute]
    D --> E[All-to-All Combine]
    E --> F[Next Layer]
```

这使得 MoE 在训练与推理时呈现明显不同的系统特征：

- **训练难点**：离散路由造成梯度与收敛稳定性较差；负载不均会拖慢木桶效应下的整体步长；跨卡 All-to-All 通信极易成为吞吐瓶颈。
- **推理难点**：小并发或单请求场景下 token 数极少，专家并行硬件利用率低；同时总参数量依然很大，显存容量与模型加载成本并不会随稀疏度同比下降。因此 MoE 在高吞吐批处理服务中优势明显，而低并发本地部署往往更适合 Dense 模型。

## 代表模型与取舍

| 模型 | 核心贡献 | 关键特征 |
| :-- | :-- | :-- |
| Sparsely-Gated MoE | 稀疏门控专家网络 | 验证大规模稀疏激活的可行性 |
| GShard | 将 MoE 扩展至大规模翻译 | 引入专家并行与容量限制 |
| Switch Transformer | 简化为 Top-1 路由 | 降低路由开销，提升扩展性 |
| Mixtral | 开源权重 MoE 代表 | Top-2 路由，推理生态成熟 |
| DeepSeekMoE | 细粒度专家划分 | 结合共享专家与路由专家提升专业化分工 |

## 常见误区

| 误区 | 更准确的理解 |
| :-- | :-- |
| MoE 总参数越大，单 token 计算越贵 | 单 token 计算量主要取决于激活参数量，与总参数量解耦 |
| MoE 推理一定比同总参数 Dense 更便宜 | 通信开销、负载倾斜和小 batch 利用率不足可能抵消稀疏激活收益 |
| 专家会自动分化为清晰的语义领域专家 | 专家分工受数据分布、路由噪声与负载损失共同影响，通常在表征空间隐式分工 |
| Top-1 一定优于 Top-2 | Top-1 通信更少但更容易训练震荡，Top-2 表达更稳定但开销更高 |

## 参考资料

- [Outrageously Large Neural Networks: The Sparsely-Gated Mixture-of-Experts Layer](https://arxiv.org/abs/1701.06538)
- [GShard: Scaling Giant Models with Conditional Computation and Automatic Sharding](https://arxiv.org/abs/2006.16668)
- [Switch Transformers: Scaling to Trillion Parameter Models with Simple and Efficient Sparsity](https://arxiv.org/abs/2101.03961)
- [DeepSeekMoE: Towards Ultimate Expert Specialization in Mixture-of-Experts Language Models](https://arxiv.org/abs/2401.06066)
