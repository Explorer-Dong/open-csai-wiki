---
title: 基础设施
icon: lucide/cpu-ai
---

大模型基础设施涵盖计算硬件、网络与互联、AI 软件栈与存储系统四个核心层次。自底向上看，硬件与互联决定算力、显存容量与跨卡通信上限，软件栈负责将上层框架算子映射为高效的设备指令，存储系统则保障海量语料供数、检查点原子落盘与模型权重分发。

## 计算硬件

大模型计算硬件负责执行矩阵乘法、归一化、激活与通信任务。例如将 70 GB 的模型权重装入 48 GB 显存时，单看峰值算力无法解决问题，必须同时权衡显存容量、HBM 带宽、互联拓扑、数值精度以及算子编译器生态。

| 工作负载 | 主要硬件约束 | 优先关注指标 |
| :-- | :-- | :-- |
| 数据预处理与请求调度 | 分支控制、串行逻辑、内存容量 | CPU 核数、单核主频、内存带宽、NUMA 拓扑 |
| 大模型训练 | 矩阵计算、模型状态显存、跨卡通信 | 低精度 Tensor FLOPS、HBM 容量、NVLink/RDMA 带宽 |
| 在线推理 Prefill | 长序列矩阵乘与注意力计算 | Tensor Core 吞吐、HBM 带宽 |
| 在线推理 Decode | 逐 token 权重与 KV Cache 读取 | HBM 带宽、显存容量、并发调度 |
| 端侧 / 边缘推理 | 功耗、散热、成本与算子支持度 | 加速器可用精度、内存共享带宽、编译器成熟度 |

### CPU

中央处理器 (Central Processing Unit, CPU) 擅长复杂控制流与通用调度，在大模型系统中承担文本解析、Tokenization、DataLoader 供数、GPU Kernel 发射、网关调度以及本地 CPU 推理等职责。

多路服务器采用非一致性内存访问 (NUMA) 架构：每个 CPU Socket 连接本地内存与特定 PCIe Root Complex，跨 Socket 访问远端内存会引入额外延迟。多卡任务应配合 `lscpu`、`numactl --hardware` 与 `nvidia-smi topo -m`，使 DataLoader 进程、主机内存与目标 GPU 位于同一 NUMA 节点，避免供数或主机到设备拷贝拖慢 GPU。使用 `llama.cpp` 等开展 CPU 推理时，线程数宜从物理核心数附近开始压测，超过内存带宽上限后继续增加线程反而会降低生成速度。

### GPU

图形处理器 (Graphics Processing Unit, GPU) 通过大规模并行流式多处理器 (Streaming Multiprocessor, SM) 与高带宽显存加速张量计算。

**线程层次与 SM 资源**：

```mermaid
flowchart LR
    A[Host CPU] --> B[GPU Grid]
    B --> C[Thread Block]
    C --> D[Warp: 32 Threads]
    D --> E[SM 计算单元 / Register / Shared Memory]
    E --> F[L2 Cache 与 HBM]
```

CUDA 将线程组织为 Grid、Thread Block 与以 32 线程为单位调度的 Warp。遇到条件分支时同一 Warp 内不同路径会串行执行 (Warp Divergence) 。SM 内部的 Register File 与 Shared Memory 容量有限，单个 Kernel 若分配过多寄存器或共享内存会降低驻留 Warp 占比 (Occupancy) ；而内存访问时应尽量保证相邻线程访问连续地址以合并内存事务，或通过分块 (Tiling) 将数据缓存在片上 Shared Memory 复用。

**Tensor Core 与混合精度**：Tensor Core 是面向小块矩阵乘加 $D = A \times B + C$ 的专用单元，可在 FP16、BF16、TF32、FP8、FP4 等精度下提供远超普通 CUDA 核心的吞吐。训练通常采用 BF16/FP16 前向与 FP32 主参数/优化器状态混合精度（FP16 需配合 Loss Scaling 防下溢）。激活 Tensor Core 需要矩阵维度、Stride 与对齐满足 Tile 条件；在线 Decode 在小 Batch 下常受 HBM 带宽限制，即便 Tensor Core 可用也难以达到算力峰值。

**典型 NVIDIA GPU 与超级芯片对比**：从 Blackwell 到 Vera Rubin 平台（由 Vera CPU 与 Rubin GPU 协同构建，如 NVL72 机柜级超节点），数据中心硬件演进重点已转向低精度 FP4/FP8 Tensor 算力、超大 HBM 容量与机柜级 NVLink 互联；其中 **GB 系列 (Grace Blackwell)** 将 Grace Arm CPU 与 Blackwell GPU 通过 NVLink-C2C (900 GB/s) 紧耦合为超级芯片，常以液冷 NVL72 整机柜超节点交付。

| 型号 | 架构与产品线 | 显存 / 内存与带宽 | 关键特性与定位 |
| :-- | :-- | :-- | :-- |
| Vera Rubin (Rubin GPU) | 数据中心 (Rubin) | 288 GB HBM4（约 19.2 TB/s） | NVLink 6 (3.6 TB/s) 、NVFP4 推理算力达 50 PFLOPS，面向 NVL72 超节点训练与超大推理 |
| GB300 (Grace Blackwell Ultra) | 超级芯片 / NVL72 超节点 | 1×Grace + 2×B300（单模块 576 GB HBM3e；NVL72 总计 20 TB HBM3e） | NVLink-C2C (900 GB/s) 一致性内存，72 卡统一 NVLink 5 域 (130 TB/s) 配 800G 网卡，面向超大规模训练与高并发推理 |
| GB200 (Grace Blackwell) | 超级芯片 / NVL72 超节点 | 1×Grace + 2×B200（单模块 384 GB HBM3e；NVL72 约 13.5 TB HBM3e） | NVLink-C2C (900 GB/s) 统一内存池，液冷 NVL72 将 72 卡整合为单一逻辑加速域，降低跨节点通信开销 |
| B300 (Blackwell Ultra) | 数据中心 (Blackwell Ultra) | 288 GB HBM3e (8 TB/s) | NVLink 5 (1.8 TB/s) 、FP4 稠密算力约 14–15 PFLOPS，HGX 8 卡形态适配大显存长上下文推理与训练 |
| B200 (Blackwell) | 数据中心 (Blackwell) | 192 GB HBM3e（8 TB/s，可用约 180 GB） | NVLink 5 (1.8 TB/s) 、双 Die 封装与原生 FP4，HGX 8 卡主力大规模训练与高吞吐推理 |
| H200 | 数据中心 (Hopper) | 141 GB HBM3e (4.8 TB/s) | NVLink 4 (900 GB/s) ，超大模型推理与长上下文高并发 |
| H100 | 数据中心 (Hopper) | 80 GB HBM3 (3.35 TB/s) | 首次引入 FP8 Tensor Core，主流训练与高吞吐在线推理 |
| H800 / A800 | 数据中心（区域版） | 80 GB HBM3 / HBM2e | 互联受限版本 (NVLink 400 GB/s) ，区域合规场景下的训练与部署 |
| A100 | 数据中心 (Ampere) | 40 / 80 GB HBM2e（最高 2 TB/s） | 通用训练与推理基线 |
| V100 | 数据中心 (Volta) | 16 / 32 GB HBM2 | 首批引入 Tensor Core 的经典计算卡 |
| GB10 (DGX Spark) | 桌面级超级芯片 (Blackwell) | 128 GB LPDDR5x 统一内存 | 20 核 Arm CPU + Blackwell GPU 经 NVLink-C2C 互联，FP4 算力达 1 PFLOPS，支持本地运行与微调 200B 级模型 |
| RTX 5090 / 4090 | 消费级 (Blackwell / Ada) | 32 GB GDDR7 / 24 GB GDDR6X | 个人实验与本地量化推理（无数据中心 NVLink/ECC） |

标称峰值算力受稀疏性 (Sparsity) 、精度格式与散热功耗影响，不可跨架构直接换算实际吞吐；采购与选型须以厂商具体 SKU（SXM、PCIe 或 NVL72 整机柜）数据表及真实业务基准为准。

### TPU

张量处理器 (Tensor Processing Unit, TPU) 是 Google 专为机器学习设计的脉动阵列加速器，依托 XLA 编译器栈将计算图静态优化为设备指令与 Pod 切片分片通信，广泛采用 BF16。其对静态形状和规则控制流极友好，动态形状变化会触发昂贵的重编译，通常通过 Padding 与 Bucketing 控制输入档位。

### Ascend

华为昇腾 (Ascend) 系列处理器通过达芬奇/SIMD-SIMT 混合架构、自研 HBM 与灵衢 (UnifiedBus) 超节点互联，逐步将大模型推理的 Prefill、Decode 与训练需求拆分为精细化产品线，并依托 CANN 软件栈适配主流框架：

| 型号 / 加速卡 | 定位 | 显存与带宽 | 关键特性 |
| :-- | :-- | :-- | :-- |
| 昇腾 950DT | 训练与推理 Decode 主力 | 最高 144 GB 自研 HBM (HiZQ 2.0, 4.0 TB/s) | SIMD/SIMT 混合架构，支持 FP8（约 1 PFLOPS）与 MXFP4（约 2 PFLOPS）、128 B 细粒度访存、灵衢 2 TB/s 互联，支撑 Atlas 950 超节点 |
| 昇腾 950PR (Atlas 350) | 推理 Prefill 与推荐加速 | 84 / 112 / 128 GB 自研 HBM (HiBL 1.0, 1.4–1.6 TB/s) | 标准 PCIe 标卡形态，SIMD/SIMT 混合架构，支持 FP8（约 0.92 PFLOPS）与 MXFP4（约 1.78 PFLOPS）、128 B 细粒度访存、灵衢 2 TB/s 互联 |
| 昇腾 910C | 规模商用训练与推理 | 128 GB HBM（约 3.2 TB/s） | 达芬奇架构，FP16/BF16 约 800 TFLOPS，依托 Atlas 900 A3 / CloudMatrix 384 超节点大规模部署 |
| 昇腾 910B / 310P | 存量训练 / 边缘与通用推理 | 910B 常见 64 GB HBM；310P（Atlas 300I 系列）侧重低功耗推理 | 成熟商用基线，覆盖通用国产算力训练与端边/中低并发推理场景 |

评估非 CUDA 加速器时，除了标称峰值算力，还应重点核对目标算子覆盖率（防止悄悄回退 CPU 执行）、动态形状支持、量化精度损失与端到端实测 tokens/s。

### HBM

高带宽内存 (High Bandwidth Memory, HBM) 通过超宽总线提供极高显存吞吐，保存模型权重、梯度、优化器状态、激活与 KV Cache。

容量规划上，以 7B 模型为例，仅 FP16 权重 ($N \times b$) 就占约 14 GB；全参数 AdamW 训练还需额外承载梯度、FP32 主参数、一阶/二阶动量与前向激活；在线推理则需为高并发 KV Cache ($2 \times L \times S \times B \times H_{kv} \times D \times b$) 与运行时 Workspace 预留充足空间。

### Roofline 模型

设某算子浮点运算量为 $F$、HBM 读写字节数为 $B$，定义算术强度为 $I = F / B$，Roofline 模型给出硬件可达到的性能上界：

$$
P \le \min\bigl(P_{\text{compute}},\; I \times BW_{\text{HBM}}\bigr)
$$

大 Batch 矩阵乘（如训练与推理 Prefill）数据复用度高，落在「算力受限区」；逐 token Decode 算术强度极低，落在「显存带宽受限区」。

排查硬件利用率偏低时，可使用 PyTorch Profiler 或 [NVIDIA Nsight Systems](https://docs.nvidia.com/nsight-systems/index.html) 沿时间线依次核对：是否存在 CPU-GPU 空隙与高频小 Kernel、矩阵是否命中 Tensor Core、HBM 带宽是否饱和、多卡通信是否阻塞以及是否因散热功耗降频。若希望动手练习 CUDA 编程，可参考 [CUDA 入门教程](https://developer.nvidia.com/zh-cn/blog/even-easier-introduction-cuda-2/) 与 [LeetGPU](https://leetgpu.com/) 。

## 网络与互联

随着模型参数与并行规模扩大，多卡与多机之间的通信延迟和带宽往往先于计算成为瓶颈。使用 `nvidia-smi topo -m` 查看节点拓扑时，可以看到设备间究竟经过高速 NVLink、PCIe 交换还是跨 CPU Socket 互联；跨节点通信则主要依托 InfiniBand 或基于以太网的 RoCE，并由集合通信库 NCCL 统一编排。

| 互联技术 | 连接范围与定位 | 典型用途 |
| :-- | :-- | :-- |
| **PCIe** | CPU、GPU、网卡与 NVMe 的通用高速串行总线 | 主机数据加载、无 NVLink 时 GPU 间 P2P、显存卸载 |
| **NVLink** | 单机或高密度机箱内 GPU 间点对点高速链路 | 高频层内 Tensor Parallel 与局部参数交换 |
| **NVSwitch** | 连接多块 GPU 的高速交换芯片 | 提供近似全互联的均匀高带宽域（如 8 卡单机） |
| **InfiniBand** | 跨服务器高性能网络，原生支持 RDMA | 大规模多机数据并行、流水线与专家并行 |
| **RoCE (v2)** | 在以太网上封装 UDP/IP 承载 RDMA | 复用以太网生态构建低延迟 AI 集群网络 |
| **NCCL** | 面向 NVIDIA GPU 的集合通信软件库 | 实现 All-Reduce、All-Gather、Reduce-Scatter 等原语 |

### PCIe

PCIe 常见 x16、x8 或 x4 通道，实际速率受协商代际、主板布线、Switch 与 NUMA 跨节点影响。大模型常见数据路径包括 `NVMe -> CPU DRAM -> GPU HBM`（数据与权重加载）以及 `NIC -> GPU`（满足硬件、Driver 与 IOMMU 条件时启用 GPUDirect RDMA 绕过 CPU 中转）。在 PyTorch `DataLoader` 中启用 `pin_memory=True` 与 `non_blocking=True` 可借助 DMA 将主机到设备拷贝与计算重叠。

### NVLink

Tensor Parallel 在每层前向和反向均需执行集合通信，PCIe 带宽与延迟很快会耗尽收益，必须依赖直连 GPU 显存路径的 NVLink（注意 NVLink 仅加速通信，不会把各卡 HBM 自动合并为单一逻辑显存）。当单机或整机柜 GPU 数量增加、两两直连端口不足时，NVSwitch 交换芯片为域内所有 GPU 提供均匀的高带宽全互联域，减少因拓扑不均造成的通信木桶效应。运行 NVSwitch 系统时需确保 Fabric Manager 等系统服务正常就绪。

### RDMA

传统 TCP/IP 协议栈需经过操作系统内核多次拷贝，无法满足千亿参数同步。远程直接内存访问 (RDMA) 允许网卡在授权内存区域间直接读写，结合 GPUDirect RDMA 更可免去 `GPU -> CPU -> NIC` 中转，主流实现有两类：

- **InfiniBand**：原生无损高性能网络，由主机通道适配器 (HCA) 、交换机与负责拓扑路由发现的 Subnet Manager 组成。排查时需结合 `ibstat` 与真实 NCCL 集合通信测试，避免仅凭 `iperf` TCP 吞吐误判。
- **RoCE (RDMA over Converged Ethernet)**：主流 RoCEv2 将 RDMA 封装进 UDP/IP 支持三层路由，但其本身不保证无损，必须联合交换机与网卡配置优先级流控 (PFC) 防丢包、显式拥塞通知 (ECN) 控速率，防止多对多突发集合通信引发 Pause Storm 或队列拥塞。

### NCCL

NCCL 向上层训练与推理框架提供五类核心原语，并在底层自适应选择 Ring 或 Tree 算法：

| 原语 | 行为语义 | 典型大模型用途 |
| :-- | :-- | :-- |
| **All-Reduce** | 汇总所有 Rank 数据并向全部 Rank 分发结果 | DDP 梯度同步、Tensor Parallel 层内聚合 |
| **All-Gather** | 收集各 Rank 分片并拼接为完整张量 | ZeRO-3 / FSDP 前向反向参数重建 |
| **Reduce-Scatter** | 求和规约并将不同切片分发给对应 Rank | ZeRO-2 / FSDP 梯度聚合切分 |
| **Broadcast** | 单一 Rank 将数据广播至其余 Rank | 初始参数同步与配置广播 |
| **Send / Recv** | 点对点单向数据收发 | Pipeline Parallel 相邻 Stage 间传递激活与梯度 |

进程组初始化后所有 Rank 的集合通信调用顺序必须完全一致，否则任一 Rank 异常分支跳过调用将导致全组挂起超时。性能与故障排查建议按以下顺序推进：

1. 使用 `nvidia-smi topo -m`、`ibdev2netdev` 与 `rdma link` 核对物理链路、NUMA 与 GPU-NIC 绑定；
2. 逐节点及跨节点运行 NCCL Tests（如 `./build/all_reduce_perf -b 8M -e 1G -f 2 -g 8`），重点观察 `busbw` 并排查拖慢全组的个别慢节点或丢包端口；
3. 开启 `NCCL_DEBUG=INFO NCCL_DEBUG_SUBSYS=NET,GRAPH` 核对实际选用的网卡、RDMA 通道与算法是否符合预期（注意调试日志勿长期暴露于生产环境）。

## AI 软件栈

AI 软件栈将上层深度学习框架中的张量运算逐层编译、调度并转化为 GPU 硬件指令。例如在容器中遇到 `CUDA unavailable`、未定义符号或线性层吞吐远低于预期时，沿着软件栈各层的职责边界逐级排查，往往能比盲目重装更快定位根因。

```mermaid
flowchart LR
    A[PyTorch / 框架] --> B[ATen / torch.compile]
    B --> C[cuBLAS / cuDNN / Triton 算子库]
    C --> D[CUDA Runtime]
    D --> E[NVIDIA Driver: libcuda.so & 内核模块]
    E --> F[GPU 硬件]
```

| 组件 | 核心职责 | 说明 |
| :-- | :-- | :-- |
| **NVIDIA Driver** | 管理 GPU 设备初始化、内存映射与内核提交 | 由内核模块 (`nvidia.ko`) 与用户态库 (`libcuda.so`) 组成 |
| **CUDA Toolkit** | 提供 `nvcc` 编译器、头文件与调试性能工具 | 仅编译自定义 `.cu` 扩展时必需，不等同于框架自带 Runtime |
| **cuBLAS** | 高性能线性代数库 | 实现矩阵乘法 (GEMM) 与批量矩阵运算 |
| **cuDNN** | 深度学习专用原语库 | 优化卷积、池化、归一化与部分注意力算子 |
| **Triton** | 基于 Python 语法的 GPU Kernel 语言与编译器 | 面向算子融合，亦作为 `torch.compile` Inductor 默认后端 |

### NVIDIA Driver

工程实践中常出现「`nvidia-smi` 正常而框架报错」或「系统版本与 PyTorch 版本不一致」的混淆，根源在于驱动与 CUDA 存在三层独立版本边界：

1. **Driver**：运行在操作系统层的设备访问底座。自 CUDA 11 起，Driver 在同一主版本内支持向后及小版本兼容 (Minor Version Compatibility) ，详细矩阵见 [NVIDIA CUDA 兼容性文档](https://docs.nvidia.com/deploy/cuda-compatibility/) 。
2. **CUDA Runtime**：程序运行期实际链接的动态库；预编译 PyTorch 安装包通常自带独立的 CUDA Runtime。
3. **CUDA Toolkit**：面向开发者的 `nvcc` 编译器与分析套件；即便主机未安装 Toolkit，预编译框架依然能正常调度 GPU，唯有现场编译自定义 CUDA C++ 扩展时才要求本地 `nvcc` 与 GCC/框架 ABI 匹配。

排查容器 GPU 不可用时，应按「宿主机 `lsmod | grep nvidia` 与 `/dev/nvidia*` -> 容器 [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/) 透传 -> 框架 `torch.cuda.is_available()` 与 `CUDA_VISIBLE_DEVICES`」自底向上逐层核对；集群运维还需监控驱动上报的 [Xid 错误码](https://docs.nvidia.com/deploy/xid-errors/) 与 ECC 状态。

### CUDA

[CUDA](https://docs.nvidia.com/cuda/cuda-c-programming-guide/) 将主机端代码 (Host Code) 与设备端内核 (Device Code) 分离。设备端按 Grid -> Block -> Warp（32 线程）-> Thread 组织并行计算，一维全局线程编号为 $\text{global\_id} = \text{blockIdx.x} \times \text{blockDim.x} + \text{threadIdx.x}$。开发者通过显式利用片上 Shared Memory 与同步原语组织协作访存，减少对慢速全局 HBM 的往返。遇到 CUDA OOM 时应优先使用显存分析工具定位模型、激活、KV Cache 或内存碎片来源，而不应仅靠高频清空缓存。

### cuBLAS

[cuBLAS](https://docs.nvidia.com/cuda/cublas/) 是 Transformer 线性投影与全连接层的核心算子库，通用矩阵乘法 (GEMM) 定义为：

$$
C = \alpha\,\mathrm{op}(A)\,\mathrm{op}(B) + \beta\,C
$$

对于 $A \in \mathbb{R}^{M \times K}$ 与 $B \in \mathbb{R}^{K \times N}$，一次 GEMM 含约 $2MNK$ 次浮点运算。cuBLAS 沿用列主序 (Column-major) ，而 PyTorch 张量默认为行主序 (Row-major) ，框架通过转置标记无缝对接。需要注意：Decode 阶段若 Batch 极小，$M, N$ 过小会导致每次 GEMM 算术量不足以摊平发射与读权重开销，此时应优先考虑批处理合并或算子融合。

### cuDNN

[cuDNN](https://docs.nvidia.com/deeplearning/cudnn/) 为卷积与归一化等操作维护多种底层实现，支持通过启发式或运行时基准搜索 (`torch.backends.cudnn.benchmark = True`) 选出最快算法。若视觉模型输入分辨率频繁变化，每次形状改变都会触发重搜索并引起延迟抖动，实践中应对常用输入形状分桶预热；需要严格实验复现时则需显式启用确定性算法并接受一定的吞吐折中。

### Triton

标准框架执行「读取 -> 归一化 -> 激活 -> 写回」等多个连续逐元素操作时，会反复启动 Kernel 并把中间张量写回 HBM。OpenAI 开源的 [Triton](https://triton-lang.org/) 允许开发者用类 Python 的 Block 级语法编写融合内核，将共享内存分配与 Warp 调度交由编译器翻译至 LLVM IR 与 PTX，在单次片上访存中完成多步计算。例如沿末维计算 $\text{RMSNorm}(x) = \frac{x}{\sqrt{\frac{1}{N}\sum_{i=1}^{N} x_i^2 + \epsilon}} \cdot g$ 的按行融合内核如下：

```python
import torch
import triton
import triton.language as tl

@triton.jit
def rmsnorm_kernel(x_ptr, w_ptr, y_ptr, eps, N, BLOCK: tl.constexpr):
    row = tl.program_id(0)
    offs = tl.arange(0, BLOCK)
    mask = offs < N
    x = tl.load(x_ptr + row * N + offs, mask=mask, other=0.0).to(tl.float32)
    w = tl.load(w_ptr + offs, mask=mask, other=0.0).to(tl.float32)
    mean_sq = tl.sum(x * x, axis=0) / N
    y = x * (1.0 / tl.sqrt(mean_sq + eps)) * w
    tl.store(y_ptr + row * N + offs, y, mask=mask)
```

自定义 Triton Kernel 需与参考实现核对非整除长度与低精度误差，并在升级编译器或 GPU 架构后重新验证基准性能。

## 存储系统

大模型训练与部署需要持续吞吐海量语料、原子化保存 TB 级检查点并快速分发模型权重。存储系统按延迟、吞吐与共享能力形成「本地 NVMe 缓存 -> 分布式文件系统 -> 对象存储」的三级架构：热数据与分片缓存放在本地 NVMe，共享检查点与中间数据置于分布式文件系统，而不可变的原始语料与归档权重则存放在高持久性的对象存储中。

| 存储层次 | 核心优势 | 主要局限 | 典型承载内容 |
| :-- | :-- | :-- | :-- |
| **NVMe SSD** | 极低延迟、多队列高并发、单机高吞吐 | 容量有限、节点间不直接共享 | 热数据预取缓存、编译产物、本地临时分片 |
| **分布式文件系统** | 提供统一 POSIX 命名空间与多机并行读写 | 大量小文件扫描易压垮元数据服务、跨区成本高 | 共享训练分片、多 Rank 分布式检查点 |
| **对象存储** | 海量扩展、高持久性、接口统一、成本低 | 随机小块读性能较差 | 原始语料归档、版本化数据集与模型仓库 |

### NVMe 缓存

NVMe 通过 PCIe 直连主机并支持大规模并行提交/完成队列。在带宽未饱和时，吞吐近似等于 $\text{IOPS} \times \text{单次 I/O 大小}$，因此顺序读取大块打包分片能最大化吃满吞吐，而海量小文件随机读仍会受限于文件系统元数据。工程上只应将可重建的热数据分片预取至本地 NVMe 缓存，按数据与分词器版本建目录隔离，切勿将唯一未备份的检查点仅留在本地盘。

### 分布式文件系统

Lustre（分离元数据服务器 MDS 与对象存储服务器 OSS）、IBM GPFS/Spectrum Scale 以及云原生架构的 JuiceFS（对象存储存数据 + 独立数据库存元数据）为集群提供了统一的共享目录视图。

保存分布式检查点时，直接覆盖同一目录若中途断电或进程崩溃，极易留下「部分 Rank 写入完成、部分缺失」的损坏快照。标准做法是利用 POSIX 同级目录重命名的原子性，先让各 Rank 将状态分片写入临时目录并同步刷盘，全部校验成功后写入清单再原子切换目录名：

```bash
mkdir -p ckpt-v7.tmp
# 各 rank 并行写入 ckpt-v7.tmp/model-rank-<rank>.safetensors 与优化器状态
printf '{"version": 7, "files": [...]}' > ckpt-v7.tmp/manifest.json
sync
mv ckpt-v7.tmp ckpt-v7
```

### 数据集分片

大规模语料必须避免百万级碎小文件压垮元数据服务。通常按样本数 $s$ 将数据打包为数百 MB 至数 GB 大小的顺序分片（总分片数 $S = \lceil N / s \rceil$），如 WebDataset 的 `{00000..00999}.tar` 序列或 Hugging Face `datasets` 使用的内存映射 Arrow 缓存（可通过 `HF_HOME` / `HF_DATASETS_CACHE` 指定路径，超大规模支持 `streaming=True` 流式读取）。

训练端按全局 Rank 与 Worker 数确定性分配分片，并在不可变的 `manifest.json` 中固化每个分片的 SHA-256 哈希、样本数、过滤规则与 Tokenizer 版本；数据删除与合规审计也必须沿清单依赖链覆盖所有派生副本与本地缓存。

### 模型文件格式

选择模型格式取决于分发场景、加载方的信任边界以及目标推理引擎：

| 格式 | 核心机制 | 优点与局限 | 适用场景 |
| :-- | :-- | :-- | :-- |
| **Safetensors** | 8 字节头长 + JSON 元数据（张量名/dtype/shape/偏移）+ 连续二进制张量块 | 零代码执行、支持 mmap 零拷贝与惰性分片加载，现由 PyTorch 基金会托管 | 公开权重分发与线上推理加载首选 |
| **PyTorch (`.pt`/`.bin`)** | 基于 Python `pickle` 序列化 | 可保存优化器、调度器等完整状态对象，但反序列化可执行任意代码 | 仅用于可信环境内的训练断点检查点 |
| **GGUF** | 单文件内嵌权重、K-quants 分块量化参数、词表与元数据 | 配合 mmap 按需加载，极大降低本地内存要求 | `llama.cpp` 等桌面、CPU 与边缘本地推理 |
| **ONNX** | 跨框架计算图与标准算子表示 | 解耦训练框架，便于端侧与 NPU 图编译器优化 | 跨运行时部署与硬件专用图优化 |

模型权重、配置文件 (`config.json`) 、Tokenizer 与聊天模板必须绑定为同一不可变版本打包分发；缺少 RoPE 参数或模板变动都会导致模型行为静默异常。对不可信来源的旧格式权重，必须在无密钥、无网络隔离环境中开启 `weights_only=True` 检查后再转换为 Safetensors（详见 [安全与对齐](./safety-and-alignment.md) ）。
