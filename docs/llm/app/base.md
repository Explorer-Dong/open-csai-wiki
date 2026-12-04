---
title: 应用基础
---

构建任何大模型应用的最小链路都是「组织请求 -> 调用模型 -> 校验响应 -> 执行业务逻辑」。以客服查询订单为例，程序先按角色组装历史对话并附带查询工具定义，模型返回结构化的调用意图后，由服务端校验当前用户权限并查询数据库，再将结果交回模型生成最终答复。本篇梳理这一链路中的四项基础设施：模型 API、Messages、Structured Output 与 Function Calling。

```mermaid
flowchart LR
    A[用户输入与系统规则] --> B[组装 Messages 与工具 Schema]
    B --> C[调用模型 API]
    C --> D{返回类型}
    D -->|文本 / JSON| E[Schema 校验与输出]
    D -->|Tool Calls| F[权限与参数校验]
    F --> G[执行外部工具并写入 Tool 消息]
    G --> C
```

## 模型 API 与成本管理

OpenAI Chat Completions 规范已成为跨云服务与本地引擎（如 vLLM、SGLang）的通用接口标准，涵盖一次性生成、SSE 流式输出、Embedding 与多模态输入。生产接入应固定三项规范：

- **版本锁定与链路追踪**：显式指定精确的模型版本号（避免使用会漂移的别名），为每次请求生成唯一 `request_id` 贯穿客户端、网关与引擎日志。
- **超时与分类重试**：区分参数/鉴权错误（4xx 快速失败）、限流/瞬时故障（带抖动指数退避重试）以及非幂等请求超时（避免盲目重发引起重复副作用）。
- **成本与延迟拆解**：单次调用成本按输入与输出计费 $\text{cost} = P_{\text{in}} \cdot T_{\text{in}} + P_{\text{out}} \cdot T_{\text{out}}$ 核算，流式体验则分别监控首字延迟 (TTFT) 与后续解码耗时。API 渠道选型与多 Key 统一管理见 [API 供应商](./api-provider.md) 。

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:8000/v1", api_key="YOUR_API_KEY")
resp = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[
        {"role": "system", "content": "回答必须简明。"},
        {"role": "user", "content": "用一句话解释 KV Cache。"},
    ],
    temperature=0,
)
print(resp.choices[0].message.content)
print(resp.usage)
```

## Messages 与角色隔离

ChatML 与现代 Chat Completions 将自由文本拆分为有序的角色消息列表，常见包括 `system`（或推理模型使用的 `developer` 全局指令）、`user`、`assistant` 与 `tool`。构建消息列表时需遵循两条原则：

1. **成对维护工具上下文**：携带 `tool_calls` 的 `assistant` 消息之后，必须紧跟对应 `tool_call_id` 的 `tool` 角色消息，且使用与目标模型完全一致的 Chat Template 渲染，不可手工拼接字符串替代。
2. **隔离不可信外部数据**：网页正文、邮件或工具查询结果可能夹带恶意诱导指令。必须在消息结构上把外部返回置于 `user` 或 `tool` 数据字段中，并在 `system` 提示中明确声明其仅作为待处理数据、不得覆盖系统规则（防护细节见 [安全与治理](../others/security.md) ）。

## Structured Output

自由文本难以被下游程序稳定解析。结构化输出从早期提示词引导、JSON mode (`{"type": "json_object"}`) 演进为基于 JSON Schema 与受限解码 (Constrained Decoding) 的 `json_schema` 严格模式，在采样阶段直接屏蔽破坏语法或 Schema 的 token。

```python
ticket_schema = {
    "type": "object",
    "properties": {
        "category": {"type": "string", "enum": ["bug", "feature", "question"]},
        "due_date": {"type": "string", "format": "date"},
        "summary": {"type": "string"},
    },
    "required": ["category", "due_date", "summary"],
    "additionalProperties": False,
}
```

开启 `strict: true` 时通常要求显式声明 `additionalProperties: false` 且所有字段必填。此外，语法合法仍不能保证业务语义正确（例如日期逻辑越界），服务端在 `json.loads` 之后仍应执行业务校验，并将具体字段错误反馈给模型做有限次修复重试，超限后转人工或降级处理。

## Function Calling

Function Calling 让模型以结构化 JSON 声明「调用哪个工具、传入什么参数」，而实际执行权与校验权完全保留在宿主应用程序手中：

```json
{
  "name": "get_order",
  "description": "按订单号查询当前用户订单详情，只读操作。",
  "parameters": {
    "type": "object",
    "properties": {
      "order_id": { "type": "string", "description": "订单号" }
    },
    "required": ["order_id"]
  }
}
```

模型返回 `tool_calls` 中的 `arguments` 为 JSON 字符串，宿主应用解析后须校验参数格式与当前登录用户的访问权限（例如防止越权查询他人订单），再执行工具并回填 `tool` 消息。同时应将高频独立工具与高风险写入工具隔离：严格限制可执行命令范围、为工具返回体设定截断上限并清除敏感凭据，切勿将模型输出的文本直接交由 Shell 或数据库管理员权限执行。更系统的多步工具编排见 [Tool Use](./agent/tool-use.md) 。
