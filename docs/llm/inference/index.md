---
title: 推理
---

大模型推理关注如何将训练完成的权重转化为稳定、低延迟、高吞吐且成本可控的在线服务。从单卡自回归计算到分布式集群与线上治理，各层技术依次解决显存、带宽、并发与服务可用性问题。

## 在线推理链路

```mermaid
flowchart LR
    A[客户端请求] --> B[网关鉴权与负载均衡]
    B --> C[Continuous Batching 调度]
    C --> D[Prefill 计算并生成 KV Cache]
    D --> E[Decode 逐 token 生成与 Sampling]
    E --> F[SSE 流式返回与监控记录]
```

一次完整的在线请求首先经过网关鉴权与基于 token 预算的路由分发，在引擎内部经历计算密集的 Prefill 与显存带宽受限的 Decode 两个阶段，最后通过 SSE 流式返回客户端，并由分层监控体系记录延迟与有效产出。

## 章节导览

| 专题 | 核心内容 | 解决的关键问题 |
| :-- | :-- | :-- |
| [推理基础](./base.md) | 自回归生成、Prefill 与 Decode、KV Cache、Sampling 与停止条件 | 理解推理阶段延迟与显存消耗的根源 |
| [推理优化](./optimization.md) | FlashAttention、PagedAttention、Continuous Batching、Prefix Caching、Chunked Prefill、投机解码、CUDA Graph | 突破访存瓶颈与显存碎片，压低延迟并提高吞吐 |
| [模型压缩](./compression.md) | 训练后量化 (PTQ)、GPTQ/AWQ/NF4、结构化与非结构化剪枝 | 在可控精度损失内压缩显存占用与访存带宽 |
| [分布式推理](./distributed.md) | 张量并行、流水线并行、专家并行、Prefill/Decode 分离 | 解决单卡显存不足与大并发下阶段互相干扰问题 |
| [推理框架](./frameworks.md) | vLLM、SGLang、TensorRT-LLM、llama.cpp | 对比主流推理引擎的技术路线与适用部署环境 |
| [服务部署与性能](./deployment.md) | OpenAI 兼容协议、调度均衡、扩缩容、监控容错、TTFT/TPOT/吞吐/成本 | 构建高可用、可观测且满足 SLO 的在线推理服务 |
