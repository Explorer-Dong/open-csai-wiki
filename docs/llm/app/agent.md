---
title: Agent
icon: lucide/bot
status: todo
---

有了前面的铺垫，学习 Agent 就顺理成章了，毕竟 Agent = [Model](./model-api.md) + [Harness](./harness.md)。

本文就从零开始构建一个天气查询 Agent，代码仓库：[Zero-H1](https://github.com/Explorer-Dong/zero-h1)。更多类似的项目参见 [nanocode](https://github.com/1rgs/nanocode)、[ydy_code](https://github.com/SakanaYdy/ydy_code) 等，他们的实现都很出彩，都具备教学的意义。

希望以此启发读者：目前市面上的 Agent 百花齐放，各种垂直领域的、各种酷炫花哨的，但只要知道本质都是 Model + Harness，就不会“乱花渐欲迷人眼”。

## v1：只用内置库实现

Waiting

## v2：引入 Messages 协议

现在，我们引入 [Anthropic Messages](./model-api.md#messages) 模型协议管理模型请求，并使用流式响应。

Waiting

## v3：引入 MCP 协议

现在，我们引入 [MCP](./harness.md#tool-的标准化协议) 工具协议管理工具调用。

Waiting
