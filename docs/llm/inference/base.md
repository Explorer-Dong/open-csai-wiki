---
title: 推理基础
---

同样是输出 20 个 token 的请求，输入 200 token 的短对话几乎瞬间响应，而输入 20K token 的长文档分析却需要等待数秒才会吐出第一个字。这种现象源自大语言模型自回归推理内部「Prefill」与「Decode」两个截然不同的计算阶段，以及贯穿其中的 KV Cache 显存管理与 Sampling 采样机制。

## 自回归推理与两阶段特征

```mermaid
flowchart LR
    A[输入 Prompt] --> B[Prefill：并行计算输入与首字]
    B --> C[写入初始 KV Cache]
    C --> D[Decode：逐 token 自回归生成]
    D --> E{命中停止条件?}
    E -->|否| D
    E -->|是| F[释放 Cache 并结束返回]
```

遵循生成式预训练的链式概率分解 $p(x_1, \ldots, x_n) = \prod_{t=1}^{n} p(x_t \mid x_{<t})$，自回归推理每次基于已有上下文预测下一个 token 并追加回序列，直至命中以下停止条件之一：生成结束标记 (EOS)、命中自定义 Stop Sequence、达到 `max_tokens` 或上下文上限、客户端主动断开连接（服务端应及时中止生成以回收算力）。

一次请求内部明确分为两个特征迥异的阶段：

| 阶段 | 计算形态 | 性能瓶颈 | 对用户延迟的贡献 |
| :-- | :-- | :-- | :-- |
| **Prefill** | 一次前向并行处理全部输入 token（矩阵乘矩阵） | 算力受限 (Compute-bound)，注意力计算量随输入长度平方增长 | 决定首 token 时间 (TTFT) |
| **Decode** | 每次仅计算最新 1 个 token，并读取全部历史 KV Cache（矩阵乘向量） | 显存带宽受限 (Memory-bandwidth-bound) | 决定每输出 token 时间 (TPOT) |

## KV Cache 显存机制

在 Decode 阶段，历史 token 的 Key 和 Value 向量若每步重新计算，总复杂度会随生成长度平方增长。KV Cache 将已计算过的各层 Key 与 Value 缓存在显存中，以空间换时间，使新生成 token 只需计算自身投影并与历史缓存做注意力交互。

给定模型层数 $L$、KV 头数 $H_{kv}$、每头维度 $d_h$、元素字节数 $b$（如 FP16/BF16 为 2 字节，INT8 为 1 字节）以及序列长度 $S$，单个请求的 KV Cache 理论显存占用为：

$$
\text{KV Bytes} = 2 \times L \times H_{kv} \times d_h \times b \times S
$$

```python
def kv_cache_bytes(layers, kv_heads, head_dim, bytes_per_elem, seq_len):
    return 2 * layers * kv_heads * head_dim * bytes_per_elem * seq_len

# 示例：32 层、8 个 KV 头 (GQA)、每头 128 维、FP16、4K 上下文 -> 0.5 GiB
print(kv_cache_bytes(32, 8, 128, 2, 4096) / 1024**3, "GiB")
```

当上下文长度从 4K 扩展到 32K 时，单请求 KV Cache 占用扩大 8 倍，会直接挤压可服务的最大并发数。为此，架构侧采用 MQA/GQA/MLA 减少 $H_{kv}$ 或压缩键值维度，系统侧则结合 KV Cache 量化、分页管理与前缀复用控制显存水位。

## Sampling 采样策略

模型输出词表 logits $z$ 后，解码器依据采样参数选取下一个 token。单纯每步取概率最大值的贪心解码 (Greedy Decoding) 容易陷入死循环重复，因此线上服务通常组合使用以下策略：

- **Temperature**：通过 $p_i = \frac{\exp(z_i / T)}{\sum_j \exp(z_j / T)}$ 缩放分布；$T < 1$ 使概率更集中确定，$T > 1$ 增加随机性，$T \to 0$ 退化为贪心解码。
- **Top-k 截断**：仅保留概率最高的 $k$ 个候选 token 重新归一化。
- **Top-p (Nucleus Sampling)**：按概率从高到低累加，保留满足 $\sum_{x \in V^{(p)}} p(x \mid x_{<t}) \ge p$ 的最小候选集 $V^{(p)}$，相比固定 $k$ 能根据分布陡峭程度自适应调整候选规模。
- **重复惩罚与结构化约束**：结合频率惩罚防止死循环，对 JSON 等硬格式要求则需借助受限解码屏蔽非法 token，而不仅依赖调低 Temperature。

```python
import torch
import torch.nn.functional as F

def sample_next(logits, temperature=1.0, top_k=0, top_p=1.0, seed=None):
    if seed is not None:
        torch.manual_seed(seed)
    if temperature <= 0:
        return logits.argmax(dim=-1, keepdim=True)
    logits = logits / temperature
    if top_k > 0:
        v, _ = torch.topk(logits, top_k)
        logits[logits < v[:, -1:]] = float("-inf")
    if top_p < 1.0:
        probs = F.softmax(logits, dim=-1)
        sorted_probs, _ = torch.sort(probs, descending=True)
        cum = torch.cumsum(sorted_probs, dim=-1)
        cutoff = sorted_probs[cum > top_p][:1]
        logits[probs < cutoff] = float("-inf")
    return torch.multinomial(F.softmax(logits, dim=-1), 1)
```

即使固定了随机种子，跨硬件或并发批处理下浮点并行归约的非确定性仍可能导致微小分布漂移；严格复现实验需同时记录模型权重版本、Tokenizer、全部采样参数及引擎环境。
