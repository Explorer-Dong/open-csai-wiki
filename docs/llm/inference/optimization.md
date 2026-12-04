---
title: 推理优化
---

在混合短问答与长文档摘要的在线推理场景中，系统常同时面临三类瓶颈：长序列注意力导致 HBM 显存带宽饱和、变长输出造成 KV Cache 碎片与槽位空转、以及逐 token 解码受制于内存读取和频繁内核发射。现代推理引擎围绕内核访存、缓存组织、请求调度与解码并行四个维度协同优化，调优时建议按「算子与硬件利用率 -> 显存分配与批处理 -> 负载相关加速」的顺序推进，并同步监控 P50/P95/P99 分位延迟。

| 技术 | 针对阶段与瓶颈 | 核心思路 | 代价或约束 |
| :-- | :-- | :-- | :-- |
| FlashAttention | 训练与 Prefill 注意力显存读写 | 分块计算与在线 Softmax，消除 $O(n^2)$ 矩阵物化 | 依赖特定硬件内核与形状支持 |
| PagedAttention | KV Cache 显存碎片与预留浪费 | 虚拟分页思想将 KV 切块并按需映射非连续物理块 | 引入块表寻址与少量尾块内部碎片 |
| Continuous Batching | 变长输出下的 GPU 槽位空转 | 迭代级调度，请求结束即退出并立即补入新请求 | 调度复杂，需防范长请求饥饿 |
| Prefix Caching | 多请求重复长前缀计算 | 基于前缀树或块哈希复用公共前缀 KV Cache | 占用显存且必须严格做多租户与版本隔离 |
| Chunked Prefill | 长 Prefill 阻塞短 Decode 请求 | 将长 Prefill 切块并与 Decode 步交错混批 | 略微增加单个长请求自身完成耗时 |
| Speculative Decoding | Decode 阶段内存带宽受限 | 草稿快速提议多 token，目标模型一次并行验证 | 收益取决于接受率，需额外草稿显存与算力 |
| CUDA Graph | Decode 阶段高频 CPU Kernel 发射开销 | 捕获固定形状内核序列并单次提交回放 | 依赖静态内存地址与固定形状，需动态回退路径 |

## 算子与显存优化

### FlashAttention

标准注意力需计算 $QK^\top$ 并把 $O(n^2)$ 大小的中间矩阵反复读写 GPU 高带宽显存 (HBM)，在长序列下大量时间消耗在访存而非计算。[FlashAttention](https://arxiv.org/abs/2205.14135) 将 $Q$、$K$、$V$ 切块加载至片上高速 SRAM 中融合计算，利用在线 Softmax 维护当前最大值 $m_i$ 与指数累加和 $\ell_i$，并在遇到更大值块时对已累加输出做尺度修正：

$$
m_i = \max(m_{i-1}, x_i), \qquad
\ell_i = \ell_{i-1} e^{m_{i-1} - m_i} + e^{x_i - m_i}, \qquad
O \leftarrow O \cdot e^{m_{\text{old}} - m_{\text{new}}}
$$

从而在不物化完整 $n \times n$ 注意力矩阵的前提下输出与标准注意力数学等价的结果，将 HBM 访问量由 $O(N^2)$ 降至 $O(N^2 d^2 M^{-1})$（$M$ 为片上 SRAM 容量）。后续 FlashAttention-2 改进了并行划分，FlashAttention-3 进一步面向 Hopper 架构引入异步执行与 FP8 支持。

### PagedAttention

传统推理为每个请求预先分配「最大序列长度」的连续显存，造成严重的内部浪费与外部碎片。[PagedAttention](https://arxiv.org/abs/2309.06180) 借鉴操作系统虚拟内存分页机制，将 KV Cache 切分为固定大小的块（Block，如每块 16 个 token），每个请求仅维护一张逻辑块到非连续物理块的映射表，按生成进度动态申请与回收块：

```mermaid
flowchart LR
    L0[逻辑块 0: Token 0..3] --> P7[物理块 7]
    L1[逻辑块 1: Token 4..7] --> P21[物理块 21]
    L2[逻辑块 2: Token 8..9] --> P5[物理块 5]
```

Paging 不仅将显存浪费压低至 4% 以内，还天然支持基于「写时复制」的并行采样与前缀共享；块大小需在「块表寻址开销」与「尾块内部浪费」间权衡。

## 调度与缓存复用

### Continuous Batching

由于不同请求生成长度差异巨大，静态 Batching 必须等待批次中最长请求结束才能切换下一批，造成大量槽位空转。[Orca](https://www.usenix.org/conference/osdi22/presentation/yu) 提出的连续批处理（又称 Iteration-level / In-flight Batching）将调度单位从「请求集合」细化到「单次迭代」，在每个 Decode 步后立即回收已完成请求的 KV 空间并补入排队请求：

```mermaid
flowchart LR
    A[当前活跃 Batch 执行 1 步 Decode] --> B[移除已达 EOS 或上限的请求并释放 KV 块]
    B --> C[从等待队列按预算补入新请求]
    C --> A
```

调优时常通过最大并发序列数（如 `max_num_seqs`）与单步总 token 上限（如 `max_num_batched_tokens`）控制吞吐与单步时延，并设置配额防止长请求持续被插队导致饥饿。

### Prefix Caching

在系统提示词固定、Few-shot 示例复用或 RAG 多轮对话负载中，大量请求共享完全一致的前缀 token 序列。Prefix Caching 通过前缀树（如 SGLang 的 RadixAttention）或块链哈希（如 vLLM Automatic Prefix Caching）缓存并复用公共前缀的 KV Cache，命中时直接跳过对应部分的 Prefill 计算。

缓存键必须严格包含模型版本、Tokenizer、聊天模板与完整前序 token 序列；同时必须做好多租户权限隔离，防止不同用户的私有上下文产生跨租户缓存命中，并在模型升级后整体失效旧缓存。

### Chunked Prefill

Prefill 属于高算术强度的计算密集型操作，若一个 100K token 的长输入独占 GPU，会显著拉长并发交互请求的 Decode 间隔。[SARATHI](https://arxiv.org/abs/2308.16369) 提出的 Chunked Prefill 将长输入切分为固定大小的块（Chunk，计算量约为 $O(c^2)$），并在块间插入 Decode 步混合调度，避免长请求阻塞交互尾延迟；Chunk 大小需在交互响应流畅度与内核调度固定开销之间折中。

## 解码加速与发射优化

### Speculative Decoding

Decode 阶段每次仅产出一个 token，GPU 大量时间消耗在读取模型权重与 KV Cache 上。投机解码 (Speculative Decoding) 利用轻量草稿模型（或主模型附带的 Medusa/EAGLE 派生草稿头）一次快速提议 $\gamma$ 个候选 token，再交由目标模型单次并行前向校验（[论文](https://arxiv.org/abs/2211.17192) ）。

设目标分布为 $p$、草稿分布为 $q$，按拒绝采样以概率 $p_{\text{accept}}(x) = \min\left(1, \frac{p(x)}{q(x)}\right)$ 接收候选 token；若在某位置被拒，则按修正分布 $\operatorname{norm}(\max(0, p(x) - q(x)))$ 重新采样并丢弃后续草稿，从而在数学上严格保证输出分布与目标模型自回归采样完全一致。若位置平均接受率为 $\alpha$，单次目标模型前向期望推进的 token 数为：

$$
\mathbb{E}[\text{accepted tokens}] = \frac{1 - \alpha^{\gamma + 1}}{1 - \alpha}
$$

代码补全等强语法约束任务接受率高，加速显著；开放式高随机创作接受率低，草稿额外计算反而可能拖慢响应。

### CUDA Graph

Decode 每步计算量小但需启动数十上百个细粒度 GPU 内核，CPU 侧驱动排队与 Launch 开销往往接近甚至超过计算耗时。CUDA Graph 在预热期捕获固定形状与固定内存地址的内核执行图 (`cudaStreamBeginCapture` -> `cudaGraphInstantiate`)，运行时通过单次 `cudaGraphLaunch` 整体重放，显著压缩 TPOT。因为图捕获禁止动态显存分配与 CPU-GPU 同步，工程上通常对固定 Batch 档位的 Decode 步启用 CUDA Graph，而对变长或超规形状保留普通回退路径。
