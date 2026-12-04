---
title: AI 软件栈
---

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

## Driver 与 CUDA 运行环境

### 驱动与三层版本边界

工程实践中常出现「`nvidia-smi` 正常而框架报错」或「系统版本与 PyTorch 版本不一致」的混淆，根源在于软件栈存在三层独立实体：

1. **Driver**：运行在操作系统层的设备访问底座。自 CUDA 11 起，Driver 在同一主版本内支持向后及小版本兼容 (Minor Version Compatibility)，详细矩阵见 [NVIDIA CUDA 兼容性文档](https://docs.nvidia.com/deploy/cuda-compatibility/) 。
2. **CUDA Runtime**：程序运行期实际链接的动态库；预编译 PyTorch 安装包通常自带独立的 CUDA Runtime。
3. **CUDA Toolkit**：面向开发者的 `nvcc` 编译器与分析套件；即便主机未安装 Toolkit，预编译框架依然能正常调度 GPU，唯有现场编译自定义 CUDA C++ 扩展时才要求本地 `nvcc` 与 GCC/框架 ABI 匹配。

排查容器 GPU 不可用时，应按「宿主机 `lsmod | grep nvidia` 与 `/dev/nvidia*` -> 容器 [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/) 透传 -> 框架 `torch.cuda.is_available()` 与 `CUDA_VISIBLE_DEVICES`」自底向上逐层核对；集群运维还需监控驱动上报的 [Xid 错误码](https://docs.nvidia.com/deploy/xid-errors/) 与 ECC 状态。

### CUDA 执行模型

[CUDA](https://docs.nvidia.com/cuda/cuda-c-programming-guide/) 将主机端代码 (Host Code) 与设备端内核 (Device Code) 分离。设备端按 Grid -> Block -> Warp（32 线程）-> Thread 组织并行计算，一维全局线程编号为 $\text{global\_id} = \text{blockIdx.x} \times \text{blockDim.x} + \text{threadIdx.x}$。开发者通过显式利用片上 Shared Memory 与同步原语组织协作访存，减少对慢速全局 HBM 的往返。遇到 CUDA OOM 时应优先使用显存分析工具定位模型、激活、KV Cache 或内存碎片来源，而不应仅靠高频清空缓存。

## 算子库与自定义融合内核

### cuBLAS 与 GEMM

[cuBLAS](https://docs.nvidia.com/cuda/cublas/) 是 Transformer 线性投影与全连接层的核心算子库，通用矩阵乘法 (GEMM) 定义为：

$$
C = \alpha\,\mathrm{op}(A)\,\mathrm{op}(B) + \beta\,C
$$

对于 $A \in \mathbb{R}^{M \times K}$ 与 $B \in \mathbb{R}^{K \times N}$，一次 GEMM 含约 $2MNK$ 次浮点运算。cuBLAS 沿用列主序 (Column-major)，而 PyTorch 张量默认为行主序 (Row-major)，框架通过转置标记无缝对接。需要注意：Decode 阶段若 Batch 极小，$M, N$ 过小会导致每次 GEMM 算术量不足以摊平发射与读权重开销，此时应优先考虑批处理合并或算子融合。

### cuDNN 算法选择

[cuDNN](https://docs.nvidia.com/deeplearning/cudnn/) 为卷积与归一化等操作维护多种底层实现，支持通过启发式或运行时基准搜索 (`torch.backends.cudnn.benchmark = True`) 选出最快算法。若视觉模型输入分辨率频繁变化，每次形状改变都会触发重搜索并引起延迟抖动，实践中应对常用输入形状分桶预热；需要严格实验复现时则需显式启用确定性算法并接受一定的吞吐折中。

### Triton 算子融合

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
