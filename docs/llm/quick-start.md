---
title: 快速开始
icon: lucide/rocket
---

初学大模型，建议自顶向下学习法，遵循「从现象到原理」的学习顺序。

## What LLMs (not) can do?

打开任意主流 AI 产品（例如 WorkBuddy、Codex 等等），其展现出的最直观特征是：随便聊两句，就能帮助我们完成一些任务，包括写代码、收集资料、分析数据等等。

但在高频使用后，也会很快遇到一些问题，包括忘了之前说的、乱说不存在的东西、不按要求乱来等等。

明确了大模型能做什么、不能做什么，后续学习才会明确目标：工程手段用于补足上下文与验证机制，底层训练与架构用于扩展能力上限。

## How to use LLMs?

除了用别人开发好的 AI 产品，还有什么更纯粹的手段吗？有的，我们可以调用模型厂商提供的推理 API，通过标准 [HTTP](../base/cs/computer-network/application-layer.md#http-协议) 接口直接与模型互动。例如：

```python
from openai import OpenAI

client = OpenAI(
    api_key="YOUR_DEEPSEEK_API_KEY",
    base_url="https://api.deepseek.com",
)

resp = client.chat.completions.create(
    model="deepseek-flash",
    messages=[
        {"role": "system", "content": "请用简洁的中文回答问题。"},
        {"role": "user", "content": "给我写一首有关田园牧歌的小诗吧！"},
    ],
)

print(resp.choices[0].message.content)
```

把上述单次请求进一步组合起来，就形成当前常见的 [大模型应用](./app/index.md) 形态：

1. **规范模型交互**：通过主流的模型调用协议，管理模型请求与输出格式。
2. **接入工具与约束**：借助工具的调度与执行，让模型衍生出记忆、数字员工等各种能力。
3. **构建 Agent**：将模型与 Harness 组合为完整的 Agent，在工具调用循环中自主完成多步任务。

## Why LLMs can do?

知道了大模型怎么用的，还想知道大模型为什么能做到这些？可以按一条主线展开大模型的原理：

1. [**数据准备与评测**](./data/index.md)：原始语料经过清洗、去重、筛选、配比与切分等步骤进入训练管线，并通过多维基准验证能力变化。
2. [**模型架构设计**](./arch/index.md)：离散文本通过 Tokenizer 与 Embedding 转化为向量，经由 Transformer 或 MoE 网络完成上下文表征与下一个 token 预测。
3. [**训练与对齐**](./train/index.md)：模型先经过预训练获取通用知识，再经 SFT、强化学习与蒸馏等步骤获得指令遵循和复杂推理能力。
4. [**推理与部署**](./inference/index.md)：在线服务通过自回归解码、KV Cache、PagedAttention、量化与分布式调度等策略降低延迟并控制成本。
