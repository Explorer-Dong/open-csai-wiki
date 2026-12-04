---
title: 服务部署与性能
---

当模型完成推理引擎接入后，还需要部署层将其包装为可路由、可扩缩、可观测且能自愈的在线服务。定位线上故障（如交互卡顿或成本飙升）时，需要沿着「API 网关 -> 负载均衡 -> 请求调度 -> 推理引擎 -> 指标监控」的完整链路拆解 TTFT、TPOT、吞吐、并发与单位任务成本。

```mermaid
flowchart LR
    A[客户端] --> B[API 网关：校验、限流、鉴权]
    B --> C[负载均衡：基于 Token 预算与前缀亲和路由]
    C --> D[推理副本：调度、Prefill 与 Decode]
    D --> E[SSE 流式响应]
    D -. 请求 ID 关联 .-> F[分层监控、追踪与故障恢复]
```

## 服务接口与调度均衡

### OpenAI-compatible API

对外统一暴露 `/v1/chat/completions` 等 OpenAI 兼容接口可以大幅降低客户端迁移成本（接口字段参考 [OpenAI Chat Completions API](https://platform.openai.com/docs/api-reference/chat/create) ），但「协议兼容」并不自动保证「语义完全一致」。上线前必须验证三项核心细节：

- **非流式与流式事件**：流式响应遵循 SSE (`data: {json}` ... `data: [DONE]`)；工具调用场景下，客户端需按 `index` 增量拼接分散在多个 `delta.tool_calls` chunk 中的 JSON 参数，不能逐片直接解析。
- **结构化错误语义**：模型不存在、认证无效或触发限流时应返回规范的 `error` 对象（含 `message`、`type`、`code`），让调用方机器可识别地决定快速失败或重试。
- **边界校验**：在网关层显式校验 `model` 名称、最大上下文、最大输出长度及支持的采样参数，拒绝非法载荷透传至底层引擎。

### 请求调度与负载均衡

在副本内部，调度器通常基于连续批处理协同使用 `max_num_seqs`（序列数口径）与 `max_num_batched_tokens`（token 总量口径）。为防止长上下文任务阻塞短交互请求，可采用基于虚拟完成时间 $V_i = S_i + \frac{l_i}{w_i}$ 的加权公平排队 (WFQ) 配合配额限制（避免低优先级饥饿），或在显存紧张时启用抢占策略（将 KV Cache Swap 至 CPU 内存或直接丢弃重算）。

在多副本之间，普通 Web 服务的「轮询」或「最少连接」策略无法感知请求长度的巨大差异——十个短连接与十个 32K 长连接的资源消耗相差数十倍。推理负载均衡应基于各副本剩余空闲 token 预算 $\text{score}_i = C_{\max,i} - B_{\text{active},i}$ 进行路由；若同时需要提高 Prefix Caching 命中率，可结合基于请求前缀的一致性哈希在「缓存亲和」与「负载打散」之间取得折中，并确保所有同组副本的权重、量化与模板版本完全一致。

## 扩缩容、监控与容错

### 自动扩缩容

推理副本启动涉及镜像拉取、大模型权重加载与显存预热，冷启动常耗时数分钟；同时进行中的请求绑定了本机 KV Cache，无法像无状态 Web 请求那样直接热迁移。因此扩缩容配置需遵循两项原则：

- **信号前置与就绪门禁**：仅看 GPU 利用率往往存在严重滞后，推荐以「排队 token 数」或「P95 TTFT」结合 [KEDA](https://keda.sh/docs/) 或 [Kubernetes HPA](https://kubernetes.io/docs/tasks/run-application/horizontal-pod-autoscale/) 公式 $\text{desiredReplicas} = \lceil \text{currentReplicas} \times \frac{\text{current}}{\text{desired}} \rceil$ 提前触发扩容，并结合 `readinessProbe` 确认权重加载完成才接入新流量。
- **防抖动与优雅下线**：扩容与缩容分别设置独立稳定窗口（如缩容 `stabilizationWindowSeconds: 300`），保留最小暖池副本；缩容时先从负载均衡摘流，等待已有流式请求自然结束后再销毁实例。

### 分层监控与容错机制

为每次请求分配全局唯一的 `request_id` 贯穿网关、调度与引擎日志，参照 [Google SRE 监控指南](https://sre.google/sre-book/monitoring-distributed-systems/) 的「延迟、流量、错误、饱和度」四黄金信号及错误预算搭建四层监控体系（指标口径可参考 [inference-perf](https://github.com/kubernetes-sigs/inference-perf/blob/main/docs/metrics.md) ）：

| 监控层次 | 核心指标 | 排查指向 |
| :-- | :-- | :-- |
| **服务层** | QPS、错误率、P50/P95/P99 TTFT 与 TPOT | 用户直接感知的可用性与延迟表现 |
| **推理层** | 输入/输出 tokens/s、Prefill/Decode 耗时、KV Cache 命中率、抢占次数 | 区分瓶颈来自队列等待、计算还是缓存分配 |
| **硬件层** | GPU 利用率、显存占用、功耗、温度、网卡吞吐 | 判断显存带宽饱和或硬件健康故障 |
| **质量层** | 空输出率、JSON 解析失败率、工具报错率、Goodput（有效完成比） | 防止出现「吞吐很高但返回全错」的虚假健康 |

容错设计应严格区分「瞬态故障」（网络抖动、临时限流）与「确定性错误」（参数非法、权限不足）：前者由客户端携带幂等 ID（防止有副作用的工具重复执行）配合带随机抖动的指数退避 $\text{delay} = \min(\text{cap}, \text{base} \times 2^{\text{attempt}}) + \text{jitter}$ 有限重试；后者直接快速失败。当单副本发生 GPU OOM 时，健康检查将其摘除隔离，由其余副本吸收波动并完成自动重启预热。

## 性能指标与成本核算

### TTFT、TPOT 与端到端延迟

一次输出 $n_{\text{out}}$ 个 token 的端到端延迟由首 token 时间 (TTFT) 与逐 token 输出时间 (TPOT) 共同决定：

$$
\text{TTFT} = t_{\text{queue}} + t_{\text{prefill}} + t_{\text{step}} + t_{\text{net}}, \qquad
\text{TPOT} = \frac{t_{\text{last}} - t_{\text{first}}}{n_{\text{out}} - 1}, \qquad
t_{\text{e2e}} = \text{TTFT} + (n_{\text{out}} - 1) \times \text{TPOT}
$$

- **排查 TTFT 恶化**：必须打点拆分排队时间 $t_{\text{queue}}$（若高则扩容或调优调度优先级）与 Prefill 计算时间 $t_{\text{prefill}}$（若高则启用 Prefix Caching 或缩短冗余输入），并分别评测冷缓存与热缓存表现。
- **排查 TPOT 恶化**：Decode 每步读取全量模型权重与历史 KV Cache，受显存带宽限制；并发升高导致 Decode Batch 变大或引发 KV 抢占、多卡 TP 通信拉长时，p95 TPOT 会显著恶化，需相应调优 Batch 上限、PagedAttention 与高速互联。

### 吞吐、并发与成本

吞吐统计需严格区分输入吞吐 $T_{\text{in}} = N_{\text{prompt}} / \Delta t_{\text{prefill}}$、输出吞吐 $T_{\text{out}} = N_{\text{output}} / \Delta t_{\text{decode}}$ 与总吞吐。并发口径亦须区分「活跃请求数」与「活跃 token 预算 $B_{\text{active}} = \sum (n_r^{\text{prompt}} + n_r^{\text{generated}})$」，两者通过 Little's Law ($L = \lambda \times W$) 与平均延迟耦合。工程实践中应绘出「并发度-延迟-吞吐」曲线，将**满足 P95 SLO 的最大并发**（而非 GPU 即将 OOM 的极限）作为容量上限，并将交互式低延迟业务与离线高吞吐批任务拆分为独立配置队列。

最终成本决策不应止步于「每 token 单价」$n_{\text{in}} p_{\text{in}} + n_{\text{out}} p_{\text{out}}$，而应结合 Goodput 落到**每个成功交付任务的综合成本**：

$$
C_{\text{task}} = \frac{C_{\text{total}}}{N_{\text{success}}}
$$

若激进量化虽压低了单 token 算力价格，却导致输出格式频繁出错并引发客户端大量重试，分母 $N_{\text{success}}$ 下降、分子算力消耗上升，最终每任务实际成本反而更高。
