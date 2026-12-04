---
title: 分布式训练
---

当模型参数、激活显存或训练吞吐需求超出单张 GPU 上限时，必须引入分布式训练。面对一个 70B 规模的模型时，单卡连权重都无法完整加载，需要同时拆解「数据吞吐」与「单卡显存容量」两类瓶颈。下面按从简单到复杂的顺序介绍数据并行、状态分片、模型并行以及多维混合并行的核心原理与拓扑映射原则。

## 并行策略概览

| 策略 | 切分对象 | 核心收益 | 主要代价与约束 |
| :-- | :-- | :-- | :-- |
| DDP | 训练样本批次 | 实现简单、近似线性扩展吞吐 | 每卡仍保留完整参数、梯度与优化器状态 |
| ZeRO / FSDP | 优化器状态、梯度、模型参数 | 显著降低单卡模型状态显存 | 引入前向/反向参数 All-Gather 与 Reduce-Scatter 通信 |
| Tensor Parallel (TP) | 单层矩阵乘法内部维度 | 解决单层权重或激活超出单卡显存的问题 | 每层前向/反向均需同步，极度依赖机内高速互联 |
| Pipeline Parallel (PP) | 模型纵向网络层 | 降低单卡保存的模型层数 | 引入流水线气泡 (Bubble) 与激活驻留压力 |
| Expert Parallel (EP) | MoE 层的不同专家网络 | 分散稀疏专家的参数与计算 | 依赖跨卡 All-to-All 通信，易受专家负载倾斜影响 |

实际选型应遵循最小复杂度原则：单卡放得下模型时优先使用 DDP；显存不足时启用 ZeRO 或 FSDP；单层依然超限再引入 TP；层数过深或节点规模继续扩大时叠加 PP 与 EP。

## 数据并行与状态切分

### DDP

分布式数据并行 (Distributed Data Parallel, DDP) 采用「每卡一个独立进程」的架构，解决了早年单进程多线程 `DataParallel` 的主卡通信瓶颈与 GIL 限制。每个 rank 持有完整的模型参数与优化器副本，借助 `DistributedSampler` 读取互不重叠的数据分片。前向与反向各自独立计算局部梯度 $g_i$ 后，通过 Ring All-Reduce 在进程组内求平均并同步更新参数：

$$
\bar{g} = \frac{1}{N} \sum_{i=1}^{N} g_i
$$

为隐藏通信延迟，DDP 将梯度按反向就绪顺序分桶 (Bucketing)，一个桶计算完成后立即异步触发 All-Reduce，与后续层的反向计算重叠；对于 $N$ 张卡与总梯度大小 $S$，单步通信量约为 $2S$（详见 [DDP 官方文档](https://pytorch.org/docs/stable/generated/torch.nn.parallel.DistributedDataParallel.html) ）。工程上通常使用 `torchrun --standalone --nproc-per-node=4 train.py` 启动每卡独立进程，确保全局有效 Batch 一致，并约定仅由 `rank == 0` 写入公共日志与检查点。

### ZeRO

在标准数据并行中，AdamW 等优化器状态（fp32 主参数及一阶、二阶动量，共占 $12\Psi$ 字节）远超 fp16 参数与梯度本身（各占 $2\Psi$ 字节），且各卡完全重复。DeepSpeed 提出的 ZeRO (Zero Redundancy Optimizer) 将这些状态在数据并行组内分片消除冗余：

$$
\begin{aligned}
\text{Stage 1 } (P_{\text{os}}) &: \left(4 + \frac{12}{N}\right)\Psi && \text{仅切分优化器状态} \\
\text{Stage 2 } (P_{\text{os+g}}) &: \left(2 + \frac{14}{N}\right)\Psi && \text{切分优化器状态与梯度} \\
\text{Stage 3 } (P_{\text{os+g+p}}) &: \frac{16\Psi}{N} && \text{同时切分参数、梯度与优化器状态}
\end{aligned}
$$

Stage 3 让单卡常驻显存随 GPU 数 $N$ 近似线性下降，代价是前向与反向需按需通过 All-Gather 聚合参数并在用完后立即释放，总通信量约为纯数据并行的 1.5 倍（约 $3\Psi$）。若显存仍紧张，可通过 ZeRO-Offload / ZeRO-Infinity 将部分状态卸载至 CPU 内存或 NVMe，以 PCIe 带宽换取可训练规模。

### FSDP

完全分片数据并行 (Fully Sharded Data Parallel, FSDP) 是 PyTorch 原生实现的分片数据并行方案（含初代包裹式接口及后续按参数分片的 FSDP2 `fully_shard`）。其核心机制与 ZeRO 对应：`FULL_SHARD` 对应 ZeRO-3，`SHARD_GRAD_OP` 对应 ZeRO-2，`NO_SHARD` 退化为 DDP。

工程实践中，包裹粒度（`auto_wrap_policy`，通常按 Transformer Block 切分）决定了显存与通信的平衡（详见 [FSDP 官方文档](https://pytorch.org/docs/stable/fsdp.html) ）：单元过细会导致频繁触发小包通信、降低带宽利用率；单元过粗则会抬高瞬时峰值显存。恢复检查点时需明确保存和加载的是完整态 (`FULL_STATE_DICT`) 还是分片态 (`SHARDED_STATE_DICT`)。

## 模型并行与专家并行

### Tensor Parallel

张量并行 (Tensor Parallel, TP) 直接切分单个矩阵乘法，使单层权重与激活分布到多卡。参照 Megatron-LM 的经典设计，MLP 与 Self-Attention 通常采用「列并行 -> 非线性/注意力 -> 行并行」的配对结构：

- **列并行**：权重按列切为 $[W_1, W_2]$，各卡分别计算 $Y_i = X W_i$，输出自然沿特征维分散，直接送入逐元素激活或独立注意力头，无需中间通信。
- **行并行**：权重按行切为 $[W_1; W_2]$，各卡计算局部和 $Y_i = X_i W_i$ 后，经一次 All-Reduce 求和得到完整输出 $Y = Y_1 + Y_2$。

每个 Transformer 层在前向和反向各需两次 All-Reduce，单次数据量正比于 $b \cdot s \cdot h$，且通信总量不随 TP 度数增加而缩减。因此 TP 对带宽和延迟极度敏感，通常严格限制在单机 NVLink 高速互联域内（常见 TP=2/4/8）。

### Pipeline Parallel

流水线并行 (Pipeline Parallel, PP) 将模型按层纵向划分为 $P$ 个 Stage 放置在多组设备上，解决整网层数过多导致单卡放不下的问题。为了减少设备等待产生的流水线气泡 (Bubble)，一个 Mini-batch 会被切分为 $m$ 个 Micro-batch 连续喂入流水线，气泡占比近似为：

$$
\text{bubble} \approx \frac{P - 1}{P - 1 + m}
$$

调度策略上，GPipe 先完成所有 Micro-batch 的前向再执行反向，需同时缓存 $m$ 份中间激活；1F1B (One-Forward-One-Backward) 则交替执行前向与反向，将常驻激活数降至约 $P$ 份；交错 1F1B 进一步切分 Stage 以继续压缩气泡。PP 仅在 Stage 边界传递激活与梯度（点对点通信约 $2(P-1) b s h$），通信量远低于 TP，适合跨节点部署，但需均衡各 Stage 的计算量以防产生长尾木桶效应。

### Expert Parallel

在 [MoE](../arch/moe.md) 架构中，专家并行 (Expert Parallel, EP) 将不同专家分散至不同加速卡。每次路由后，token 必须通过一次 All-to-All 通信分发 (Dispatch) 到目标专家所在设备，计算完毕后再经一次 All-to-All 归并 (Combine) 回原设备。通信量取决于被路由 token 数量及 Top-k 路由数（每层约 $2 T h k$）。当路由分布严重倾斜时，热门专家所在节点会形成显著等待瓶颈，需联合负载均衡辅助损失与容量因子进行调控。

## 混合并行与拓扑映射

超大规模集群通常组合上述策略构成多维进程网格，总 GPU 数满足：

$$
N = \text{DP} \times \text{TP} \times \text{PP} \times \text{EP}
$$

```mermaid
flowchart LR
    A[单节点内高速域 NVLink] --> B[部署 Tensor Parallel / 局部 EP]
    C[跨节点集群网络 IB / RoCE] --> D[部署 Pipeline Parallel / Data Parallel]
    B --> E[对齐物理拓扑与进程网格坐标]
    D --> E
```

仅仅满足乘积关系并不能保证吞吐。不同维度的通信特性决定了「先定物理拓扑，再映射进程网格」的黄金法则：

| 并行维度 | 通信模式 | 每步通信量级 | 通信频率 | 推荐网络域 |
| :-- | :-- | :-- | :-- | :-- |
| TP | All-Reduce | 每层约 $4 b s h$ | 每层每个 token | 机内 NVLink / NVSwitch |
| EP | All-to-All | 每 MoE 层约 $2 b s h k$ | 每个 MoE 层 | 高带宽低延迟 RDMA / NVLink |
| PP | 点对点 Send/Recv | 约 $2(P-1) b s h$ | 每个 Micro-batch | 可跨节点 |
| DP | All-Reduce | 约 $2\Psi$ | 每个 Step 一次 | 可跨节点（借助梯度通信重叠） |

调优时应先以小规模单卡或纯数据并行验证 loss 曲线基线，再逐个叠加并行维度并测量各通信组耗时占比。若扩展效率低于预期，需优先排查 TP 是否误跨节点、各 PP Stage 是否负载失衡以及数据加载是否拖慢计算。
