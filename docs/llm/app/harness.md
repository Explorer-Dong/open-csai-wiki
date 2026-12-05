---
title: Harness
icon: material/tools
---

2026 年初，Harness 一词火爆网络，该词在中文语境下可以理解为约束，于是就有了下面的公式：

$$
\text{Agent} = \text{Model} + \text{Harness}
$$

即：Agent 就是模型在约束下的独立个体。但无论怎样，LLM 的输出都只是文本，Harness 的最终目标都只是让 LLM 输出的文本更符合任务预期。

## Harness 的定义

每个人对 Harness 的理解都不同，我将其定义为：工具调度与工具执行的软件包。

工具调用 (Tool Use) 让模型从简单的对话机器人变成了能干活的智能体。一切都要从 [一个循环](https://www.xiaohongshu.com/explore/6b01489e000000002a026075?xsec_token=ABTTN9O-sQAZ_mjPHF8LRASWysHpMMy1OpXTcjhgzAbJc=&xsec_source=pc_followed) 说起：

<video controls loop src="https://cdn.dwj601.cn/videos/20261204-231400-38c12ddb.mp4"></video>

其核心思想就是把所有工具的接口 (Tool List) 按照模型厂商训练时定义的规范传递给 Model API。例如：工具名称、工具描述和工具参数。模型接收到这些工具信息后会输出结构化的调用信息 (Tool Calls)，Harness 会解析这些调用信息然后调用对应的工具，最后将工具的执行结果 (Observation) 拼接到 Prompt 里再次传给模型。不断循环直到模型认为可以结束了，输出最终的结果。

围绕 Tool Use 展开的一系列工程，就变成了所谓的 Harness。例如：

- 检索：提供一个搜索工具和网页抓取工具就变成了所谓的 Web Agent，或者高级点叫 Deep Research Agent。提供一个文本检索工具以及文档向量化就变成了所谓的检索生成增强 (Retrieval-Augmented Generation, RAG)。
- 记忆：提供一个总结工具和一个数据入库与检索工具就变成了所谓的带有记忆的 Personal Agent。
- 剪辑：提供一个建模工具、生图生视频工具、剪视频工具就变成了所谓的 Video Agent。
- 子 Agent：提供一个创建 Agent 的工具再加上一些通信规则就是所谓的 Sub-agent。
- 多 Agent：提供一个创建多个 Agent 的工具再加上一些通信规则就是所谓的 Multi-Agent。
- 工具管理：鉴于模型上下文有限，而工具无限，我们需要控制每次传给模型的 Tool 数量，于是就有了工具调度，比如工具搜索。

再回头看 Harness 的定义，应该就很清晰了：Harness 本质就是给 Model 提供了一个工具调度和工具执行的软件包。我们将这一个整体统称为 Agent。

## Tool 的生命周期

一次典型的工具调用流程如下：

```mermaid
sequenceDiagram
    participant U as User
    participant M as LLM
    participant T as Tool

    U->>M: System & User Prompr + Tool List
    M->>T: Tool Call
    T->>M: Observation
    M->>U: Final Answer
```

## Tool 的标准化协议

模型上下文协议 (Model Context Protocol, [MCP](https://modelcontextprotocol.io/)) 是 Anthropic 于 2024 年推出的协议 [^mcp-anthropic]，旨在标准化大模型与外部工具之间的交互方式。

[^mcp-anthropic]: [Introducing the Model Context Protocol
](https://www.anthropic.com/news/model-context-protocol)

### 产生背景

我们先看看，最开始大家是怎么编写工具调用代码的。

```mermaid
---
title: "Without MCP (3×3=9)"
---

graph TB
    A1[Codex]
    A2[Claude Code]
    A3[Antigravity]

    T1[GitHub]
    T2[PostgreSQL]
    T3[Filesystem]

    A1 --> T1
    A1 --> T2
    A1 --> T3

    A2 --> T1
    A2 --> T2
    A2 --> T3

    A3 --> T1
    A3 --> T2
    A3 --> T3
```

如上图所示，在没有 MCP 的情况下，每种应用都需要针对不同的外部工具设计对应的接口，如果有 $N$ 种应用和 $M$ 种外部工具，那么开发者就需要写 $N\times M$ 种接口。这对于日渐丰富的应用和规模庞大的外部工具来说是难以实现的。

```mermaid
---
title: "With MCP (3+3=6)"
---

graph TB
    B1[Codex]
    B2[Claude Code]
    B3[Antigravity]

    MCP[MCP]

    S1[GitHub]
    S2[PostgreSQL]
    S3[Filesystem]

    B1 --> MCP
    B2 --> MCP
    B3 --> MCP

    MCP --> S1
    MCP --> S2
    MCP --> S3
```

如上图所示，加上 MCP 之后，就可以将接口数量降低到 $N+M$ 种。这将实现复杂度从平方级直接降低到了线性级。

所以 MCP 核心思想，就是通过一个中间件，将 $O(n\times m)$ 的集成问题优化到 $O(n + m)$。这是一种很经典的多对多集成问题，历史上已经有类似的问题与解决方案。例如 USB 接口解决了多种 PC 与多种设备的互联问题；HTTP 协议解决了多种浏览器与多种网站的数据传输问题。

### 特性分析

一般地，我们将 Codex、Claude Code 等工具调用方称为 MCP Client，将工具调度与执行方称为 MCP Server。除了 Tool，官方还额外定义了 Resources 和 Prompts 两类 MCP Server 侧接口，但由于用的不多，本文就不再展开，感兴趣的读者可以自行查阅文档。

MCP 在协议层面分为两层：

- **数据层**：基于 JSON-RPC 2.0，定义了客户端与服务端之间的消息格式和语义，包括生命周期管理、能力协商、工具发现与调用、资源读取和提示词获取。
- **传输层**：负责实际的通信通道和认证，将数据层的 JSON-RPC 消息从一端传递到另一端。

MCP 支持两种传输方式：

- **stdio**：通过标准输入输出通信。AI 应用以子进程的方式启动 Server，通过 stdin/stdout 传递 JSON-RPC 消息。适合本地工具，延迟极低，无需网络配置和认证，但每个 Server 只能服务一个 Client。
- **Streamable HTTP**：通过 HTTP 进行远程通信。Client 通过 HTTP POST 发送请求，Server 可选地通过 SSE (Server-Sent Events) 推送流式响应和通知。适合云端服务，支持 OAuth、API Key 等标准认证方式，一个 Server 可以同时服务多个 Client。

MCP 是有状态协议，连接的建立需要经过一个规范的生命周期：

1. **初始化握手**：Client 发送 `initialize` 请求，声明自身支持的协议版本和能力。Server 返回自身的协议版本和能力。双方通过此步骤协商出一个共同支持的协议版本和功能集。
2. **就绪确认**：Client 收到初始化响应后，发送 `notifications/initialized` 通知，表示连接已就绪，可以开始正常通信。
3. **能力发现**：Client 根据 Server 在初始化时声明的能力，选择性调用 `tools/list`、`resources/list`、`prompts/list` 等方法获取可用资源。
4. **交互循环**：在正常通信阶段，Client 可以调用 `tools/call` 执行工具、`resources/read` 读取资源、`prompts/get` 获取提示词模板。Server 可以通过通知（如 `notifications/tools/list_changed`）主动告知 Client 能力变更。
5. **连接关闭**：通信结束后，双方可以发起关闭流程。

```mermaid
sequenceDiagram
    participant C as Client
    participant S as Server

    C->>S: initialize
    S->>C: initialize response
    C->>S: notifications/initialized
    C->>S: tools/list
    S->>C: tool_list
    loop
        C->>S: tools/call
        S->>C: observation
    end
    C->>S: shutdown
```
