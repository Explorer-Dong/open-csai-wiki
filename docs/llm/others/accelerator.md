---
title: 计算硬件
---

大模型计算硬件负责执行矩阵乘法、归一化、激活与通信任务。例如将 70 GB 的模型权重装入 48 GB 显存时，单看峰值算力无法解决问题，必须同时权衡显存容量、HBM 带宽、互联拓扑、数值精度以及算子编译器生态。

| 工作负载 | 主要硬件约束 | 优先关注指标 |
| :-- | :-- | :-- |
| 数据预处理与请求调度 | 分支控制、串行逻辑、内存容量 | CPU 核数、单核主频、内存带宽、NUMA 拓扑 |
| 大模型训练 | 矩阵计算、模型状态显存、跨卡通信 | 低精度 Tensor FLOPS、HBM 容量、NVLink/RDMA 带宽 |
| 在线推理 Prefill | 长序列矩阵乘与注意力计算 | Tensor Core 吞吐、HBM 带宽 |
| 在线推理 Decode | 逐 token 权重与 KV Cache 读取 | HBM 带宽、显存容量、并发调度 |
| 端侧 / 边缘推理 | 功耗、散热、成本与算子支持度 | NPU 可用精度、内存共享带宽、编译器成熟度 |

## CPU

中央处理器 (Central Processing Unit, CPU) 擅长复杂控制流与通用调度，在大模型系统中承担文本解析、Tokenization、DataLoader 供数、GPU Kernel 发射、网关调度以及本地 CPU 推理等职责。

多路服务器采用非一致性内存访问 (NUMA) 架构：每个 CPU Socket 连接本地内存与特定 PCIe Root Complex，跨 Socket 访问远端内存会引入额外延迟。多卡任务应配合 `lscpu`、`numactl --hardware` 与 `nvidia-smi topo -m`，使 DataLoader 进程、主机内存与目标 GPU 位于同一 NUMA 节点，避免供数或主机到设备拷贝拖慢 GPU。使用 `llama.cpp` 等开展 CPU 推理时，线程数宜从物理核心数附近开始压测，超过内存带宽上限后继续增加线程反而会降低生成速度。

## GPU 与微架构

图形处理器 (Graphics Processing Unit, GPU) 通过大规模并行流式多处理器 (Streaming Multiprocessor, SM) 与高带宽显存加速张量计算。

### 线程层次与 SM 资源

```mermaid
flowchart LR
    A[Host CPU] --> B[GPU Grid]
    B --> C[Thread Block]
    C --> D[Warp: 32 Threads]
    D --> E[SM 计算单元 / Register / Shared Memory]
    E --> F[L2 Cache 与 HBM]
```

CUDA 将线程组织为 Grid、Thread Block 与以 32 线程为单位调度的 Warp。遇到条件分支时同一 Warp 内不同路径会串行执行 (Warp Divergence)。SM 内部的 Register File 与 Shared Memory 容量有限，单个 Kernel 若分配过多寄存器或共享内存会降低驻留 Warp 占比 (Occupancy)；而内存访问时应尽量保证相邻线程访问连续地址以合并内存事务，或通过分块 (Tiling) 将数据缓存在片上 Shared Memory 复用。

### Tensor Core 与混合精度

Tensor Core 是面向小块矩阵乘加 $D = A \times B + C$ 的专用单元，可在 FP16、BF16、TF32、FP8 等精度下提供远超普通 CUDA 核心的吞吐。训练通常采用 BF16/FP16 前向与 FP32 主参数/优化器状态混合精度（FP16 需配合 Loss Scaling 防下溢）。激活 Tensor Core 需要矩阵维度、Stride 与对齐满足 Tile 条件；在线 Decode 在小 Batch 下常受 HBM 带宽限制，即便 Tensor Core 可用也难以达到算力峰值。

### 典型 GPU 型号对比

| 型号 | 产品线 | CUDA 核心数 | 显存参考 | 典型定位 |
| :-- | :-- | --: | :-- | :-- |
| H200 | 数据中心 (Hopper) | 16,896 | 141 GB HBM3e（带宽约 4.8 TB/s） | 超大模型推理、长上下文高并发 |
| H100 | 数据中心 (Hopper) | 14,592 | 80 GB | FP8 训练与高吞吐在线推理 |
| H800 / A800 | 数据中心（特定区域版） | 14,592 / 6,912 | 80 GB（NVLink 约 400 GB/s） | 区域受限场景下的训练与部署 |
| A100 | 数据中心 (Ampere) | 6,912 | 40 / 80 GB | 通用训练与推理基线 |
| V100 | 数据中心 (Volta) | 5,120 | 32 GB | 首批引入 Tensor Core 的经典计算卡 |
| RTX 5090 / 4090 | 消费级 (Blackwell / Ada) | 21,760 / 16,384 | 32 GB / 24 GB | 个人实验与量化推理（无数据中心 NVLink/ECC） |

CUDA 核心数仅反映通用标量计算资源，不可跨架构直接换算大模型实际吞吐；采购与选型须以厂商具体 SKU 数据表及真实业务基准为准。

## TPU 与 NPU

- **TPU (Tensor Processing Unit)**：Google 专为机器学习设计的脉动阵列加速器，依托 XLA 编译器栈将计算图静态优化为设备指令与 Pod 切片分片通信，广泛采用 BF16。其对静态形状和规则控制流极友好，动态形状变化会触发昂贵的重编译，通常通过 Padding 与 Bucketing 控制输入档位。
- **NPU (Neural Processing Unit)**：泛指面向神经网络的专用处理器，覆盖数据中心训练卡至手机/PC 端侧低功耗单元。评估 NPU 时不能仅看整数峰值 TOPS，而应检查目标算子覆盖率（防止悄悄回退 CPU 执行）、动态维度支持、量化精度损失与端到端实测 tokens/s。

## HBM、Roofline 模型与容量估算

高带宽内存 (High Bandwidth Memory, HBM) 通过宽总线提供极高吞吐，保存权重、梯度、优化器状态、激活与 KV Cache。设某算子浮点运算量为 $F$、HBM 读写字节数为 $B$，则算术强度为 $I = F / B$，Roofline 模型给出可达到的性能上界：

$$
P \le \min\bigl(P_{\text{compute}},\; I \times BW_{\text{HBM}}\bigr)
$$

大 Batch 矩阵乘复用度高，落在算力受限区；逐 token Decode 算术强度极低，落在显存带宽受限区。容量方面，7B 模型仅 FP16 权重 ($N \times b$) 就占约 14 GB，全参数 AdamW 训练还需加上梯度、一阶/二阶动量与激活；推理则需为高并发 KV Cache ($2 \times L \times S \times B \times H_{kv} \times D \times b$) 与运行时 Workspace 预留充足空间。

排查硬件利用率偏低时，可使用 PyTorch Profiler 或 [NVIDIA Nsight Systems](https://docs.nvidia.com/nsight-systems/index.html) 沿时间线依次核对：是否存在 CPU-GPU 空隙与高频小 Kernel、矩阵是否命中 Tensor Core、HBM 带宽是否饱和、多卡通信是否阻塞以及是否因散热功耗降频。若希望动手练习 CUDA 编程，可参考 [CUDA 入门教程](https://developer.nvidia.com/zh-cn/blog/even-easier-introduction-cuda-2/) 与 [LeetGPU](https://leetgpu.com/) 。
