---
title: Model API
icon: material/api
---

本文介绍模型 API 的基本交互协议。

> [!tip]
> 在开始学习模型交互协议之前，建议优先阅读 [Harness](./harness.md) 一章的内容，先从现象上理解 Agent 的运行机制，那么形式化的协议学习起来，就是顺理成章的事了。

由于早期 OpenAI 占领了绝大多数市场，以及近期 Anthropic 增长势头太盛，目前国内外主流的模型 API 协议基本都遵守这两家的规范。例如：OpenAI 早期推出的 [Chat Completions](https://developers.openai.com/api/reference/chat-completions/overview) 协议，以及后期推出的 [Responses](https://developers.openai.com/api/reference/resources/responses) 协议；Anthropic 推出的 [Messages](https://platform.claude.com/docs/en/api/http/beta/messages) 协议。Google 也有自己的 [Interactions](https://aistudio.google.com/docs/get-started) 协议。

通用流程示例：

```mermaid
sequenceDiagram
    participant U as User
    participant H as Harness
    participant M as Model

    U->>H: 我这天气怎么样？
    H->>M: Q1: System & User Prompt + Tool List
    M->>H: A1: Tool Call (get_location)
    Note over H: exec(get_location)
    H->>M: Q2: History + Observation (location)
    M->>H: A2: Tool Call (get_weather)
    Note over H: exec(get_weather)
    H->>M: Q3: History + Observation (weather)
    M->>H: A3: Final Answer
    H->>U: 今天东京是晴天，体感温度 22 摄氏度。
```

如上图示例所示，模型并不知道用户在哪，所以要先调用 `get_location` 拿到城市，再用这个城市调用 `get_weather`。

实际应用中，调用几轮由模型决定（Harness 通常会设置最大轮数以防死循环）。如果模型一次响应里同时请求了多个工具，则在同一轮里全部执行（一般是串行或者按照某种拓扑顺序）并一次性回传。

接下来要介绍的 4 种协议本质要做的事情是一样的，读者只需要重点关注协议的 **历史消息组织方式** 即可。具体选哪一种以及怎么用，届时直接查阅文档即可。每个协议开头给出了最小的 `curl` 模板，把 Q1 的请求体存为 `request.json` 即可直接发送。

## Chat Completions

Chat Completions 是 OpenAI 早期推出的对话协议，也是目前开源推理引擎与模型聚合网关兼容性最广的标准。无状态，客户端每次请求都需携带完整的对话上下文。

```bash
curl https://api.openai.com/v1/chat/completions \
  -H "Authorization: Bearer $OPENAI_API_KEY" \
  -H "Content-Type: application/json" \
  -d @request.json
```

### 请求与响应示例

**请求**：`messages` 数组承载全部上下文，每条消息通过 `role` 区分来源（`system`、`user`、`assistant`、`tool`）；工具通过 `tools` 声明，其中 `parameters` 是描述入参的 JSON Schema。

**响应**：生成结果封装在 `choices` 数组中，通过 `finish_reason` 标识终止原因（常见值有 `stop`、`tool_calls`、`length`）。

=== "Q1"

    ```json
    {
      "model": "gpt-4o",
      "messages": [
        { "role": "system", "content": "You are a helpful assistant." },
        { "role": "user", "content": "What's the weather like where I am?" }
      ],
      "tools": [
        {
          "type": "function",
          "function": {
            "name": "get_current_location",
            "description": "Get the user's current city",
            "parameters": { "type": "object", "properties": {} }
          }
        },
        {
          "type": "function",
          "function": {
            "name": "get_weather",
            "description": "Get the current weather for a given location",
            "parameters": {
              "type": "object",
              "properties": {
                "location": { "type": "string" }
              },
              "required": ["location"]
            }
          }
        }
      ]
    }
    ```

=== "A1"

    ```json
    {
      "id": "chatcmpl-123",
      "object": "chat.completion",
      "model": "gpt-4o",
      "choices": [
        {
          "index": 0,
          "message": {
            "role": "assistant",
            "content": null,
            "tool_calls": [
              {
                "id": "call_abc123",
                "type": "function",
                "function": {
                  "name": "get_location",
                  "arguments": "{}"
                }
              }
            ]
          },
          "finish_reason": "tool_calls"
        }
      ],
      "usage": {
        "prompt_tokens": 78,
        "completion_tokens": 12,
        "total_tokens": 90
      }
    }
    ```

=== "exec(get_location)"

    Harness 执行 `get_location()` 工具，得到 `{"city": "Tokyo"}`。

=== "Q2"

    ```json
    {
      "model": "gpt-4o",
      "messages": [
        { "role": "system", "content": "You are a helpful assistant." },
        { "role": "user", "content": "What's the weather like where I am?" },
        {
          "role": "assistant",
          "content": null,
          "tool_calls": [
            {
              "id": "call_abc123",
              "type": "function",
              "function": { "name": "get_location", "arguments": "{}" }
            }
          ]
        },
        {
          "role": "tool",
          "tool_call_id": "call_abc123",
          "content": "{\"city\": \"Tokyo\"}"
        }
      ],
      "tools": [...]
    }
    ```

=== "A2"

    ```json
    {
      "id": "chatcmpl-456",
      "object": "chat.completion",
      "model": "gpt-4o",
      "choices": [
        {
          "index": 0,
          "message": {
            "role": "assistant",
            "content": null,
            "tool_calls": [
              {
                "id": "call_def456",
                "type": "function",
                "function": {
                  "name": "get_weather",
                  "arguments": "{\"location\": \"Tokyo\"}"
                }
              }
            ]
          },
          "finish_reason": "tool_calls"
        }
      ],
      "usage": {
        "prompt_tokens": 98,
        "completion_tokens": 18,
        "total_tokens": 116
      }
    }
    ```

=== "exec(get_weather)"

    Harness 在本地执行 `get_weather("Tokyo")`，得到 `{"temperature": 22, "condition": "Sunny"}`。

=== "Q3"

    ```json
    {
      "model": "gpt-4o",
      "messages": [
        { "role": "system", "content": "You are a helpful assistant." },
        { "role": "user", "content": "What's the weather like where I am?" },
        {
          "role": "assistant",
          "content": null,
          "tool_calls": [
            {
              "id": "call_abc123",
              "type": "function",
              "function": { "name": "get_location", "arguments": "{}" }
            }
          ]
        },
        {
          "role": "tool",
          "tool_call_id": "call_abc123",
          "content": "{\"city\": \"Tokyo\"}"
        },
        {
          "role": "assistant",
          "content": null,
          "tool_calls": [
            {
              "id": "call_def456",
              "type": "function",
              "function": { "name": "get_weather", "arguments": "{\"location\": \"Tokyo\"}" }
            }
          ]
        },
        {
          "role": "tool",
          "tool_call_id": "call_def456",
          "content": "{\"temperature\": 22, \"condition\": \"Sunny\"}"
        }
      ],
      "tools": [...]
    }
    ```

=== "A3"

    ```json hl_lines="12"
    {
      "id": "chatcmpl-789",
      "object": "chat.completion",
      "model": "gpt-4o",
      "choices": [
        {
          "index": 0,
          "message": {
            "role": "assistant",
            "content": "It's sunny in Tokyo right now, with a temperature of 22°C."
          },
          "finish_reason": "stop"
        }
      ],
      "usage": {
        "prompt_tokens": 130,
        "completion_tokens": 16,
        "total_tokens": 146
      }
    }
    ```

### 流式传输

流式传输让模型边生成边返回，缩短用户看到第一个字的等待时间，基于 SSE（Server-Sent Events，服务端通过一条 HTTP 连接持续推送文本事件）实现。在多轮工具调用中，每一轮响应各自对应一条独立的流，Harness 需等当前流完全结束后，再执行工具并发起下一轮请求。

**请求**：与非流式请求相同（Q1、Q2、Q3 皆如此），仅新增 `"stream": true`。

```json hl_lines="5"
{
  "model": "gpt-4o",
  "messages": [...],
  "tools": [...],
  "stream": true
}
```

**响应**：服务端逐块推送 `chat.completion.chunk` 对象，每条 chunk 用 `delta` 替代 `message`，以 `data: [DONE]` 标记流结束。SSE 中没有具名事件，客户端需要自行从 `delta` 推断当前载荷的类型。A1 与 A2 同为工具调用流，结构一致不再重复，下面展示 A2 与 A3 对应的流：

=== "A2（工具调用）"

    ```text
    data: {"id":"chatcmpl-456","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"tool_calls":[{"index":0,"id":"call_def456","type":"function","function":{"name":"get_weather","arguments":""}}]},"finish_reason":null}]}

    data: {"id":"chatcmpl-456","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"tool_calls":[{"index":0,"function":{"arguments":"{\"location\":\"Tokyo\"}"}}]},"finish_reason":null}]}

    data: {"id":"chatcmpl-456","object":"chat.completion.chunk","choices":[{"index":0,"delta":{},"finish_reason":"tool_calls"}]}

    data: [DONE]
    ```

=== "A3（最终文本）"

    ```text
    data: {"id":"chatcmpl-789","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"role":"assistant","content":""},"finish_reason":null}]}

    data: {"id":"chatcmpl-789","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"content":"It's sunny in Tokyo right now, "},"finish_reason":null}]}

    data: {"id":"chatcmpl-789","object":"chat.completion.chunk","choices":[{"index":0,"delta":{"content":"with a temperature of 22°C."},"finish_reason":null}]}

    data: {"id":"chatcmpl-789","object":"chat.completion.chunk","choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}

    data: [DONE]
    ```

**流式内容的聚合**：工具调用按 `tool_calls[].index` 拼接 `arguments` 字符串碎片，收到 `finish_reason` 后再解析；文本响应直接拼接 `delta.content`。

## Responses

Responses 是 OpenAI 面向 Agent 场景推出的新一代交互协议，用于统一早期的 Chat Completions 与 Assistants 接口。核心变化有三点：用类型化的 Item 取代扁平的消息数组；支持服务端状态链；原生集成内置工具（如 `web_search`、`file_search`、`code_interpreter`）与推理过程 (`reasoning`) 输出。默认有状态，也支持通过 `"store": false` 切换为无状态。

```bash
curl https://api.openai.com/v1/responses \
  -H "Authorization: Bearer $OPENAI_API_KEY" \
  -H "Content-Type: application/json" \
  -d @request.json
```

### 请求与响应示例

**请求**：系统指令抽离为顶层 `instructions`，用户输入通过 `input` 传递（字符串或 Item 数组）；工具通过 `tools` 声明，`name`、`description`、`parameters` 直接位于工具对象顶层，比 Chat Completions 更扁平。有状态模式下，服务端持久化每次响应，客户端后续只需传入 `previous_response_id` 指向 **上一轮** 响应的 `id` 与新增的 `input`（`instructions`、`tools` 等请求参数仍需每轮传入，历史上下文依然计入输入 token 消耗）。

**响应**：不再包裹 `choices`，直接返回 `id`、`status` 以及类型化的 `output` 数组，每个 Item 通过 `type` 区分是消息 (`message`)、工具调用 (`function_call`) 还是推理过程 (`reasoning`)。注意 `function_call` 中的 `arguments` 同样是 **JSON 字符串**，通过 `call_id` 在回传 `function_call_output` 时对应原始调用。

以有状态模式为例：

=== "Q1"

    ```json
    {
      "model": "gpt-5.6",
      "instructions": "You are a helpful assistant.",
      "input": "What's the weather like where I am?",
      "tools": [
        {
          "type": "function",
          "name": "get_location",
          "description": "Get the user's current city",
          "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
            "additionalProperties": false
          },
          "strict": true
        },
        {
          "type": "function",
          "name": "get_weather",
          "description": "Get the current weather for a given location",
          "parameters": {
            "type": "object",
            "properties": {
              "location": { "type": "string" }
            },
            "required": ["location"],
            "additionalProperties": false
          },
          "strict": true
        }
      ]
    }
    ```

=== "A1"

    ```json
    {
      "id": "resp_67d5f51fec",
      "status": "completed",
      "output": [
        {
          "type": "function_call",
          "id": "fc_65901234abcd",
          "call_id": "call_xyz98765",
          "name": "get_location",
          "arguments": "{}"
        }
      ]
    }
    ```

=== "exec(get_location)"

    Harness 在本地执行 `get_location()`，得到 `{"city": "Tokyo"}`。

=== "Q2"

    ```json
    {
      "model": "gpt-5.6",
      "previous_response_id": "resp_67d5f51fec",
      "instructions": "You are a helpful assistant.",
      "tools": [...],
      "input": [
        {
          "type": "function_call_output",
          "call_id": "call_xyz98765",
          "output": "{\"city\": \"Tokyo\"}"
        }
      ]
    }
    ```

=== "A2"

    ```json
    {
      "id": "resp_72a8b3c4d5",
      "status": "completed",
      "output": [
        {
          "type": "function_call",
          "id": "fc_7b2c3d4e5f6a",
          "call_id": "call_uvw54321",
          "name": "get_weather",
          "arguments": "{\"location\": \"Tokyo\"}"
        }
      ]
    }
    ```

=== "exec(get_weather)"

    Harness 在本地执行 `get_weather("Tokyo")`，得到 `{"temperature": 22, "condition": "Sunny"}`。

=== "Q3"

    ```json
    {
      "model": "gpt-5.6",
      "previous_response_id": "resp_72a8b3c4d5",
      "instructions": "You are a helpful assistant.",
      "tools": [...],
      "input": [
        {
          "type": "function_call_output",
          "call_id": "call_uvw54321",
          "output": "{\"temperature\": 22, \"condition\": \"Sunny\"}"
        }
      ]
    }
    ```

=== "A3"

    ```json hl_lines="6 10"
    {
      "id": "resp_8a1b2c3d4e",
      "status": "completed",
      "output": [
        {
          "type": "message",
          "id": "msg_5d6e7f",
          "role": "assistant",
          "content": [
            { "type": "output_text", "text": "It's sunny in Tokyo right now, with a temperature of 22°C." }
          ]
        }
      ]
    }
    ```

> [!note] 无状态模式
> 设置 `"store": false` 时，每一轮的 `input` 都需要包含完整历史：原始用户输入、此前每一轮返回的 `output`（原样），以及本轮的 `function_call_output`。

### 流式传输

与 Chat Completions 相同，每一轮响应各自对应一条独立的流，流结束后才执行工具并发起下一轮请求。

**请求**：与非流式请求相同，仅新增 `"stream": true`。

```json hl_lines="7"
{
  "model": "gpt-5.6",
  "previous_response_id": "resp_67d5f51fec",
  "instructions": "You are a helpful assistant.",
  "tools": [...],
  "input": [...],
  "stream": true
}
```

**响应**：Responses 使用 **语义化的具名 SSE 事件** 推送完整的生命周期，事件名直接表达当前的状态转换与增量载体，客户端无需再自行推断。典型事件流为：

1. `response.created`
2. `response.output_item.added`
3. `response.output_text.delta` / `response.function_call_arguments.delta`
4. `response.output_item.done`
5. `response.completed`

A1 与 A2 同为工具调用流，结构一致不再重复，下面展示 A2 与 A3 对应的流：

=== "A2（工具调用）"

    ```text
    event: response.created
    data: {"type":"response.created","response":{"id":"resp_72a8b3c4d5","status":"in_progress"}}

    event: response.output_item.added
    data: {"type":"response.output_item.added","output_index":0,"item":{"type":"function_call","id":"fc_7b2c3d4e5f6a","call_id":"call_uvw54321","name":"get_weather","arguments":""}}

    event: response.function_call_arguments.delta
    data: {"type":"response.function_call_arguments.delta","item_id":"fc_7b2c3d4e5f6a","output_index":0,"delta":"{\"location\":\"Tokyo\"}"}

    event: response.output_item.done
    data: {"type":"response.output_item.done","output_index":0,"item":{"type":"function_call","id":"fc_7b2c3d4e5f6a","call_id":"call_uvw54321","name":"get_weather","arguments":"{\"location\":\"Tokyo\"}"}}

    event: response.completed
    data: {"type":"response.completed","response":{"id":"resp_72a8b3c4d5","status":"completed","output":[...]}}
    ```

=== "A3（最终文本）"

    ```text
    event: response.created
    data: {"type":"response.created","response":{"id":"resp_8a1b2c3d4e","status":"in_progress"}}

    event: response.output_item.added
    data: {"type":"response.output_item.added","output_index":0,"item":{"type":"message","id":"msg_5d6e7f","status":"in_progress","role":"assistant","content":[]}}

    event: response.output_text.delta
    data: {"type":"response.output_text.delta","item_id":"msg_5d6e7f","output_index":0,"content_index":0,"delta":"It's sunny in Tokyo right now, "}

    event: response.output_text.delta
    data: {"type":"response.output_text.delta","item_id":"msg_5d6e7f","output_index":0,"content_index":0,"delta":"with a temperature of 22°C."}

    event: response.output_item.done
    data: {"type":"response.output_item.done","output_index":0,"item":{"type":"message","id":"msg_5d6e7f","status":"completed","role":"assistant","content":[{"type":"output_text","text":"It's sunny in Tokyo right now, with a temperature of 22°C."}]}}

    event: response.completed
    data: {"type":"response.completed","response":{"id":"resp_8a1b2c3d4e","status":"completed","output":[...]}}
    ```

**流式内容的聚合**：工具调用按 `output_index` 拼接 `response.function_call_arguments.delta` 的碎片，收到 `response.output_item.done` 后再解析（该事件同时携带了完整的 Item）；文本响应直接拼接 `response.output_text.delta` 中的 `delta`。

## Messages

Messages 是 Claude 系列模型的核心交互协议，以统一的 Content Block 抽象所有输入与输出内容：文本、图像、思考过程、工具调用与工具结果均作为块对象存放在 `content` 数组中。无状态，客户端每次请求都需携带完整的对话上下文，且必须携带 `anthropic-version` 请求头标识 API 版本。

```bash
curl https://api.anthropic.com/v1/messages \
  -H "x-api-key: $ANTHROPIC_API_KEY" \
  -H "anthropic-version: 2023-06-01" \
  -H "Content-Type: application/json" \
  -d @request.json
```

### 请求与响应示例

**请求**：`max_tokens` 为必填参数；系统提示词通过顶层 `system` 传递，`messages` 数组中仅包含交替出现的 `user` 与 `assistant` 角色；工具通过 `tools` 声明，参数表使用 `input_schema`。回传工具结果时，需将上一轮 `assistant` 消息原样追加进历史，再新增一条 `role` 为 `user` 的消息放入 `tool_result` 块，通过 `tool_use_id` 对应 `tool_use.id`。

**响应**：`content` 数组存放输出的各个 Block，通过 `stop_reason` 标识终止原因（常见值有 `end_turn`、`tool_use`、`max_tokens`）。与 OpenAI 协议不同，`tool_use` 块中的 `input` 已经是解析好的 **JSON 对象**，无需反序列化。

=== "Q1"

    ```json
    {
      "model": "claude-sonnet-4-5",
      "max_tokens": 1024,
      "system": "You are a helpful assistant.",
      "messages": [
        { "role": "user", "content": "What's the weather like where I am?" }
      ],
      "tools": [
        {
          "name": "get_location",
          "description": "Get the user's current city",
          "input_schema": { "type": "object", "properties": {} }
        },
        {
          "name": "get_weather",
          "description": "Get the current weather for a given location",
          "input_schema": {
            "type": "object",
            "properties": {
              "location": { "type": "string" }
            },
            "required": ["location"]
          }
        }
      ]
    }
    ```

=== "A1"

    ```json
    {
      "id": "msg_01Xxx",
      "type": "message",
      "role": "assistant",
      "content": [
        {
          "type": "tool_use",
          "id": "toolu_01Abc",
          "name": "get_location",
          "input": {}
        }
      ],
      "stop_reason": "tool_use",
      "usage": {
        "input_tokens": 350,
        "output_tokens": 40
      }
    }
    ```

=== "exec(get_location)"

    Harness 在本地执行 `get_location()`，得到 `{"city": "Tokyo"}`。

=== "Q2"

    ```json
    {
      "model": "claude-sonnet-4-5",
      "max_tokens": 1024,
      "system": "You are a helpful assistant.",
      "messages": [
        { "role": "user", "content": "What's the weather like where I am?" },
        {
          "role": "assistant",
          "content": [
            {
              "type": "tool_use",
              "id": "toolu_01Abc",
              "name": "get_location",
              "input": {}
            }
          ]
        },
        {
          "role": "user",
          "content": [
            {
              "type": "tool_result",
              "tool_use_id": "toolu_01Abc",
              "content": "{\"city\": \"Tokyo\"}"
            }
          ]
        }
      ],
      "tools": [...]
    }
    ```

=== "A2"

    ```json
    {
      "id": "msg_01Yyy",
      "type": "message",
      "role": "assistant",
      "content": [
        {
          "type": "tool_use",
          "id": "toolu_02Def",
          "name": "get_weather",
          "input": { "location": "Tokyo" }
        }
      ],
      "stop_reason": "tool_use",
      "usage": {
        "input_tokens": 420,
        "output_tokens": 60
      }
    }
    ```

=== "exec(get_weather)"

    Harness 在本地执行 `get_weather("Tokyo")`，得到 `{"temperature": 22, "condition": "Sunny"}`。

=== "Q3"

    ```json
    {
      "model": "claude-sonnet-4-5",
      "max_tokens": 1024,
      "system": "You are a helpful assistant.",
      "messages": [
        { "role": "user", "content": "What's the weather like where I am?" },
        {
          "role": "assistant",
          "content": [
            {
              "type": "tool_use",
              "id": "toolu_01Abc",
              "name": "get_location",
              "input": {}
            }
          ]
        },
        {
          "role": "user",
          "content": [
            {
              "type": "tool_result",
              "tool_use_id": "toolu_01Abc",
              "content": "{\"city\": \"Tokyo\"}"
            }
          ]
        },
        {
          "role": "assistant",
          "content": [
            {
              "type": "tool_use",
              "id": "toolu_02Def",
              "name": "get_weather",
              "input": { "location": "Tokyo" }
            }
          ]
        },
        {
          "role": "user",
          "content": [
            {
              "type": "tool_result",
              "tool_use_id": "toolu_02Def",
              "content": "{\"temperature\": 22, \"condition\": \"Sunny\"}"
            }
          ]
        }
      ],
      "tools": [...]
    }
    ```

=== "A3"

    ```json hl_lines="8"
    {
      "id": "msg_01Zzz",
      "type": "message",
      "role": "assistant",
      "content": [
        { "type": "text", "text": "It's sunny in Tokyo right now, with a temperature of 22°C." }
      ],
      "stop_reason": "end_turn",
      "usage": {
        "input_tokens": 520,
        "output_tokens": 20
      }
    }
    ```

> [!important] 思考块的原样回传约束
> 开启 Extended Thinking 后，模型会在 `content` 中输出 `thinking` 或 `redacted_thinking` 块。在多轮工具调用回传历史时，客户端必须将上一轮 `assistant` 消息中的思考块原样保留并位于 `tool_use` 块之前，截断或篡改会直接触发 400 校验错误。

### 流式传输

每一轮响应各自对应一条独立的流，流结束后才执行工具并发起下一轮请求。

**请求**：与非流式请求相同，仅新增 `"stream": true`。

```json hl_lines="7"
{
  "model": "claude-sonnet-4-5",
  "max_tokens": 1024,
  "system": "You are a helpful assistant.",
  "messages": [...],
  "tools": [...],
  "stream": true
}
```

**响应**：Messages 通过具名 SSE 事件描述严格嵌套的 Block 生命周期，其中 `content_block_delta` 依据块类型承载 `text_delta`、`thinking_delta` 或 `input_json_delta`：

1. `message_start`
2. `content_block_start` -> 若干 `content_block_delta` -> `content_block_stop`
2. `message_delta`
2. `message_stop`

A1 与 A2 同为工具调用流，结构一致不再重复，下面展示 A2 与 A3 对应的流：

=== "A2（工具调用）"

    ```text
    event: message_start
    data: {"type":"message_start","message":{"id":"msg_01Yyy","role":"assistant","content":[],"stop_reason":null,"usage":{"input_tokens":420}}}

    event: content_block_start
    data: {"type":"content_block_start","index":0,"content_block":{"type":"tool_use","id":"toolu_02Def","name":"get_weather","input":{}}}

    event: content_block_delta
    data: {"type":"content_block_delta","index":0,"delta":{"type":"input_json_delta","partial_json":"{\"location\": \"Tokyo\"}"}}

    event: content_block_stop
    data: {"type":"content_block_stop","index":0}

    event: message_delta
    data: {"type":"message_delta","delta":{"stop_reason":"tool_use"},"usage":{"output_tokens":60}}

    event: message_stop
    data: {"type":"message_stop"}
    ```

=== "A3（最终文本）"

    ```text
    event: message_start
    data: {"type":"message_start","message":{"id":"msg_01Zzz","role":"assistant","content":[],"stop_reason":null,"usage":{"input_tokens":520}}}

    event: content_block_start
    data: {"type":"content_block_start","index":0,"content_block":{"type":"text","text":""}}

    event: content_block_delta
    data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"It's sunny in Tokyo right now, "}}

    event: content_block_delta
    data: {"type":"content_block_delta","index":0,"delta":{"type":"text_delta","text":"with a temperature of 22°C."}}

    event: content_block_stop
    data: {"type":"content_block_stop","index":0}

    event: message_delta
    data: {"type":"message_delta","delta":{"stop_reason":"end_turn"},"usage":{"output_tokens":20}}

    event: message_stop
    data: {"type":"message_stop"}
    ```

**流式内容的聚合**：工具调用按 `index` 拼接 `partial_json` 碎片，收到 `content_block_stop` 后再解析；文本响应直接拼接 `text_delta` 中的 `text`。

## Interactions

Interactions 是 Google Gemini API 自 2026 年 6 月起推行的默认统一协议，用于取代早期的 `generateContent` 接口。该协议同时面向基础模型推理与服务端托管 Agent（如 Deep Research、Antigravity Agent），用对称的 Step 建模一切：用户输入、思考、工具调用、工具结果和模型输出，均是 `steps` 数组中的一个步骤。默认有状态，支持无状态与异步后台执行，必要时可通过 `api-revision` 请求头指定协议修订版本。

```bash
curl https://generativelanguage.googleapis.com/v1beta/interactions \
  -H "x-goog-api-key: $GEMINI_API_KEY" \
  -H "Content-Type: application/json" \
  -d @request.json
```

### 请求与响应示例

**请求**：`model` 指定基础模型（或通过 `agent` 指定托管 Agent），`system_instruction` 设置系统指令，`input` 传递文本或 Step 数组；工具通过 `tools` 声明，统一支持客户端自定义函数 (`type: "function"`) 与服务端内置工具（如 `google_search`、`code_execution`）。有状态模式下，后续请求只需携带 `previous_interaction_id` 指向 **上一轮** 交互的 `id`，并传入 `type` 为 `function_result` 的步骤，通过 `call_id` 对应原始调用（`tools`、`system_instruction` 等参数仅对当前轮次生效，需每轮重新传入）。

**响应**：返回 `id`、`status`（常见值有 `completed`、`in_progress`、`requires_action`）以及 `steps` 数组。需要客户端执行自定义函数时，`status` 变为 `requires_action`（服务端内置工具由 API 自动执行，不会中断返回）；`function_call` 中的 `arguments` 已经是解析好的 **JSON 对象**，无需反序列化。

以有状态模式为例：

=== "Q1"

    ```json
    {
      "model": "gemini-4-hydrogen",
      "system_instruction": "You are a helpful assistant.",
      "input": "What's the weather like where I am?",
      "tools": [
        {
          "type": "function",
          "name": "get_location",
          "description": "Get the user's current city",
          "parameters": { "type": "object", "properties": {} }
        },
        {
          "type": "function",
          "name": "get_weather",
          "description": "Get the current weather for a given location",
          "parameters": {
            "type": "object",
            "properties": {
              "location": { "type": "string" }
            },
            "required": ["location"]
          }
        }
      ]
    }
    ```

=== "A1"

    ```json
    {
      "id": "v1_abc123",
      "object": "interaction",
      "model": "gemini-4-hydrogen",
      "status": "requires_action",
      "steps": [
        {
          "type": "function_call",
          "id": "un6k8t18",
          "name": "get_location",
          "arguments": {}
        }
      ]
    }
    ```

=== "exec(get_location)"

    Harness 在本地执行 `get_location()`，得到 `{"city": "Tokyo"}`。

=== "Q2"

    ```json
    {
      "model": "gemini-4-hydrogen",
      "previous_interaction_id": "v1_abc123",
      "system_instruction": "You are a helpful assistant.",
      "tools": [...],
      "input": [
        {
          "type": "function_result",
          "name": "get_location",
          "call_id": "un6k8t18",
          "result": [{ "type": "text", "text": "{\"city\": \"Tokyo\"}" }]
        }
      ]
    }
    ```

=== "A2"

    ```json
    {
      "id": "v1_def456",
      "object": "interaction",
      "model": "gemini-4-hydrogen",
      "status": "requires_action",
      "steps": [
        {
          "type": "function_call",
          "id": "k3m9p2x7",
          "name": "get_weather",
          "arguments": { "location": "Tokyo" }
        }
      ]
    }
    ```

=== "exec(get_weather)"

    Harness 在本地执行 `get_weather("Tokyo")`，得到 `{"temperature": 22, "condition": "Sunny"}`。

=== "Q3"

    ```json
    {
      "model": "gemini-4-hydrogen",
      "previous_interaction_id": "v1_def456",
      "system_instruction": "You are a helpful assistant.",
      "tools": [...],
      "input": [
        {
          "type": "function_result",
          "name": "get_weather",
          "call_id": "k3m9p2x7",
          "result": [{ "type": "text", "text": "{\"temperature\": 22, \"condition\": \"Sunny\"}" }]
        }
      ]
    }
    ```

=== "A3"

    ```json hl_lines="5"
    {
      "id": "v1_ghi789",
      "object": "interaction",
      "model": "gemini-4-hydrogen",
      "status": "completed",
      "steps": [
        {
          "type": "model_output",
          "content": [
            { "type": "text", "text": "It's sunny in Tokyo right now, with a temperature of 22°C." }
          ]
        }
      ]
    }
    ```

> [!note] 无状态模式与异步后台执行
> 设置 `"store": false` 时，每一轮的 `input` 都需要按顺序拼入：初始的 `user_input` 步骤、此前每一轮返回的全部 `steps`（包括 `thought` 与 `function_call`），以及本轮的 `function_result` 步骤。对于耗时的 Agent 任务，还可以设置 `"background": true`，提交后立即返回交互 ID，供客户端轮询或断线续传。

### 流式传输

每一轮响应各自对应一条独立的流，流结束后才执行工具并发起下一轮请求。

**请求**：与非流式请求相同，仅新增 `"stream": true`，并在接口地址后附加 `?alt=sse`。

```json hl_lines="7"
{
  "model": "gemini-4-hydrogen",
  "previous_interaction_id": "v1_abc123",
  "system_instruction": "You are a helpful assistant.",
  "tools": [...],
  "input": [...],
  "stream": true
}
```

**响应**：Interactions 采用与非流式响应严格对称的 Step 级 SSE 事件流。无论是文本输出 (`model_output`)、思考摘要 (`thought`) 还是函数调用 (`function_call`)，都复用同一套生命周期；在非流式模式下，每个周期正好折叠为 `steps` 数组中的对应元素：

1. `interaction.created`
2. `step.start` -> 若干 `step.delta` -> `step.stop`
3. `interaction.completed`

A1 与 A2 同为工具调用流，结构一致不再重复，下面展示 A2 与 A3 对应的流：

=== "A2（工具调用）"

    ```text
    event: interaction.created
    data: {"event_type":"interaction.created","interaction":{"id":"v1_def456","model":"gemini-4-hydrogen","status":"in_progress","object":"interaction"}}

    event: step.start
    data: {"event_type":"step.start","index":0,"step":{"type":"function_call","id":"k3m9p2x7","name":"get_weather","arguments":{}}}

    event: step.delta
    data: {"event_type":"step.delta","index":0,"delta":{"type":"arguments_delta","arguments":"{\"location\":\"Tokyo\"}"}}

    event: step.stop
    data: {"event_type":"step.stop","index":0}

    event: interaction.completed
    data: {"event_type":"interaction.completed","interaction":{"id":"v1_def456","status":"requires_action","usage":{"total_input_tokens":18,"total_output_tokens":12,"total_tokens":30}}}
    ```

=== "A3（最终文本）"

    ```text
    event: interaction.created
    data: {"event_type":"interaction.created","interaction":{"id":"v1_ghi789","model":"gemini-4-hydrogen","status":"in_progress","object":"interaction"}}

    event: step.start
    data: {"event_type":"step.start","index":0,"step":{"type":"model_output"}}

    event: step.delta
    data: {"event_type":"step.delta","index":0,"delta":{"type":"text","text":"It's sunny in Tokyo right now, "}}

    event: step.delta
    data: {"event_type":"step.delta","index":0,"delta":{"type":"text","text":"with a temperature of 22°C."}}

    event: step.stop
    data: {"event_type":"step.stop","index":0}

    event: interaction.completed
    data: {"event_type":"interaction.completed","interaction":{"id":"v1_ghi789","status":"completed","usage":{"total_input_tokens":36,"total_output_tokens":16,"total_tokens":52}}}
    ```

**流式内容的聚合**：工具调用按 `index` 拼接 `arguments_delta` 碎片，收到 `step.stop` 后再解析（整次交互以 `requires_action` 状态结束）；文本响应直接拼接 `delta.text`。

## 协议对比

四种协议的 Agent 循环完全一致，差异集中在工具参数的数据类型与上下文管理方式：

| 维度 | Chat Completions | Responses | Messages | Interactions |
| --- | --- | --- | --- | --- |
| 厂商 | OpenAI | OpenAI | Anthropic | Google |
| 端点 | `/v1/chat/completions` | `/v1/responses` | `/v1/messages` | `/v1beta/interactions` |
| 认证请求头 | `Authorization: Bearer` | `Authorization: Bearer` | `x-api-key` + `anthropic-version` | `x-goog-api-key` |
| 状态管理 | 无状态 | 有状态 / 无状态 | 无状态 | 有状态 / 无状态 |
| 工具调用信号 | `finish_reason: "tool_calls"` | `output` 中出现 `function_call` Item | `stop_reason: "tool_use"` | `status: "requires_action"` |
| 调用参数类型 | JSON 字符串（需反序列化） | JSON 字符串（需反序列化） | JSON 对象 | JSON 对象 |
| 结果回传 | `role: "tool"` 消息，`tool_call_id` 关联 | `function_call_output` Item，`call_id` 关联 | `tool_result` 块（放入 `user` 消息），`tool_use_id` 关联 | `function_result` 步骤，`call_id` 关联 |
| 流式 SSE 模型 | 单一 `delta` chunk + `[DONE]` | 语义化具名事件 (`response.*`) | 块生命周期事件 (`message_*` / `content_block_*`) | 对称步骤事件 (`interaction.*` / `step.*`) |
