---
title: 网络与互联
---

随着模型参数与并行规模扩大，多卡与多机之间的通信延迟和带宽往往先于计算成为瓶颈。使用 `nvidia-smi topo -m` 查看节点拓扑时，可以看到设备间究竟经过高速 NVLink、PCIe 交换还是跨 CPU Socket 互联；跨节点通信则主要依托 InfiniBand 或基于以太网的 RoCE，并由集合通信库 NCCL 统一编排。

| 互联技术 | 连接范围与定位 | 典型用途 |
| :-- | :-- | :-- |
| **PCIe** | CPU、GPU、网卡与 NVMe 的通用高速串行总线 | 主机数据加载、无 NVLink 时 GPU 间 P2P、显存卸载 |
| **NVLink** | 单机或高密度机箱内 GPU 间点对点高速链路 | 高频层内 Tensor Parallel 与局部参数交换 |
| **NVSwitch** | 连接多块 GPU 的高速交换芯片 | 提供近似全互联的均匀高带宽域（如 8 卡单机） |
| **InfiniBand** | 跨服务器高性能网络，原生支持 RDMA | 大规模多机数据并行、流水线与专家并行 |
| **RoCE (v2)** | 在以太网上封装 UDP/IP 承载 RDMA | 复用以太网生态构建低延迟 AI 集群网络 |
| **NCCL** | 面向 NVIDIA GPU 的集合通信软件库 | 实现 All-Reduce、All-Gather、Reduce-Scatter 等原语 |

## 机内互联：PCIe、NVLink 与 NVSwitch

### PCIe 数据路径

PCIe 常见 x16、x8 或 x4 通道，实际速率受协商代际、主板布线、Switch 与 NUMA 跨节点影响。大模型常见数据路径包括 `NVMe -> CPU DRAM -> GPU HBM`（数据与权重加载）以及 `NIC -> GPU`（满足硬件、Driver 与 IOMMU 条件时启用 GPUDirect RDMA 绕过 CPU 中转）。在 PyTorch `DataLoader` 中启用 `pin_memory=True` 与 `non_blocking=True` 可借助 DMA 将主机到设备拷贝与计算重叠。

### NVLink 与 NVSwitch

Tensor Parallel 在每层前向和反向均需执行集合通信，PCIe 带宽与延迟很快会耗尽收益，必须依赖直连 GPU 显存路径的 NVLink（注意 NVLink 仅加速通信，不会把各卡 HBM 自动合并为单一逻辑显存）。当单机 GPU 数量增加、两两直连端口不足时，NVSwitch 交换芯片为机内所有 GPU 提供均匀的高带宽全互联域，减少因拓扑不均造成的通信木桶效应。运行 NVSwitch 系统时需确保 Fabric Manager 等系统服务正常就绪。

## 跨节点 RDMA：InfiniBand 与 RoCE

传统 TCP/IP 协议栈需经过操作系统内核多次拷贝，无法满足千亿参数同步。远程直接内存访问 (RDMA) 允许网卡在授权内存区域间直接读写，结合 GPUDirect RDMA 更可免去 `GPU -> CPU -> NIC` 中转：

- **InfiniBand**：原生无损高性能网络，由主机通道适配器 (HCA)、交换机与负责拓扑路由发现的 Subnet Manager 组成。排查时需结合 `ibstat` 与真实 NCCL 集合通信测试，避免仅凭 `iperf` TCP 吞吐误判。
- **RoCE (RDMA over Converged Ethernet)**：主流 RoCEv2 将 RDMA 封装进 UDP/IP 支持三层路由，但其本身不保证无损，必须联合交换机与网卡配置优先级流控 (PFC) 防丢包、显式拥塞通知 (ECN) 控速率，防止多对多突发集合通信引发 Pause Storm 或队列拥塞。

## 集合通信库 NCCL 与故障排查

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
