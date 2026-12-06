---
title: Agent
icon: lucide/bot
---

有了前面的铺垫，学习 Agent 就顺理成章了，毕竟 Agent = [Model](./model-api.md) + [Harness](./harness.md)。本文就从零开始构建一个 Web Agent，特点如下：

- 配置简单：只需要配置一个 DeepSeek API。
- 运行简单：实现零依赖，随处都可运行。
- 便于学习：单文件，仅约 200 行 Python 代码。

更多类似的项目参见 [nanocode](https://github.com/1rgs/nanocode)、[ydy_code](https://github.com/SakanaYdy/ydy_code) 等，他们同样遵循最小可用原则实现了 Coding Agent，实现都很出彩，具备教学意义。希望以此启发读者：目前市面上的 Agent 百花齐放，各种垂直领域的、各种酷炫花哨的，但只要知道本质都是 Model + Harness，就不会“乱花渐欲迷人眼”。

<img src="https://cdn.dwj601.cn/images/20261207-031819-bf5229a6.png" alt="最终效果展示" style="zoom:67%;" />

## 环境配置

```bash
git clone https://github.com/Explorer-Dong/open-csai-wiki.git
cd open-csai-wiki/examples/llm/app/agent
```

## 一键运行

```bash
export DS_API_KEY=<YOUR_DEEKSEEP_API_KEY>
python3 web_agent.py
```

## 代码预览

```python
--8<-- "examples/llm/app/agent/web_agent.py"
```

## 更多扩展

感兴趣的读者可以根据前面 Model API 和 Harness 的介绍，进一步扩展。例如：

- 用 Messages 包替换目前的模型调用方式。
- 用 MCP 包替换目前的工具管理方式。
- 引入流式传输。
