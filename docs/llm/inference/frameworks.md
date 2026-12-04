---
title: 推理框架
---

推理框架负责权重加载、高效算子调度、KV Cache 管理、请求批处理以及服务接口暴露。面对不同硬件平台与业务形态，主流框架在运行时灵活性、静态编译优化与端侧跨平台之间做出了不同权衡。

| 框架 | 核心机制与定位 | 典型适用场景 |
| :-- | :-- | :-- |
| **vLLM** | PagedAttention、Continuous Batching、OpenAI 兼容服务 | 数据中心 GPU 通用高并发在线服务 |
| **SGLang** | RadixAttention 前缀树缓存、程序化前端语言、受限结构化解码 | 多轮 Agent、共享长前缀、JSON/正则硬约束生成 |
| **TensorRT-LLM** | 构建期静态图编译与算子融合、In-flight Batching、FP8/INT4 引擎 | NVIDIA GPU 上形状相对确定、追求极致吞吐延迟的生产负载 |
| **llama.cpp** | 纯 C/C++ 运行时、GGUF 单文件载体、Metal/CUDA/Vulkan 混合卸载 | 个人设备、CPU、Mac 与边缘端本地推理 |

## vLLM

[vLLM](https://github.com/vllm-project/vllm) 依托 [PagedAttention](./optimization.md#pagedattention) 将 KV Cache 切块管理，并与连续批处理结合，在保障高显存利用率的同时提供开箱即用的 OpenAI 兼容服务端与多卡张量并行支持（如 `vllm serve <model-path> --host 127.0.0.1 --port 8000`）。配置容量时应先扣除权重与运行时固定显存开销，再结合 `gpu_memory_utilization` 估算可用 KV 块容量；若线上频繁发生抢占或排队，需相应调节并发序列上限、最大上下文或引入量化与多卡并行。

## SGLang

[SGLang](https://docs.sglang.io/) 聚焦结构化生成与多步 LLM 程序执行。其核心组件包括：

- **RadixAttention**：将 KV Cache 组织为前缀树 (Radix Tree) 并按 LRU 淘汰，使具有相同前缀的多轮对话、Few-shot 与 Agent 调用链自动共享中间计算，显著降低 TTFT。
- **零开销受限解码**：基于压缩有限状态机在采样阶段屏蔽不合法 token，高效支持正则表达式与 JSON Schema 硬约束输出。
- **前端程序编排**：支持在单次程序声明中串联多轮生成、条件分支与并行采样，减少客户端与服务端间的多次网络往返；服务可通过 `python -m sglang.launch_server --model-path <model>` 启动。

## TensorRT-LLM

[TensorRT-LLM](https://nvidia.github.io/TensorRT-LLM/) 延续 NVIDIA TensorRT「构建期静态编译、运行期高效执行」的范式，通过 `trtllm-build` 将模型权重编译为针对特定 GPU 架构、并行拓扑及量化精度（FP16、FP8 或 AWQ/SmoothQuant INT4）深度优化的 Engine，并配合 In-flight Batching 运行。该路线在主流架构与相对确定的请求形状区间内可获得极具竞争力的稳态吞吐，代价是首次构建耗时较长，且升级 CUDA/TensorRT 版本或超出预设 `max_batch_size`/`max_seq_len` 时需要重新编译或走回退路径。

## llama.cpp

[llama.cpp](https://github.com/ggml-org/llama.cpp) 以极少外部依赖的纯 C/C++ 实现实现了跨平台本地推理，并定义了统一的 [GGUF](https://github.com/ggml-org/ggml/blob/master/docs/gguf.md) 单文件格式以打包超参数、词表、量化配置与权重（常用 `./llama-server -m model.Q4_K_M.gguf -c 8192 -t 8 -ngl 32 --port 8080` 启动本地服务）。其核心工程特性包括：

- **K-quants 分块量化**：以块为单位保存权重与缩放因子，在 2-6 bit（如主流平衡点 `Q4_K_M`）下于内存占用、带宽速度与输出精度间灵活折中。
- **混合卸载 (`-ngl`) 与线程控制 (`-t`)**：允许将部分模型层卸载至 GPU（支持 CUDA、Apple Metal、Vulkan 等后端）而将剩余层保留在 CPU 运行，在显存受限的消费级设备上平衡可用性与响应速度。

## 选型与生产验证清单

实际选型应使用与线上一致的输入输出长度分布与并发流量对候选框架进行同台基准测试（如大量复用系统提示时需重点考察 Prefix Caching 命中收益），上线前核对五项清单：

1. 模型架构、Tokenizer 与聊天模板渲染是否完全兼容；
2. 目标量化方案、多卡并行策略与最大上下文是否稳定可用；
3. 结构化输出与 Tool Calling 流式事件是否严格符合客户端协议；
4. 流式中断取消、超时与标准错误码行为是否明确；
5. 真实流量压测下的质量回归、P95 TTFT/TPOT 与显存安全冗余是否达标。
