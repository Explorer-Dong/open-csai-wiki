---
title: 其他
---

本章节整合大模型运行与治理所需的底层 AI 基础设施以及贯穿全生命周期的安全与合规体系。前者决定了训练与推理能否在稳定、高效、低成本的硬件与软件栈上运行；后者覆盖从权重加载、语料合规、接口防护到 Agent 沙箱与法律法规的全栈安全边界。

## 基础设施与治理分层

```mermaid
flowchart TB
    A[计算硬件：CPU / GPU / TPU / NPU / HBM] --> B[网络与互联：PCIe / NVLink / IB / RoCE / NCCL]
    B --> C[AI 软件栈：Driver / CUDA / cuBLAS / cuDNN / Triton]
    C --> D[存储与托管：NVMe / 分布式文件系统 / 模型格式 / Hugging Face]
    D --> E[全栈安全与治理：权重、数据、部署、应用与合规]
```

自底向上来看，AI 基础设施涵盖硬件算力与高速互联、软件编译与算子库、存储与模型分发平台三层底座，并在所有环节叠加统一的安全与审计边界。

## 章节导览

| 专题 | 主要内容 | 说明 |
| :-- | :-- | :-- |
| [计算硬件](./accelerator.md) | CPU/NUMA、GPU 微架构与 Tensor Core、TPU/NPU、HBM 与 Roofline 模型 | 理解算力、显存容量与内存带宽上限 |
| [网络与互联](./network.md) | PCIe、NVLink/NVSwitch、InfiniBand/RoCE 与 NCCL 集合通信 | 理解单机互联与跨节点 RDMA 通信瓶颈 |
| [AI 软件栈](./software.md) | Driver、CUDA/NVCC、cuBLAS、cuDNN 与 Triton 融合内核 | 掌握框架算子到底层指令的映射与版本排障 |
| [存储系统](./storage.md) | 分层存储、NVMe 缓存、分布式文件系统、数据集分片与模型文件格式 | 保障供数效率、检查点原子发布与格式安全 |
| [Hugging Face](./huggingface.md) | HF CLI 鉴权、下载、上传、缓存路径与国内镜像/ModelScope 替代 | 模型与数据集拉取与托管操作指南 |
| [安全与治理](./security.md) | 权重安全、训练隐私投毒、部署鉴权隔离、注入/沙箱防护与合规治理 | 落实全生命周期安全边界与可追溯审计 |

## 架构参考

延伸阅读与全景资料：

- [Efficient Attention Methods](https://attention-survey.github.io/files/Attention_Survey.pdf)
- [大模型技术博客 - 知乎猛猿](https://zhuanlan.zhihu.com/p/654910335)
- [Infrasys-AI/AIInfra](https://github.com/Infrasys-AI/AIInfra)

> [!tip]- AI Infra 架构图参考
>
> [The Generative AI Infrastructure Landscape by Segmind](https://blog.segmind.com/the-generative-ai-infrastructure-landscape-by-segmind/)
>
> <img src="https://cdn.dwj601.cn/images/20251026131940988.png" alt="The Generative AI Infrastructure Landscape" />
>
> [Infrasys-AI/AIInfra](https://github.com/Infrasys-AI/AIInfra)
>
> <img src="https://cdn.dwj601.cn/images/20251026131637435.jpg" alt="大模型系统全栈" />
>
> [AI Data Infrastructure Value Chain](https://www.felicis.com/insight/ai-data-infrastructure)
>
> <img src="https://cdn.dwj601.cn/images/20251026131735769.png" alt="AI Data Infrastructure Value Chain" />
