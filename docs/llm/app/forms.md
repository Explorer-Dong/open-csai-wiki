---
title: 应用形态
---

大模型应用的产品差异主要取决于四个维度：交互方式、知识来源、可执行动作范围以及自主决策程度。以企业知识助手为例，它往往同时融合了 AI Search（检索内部制度并附带引用）与 Copilot（草拟工单供员工确认提交）；唯有进一步放开自主查询业务系统并处理异常的权限，系统才逐步演进为 Agent。选型时应先界定数据可见范围与副作用责任边界。

| 形态 | 核心能力 | 自主程度与典型边界 |
| :-- | :-- | :-- |
| Chatbot | 有状态的多轮对话与问答 | 仅生成回复与受控查询，需维护记忆与转人工机制 |
| AI Search | 检索、重排、综合并附带可核验引用 | 强调证据可追溯性与时效性，无依据时应明确拒答 |
| Copilot | 嵌入业务流提供补全、草稿与建议 | 人在环中主导决策，高影响动作须由用户确认后执行 |
| Coding Agent | 读仓库、编辑文件、跑命令与验证测试 | 必须运行在隔离沙箱与受限命令环境中，由测试与 Diff 把关 |
| General Agent | 跨浏览器、文件、终端与外部 API 的开放任务 | 权限与终止条件最复杂，需逐级授权、预算上限与审计轨迹 |

## 问答、搜索与辅助形态

### Chatbot

Chatbot 从早期规则匹配演进至有状态的多轮生成式对话。工程设计重点在于：

- **会话边界与记忆策略**：依据上下文预算保留最近 $N$ 轮原文并对早期历史做摘要，长期记忆写入外部存储并支持过期删除与权限隔离。
- **转人工与安全拒答**：针对低置信度问题、退款争议或高风险投诉预设触发条件，及时保留上下文交接人工坐席。

### AI Search

AI Search 是面向「答案可追溯」的 [RAG](./rag.md) 产品化形态。查询经过权限过滤后召回候选片段并由交叉编码器重排，模型在生成结论时必须为关键论断附上文档版本与段落链接；若检索结果彼此矛盾或证据不足，应直接说明无法确认而避免编造。评测时需分开度量检索指标 (`Recall@k`、`Precision@k`)、引用忠实度与任务帮助度。

### Copilot

Copilot 强调「人在环中、模型辅助提速」。系统将操作划分为建议、草稿、可逆动作与不可逆动作四档，所有外发消息、付款或删改类高影响操作均停留在草稿状态，展示所引用的数据依据并等待用户编辑或确认后才执行：

```mermaid
flowchart LR
    A[模型生成草稿与依据] --> B{用户审阅决策}
    B -->|确认执行| C[校验权限并执行动作]
    B -->|编辑或拒绝| D[修正草稿或丢弃]
```

## 自主智能体形态

### Coding Agent

Coding Agent 围绕「读代码 -> 改代码 -> 跑验证 -> 依据报错继续修改」迭代工作（代表基准与方法见 [SWE-bench](https://www.swebench.com/) 与 [SWE-agent](https://arxiv.org/abs/2405.15793) ）。其核心工程防线包括：在可丢弃容器或隔离工作区中运行并配置命令白名单；强制修改前后运行单元测试并输出完整 Diff，不采信模型口头声称的修复；对推送代码、删库或安装外部依赖等高风险操作保留人工确认。

主流 Coding Agent 工具配置与使用指南见：

- [Codex](./coding-agent/codex.md)
- [Claude Code](./coding-agent/claude-code.md)
- [OpenCode](./coding-agent/opencode.md)

### General Agent

通用 Agent 面向开放式多工具任务，基于 ReAct 等「思考 -> 行动 -> 观察」循环推进。实践时应尽量缩小初始任务边界、为每个工具声明清晰权限与超时预算、设定最大步数与成本熔断上限，并在每次外部写入与消费动作前保存可回放审计轨迹或请求人工审批。详细构建模块见 [Agent 专题](./agent/index.md) 。

## 主流厂商与新兴产品生态

### 主线厂商产品矩阵

- **Anthropic ([Claude](https://claude.com/product/overview))**：网页端 Claude (Web) 提供对话与文件处理；[Claude Code](./coding-agent/claude-code.md) (CLI) 处于 Code Agent 第一梯队；Claude (App) 提供桌面通用 Agent 能力。

![Claude 产品矩阵](https://cdn.dwj601.cn/images/20260520212419808.png)

- **OpenAI**：网页端 ChatGPT (Web)；[Codex](./coding-agent/codex.md) (CLI) 主打终端编程智能体；Codex (App) 面向通用任务执行，并辅以科研写作、浏览器等垂直产品。
- **Google (Antigravity)**：整合为 Antigravity Web (Gemini / Google AI Studio)、Antigravity CLI、Antigravity App 以及基于 VS Code 的集成开发环境 Antigravity IDE。

### Google 账号 FAQ：登录 Antigravity 显示地区被禁用

若登录时遇到以下禁用提示：

> Your current account is not eligible for Antigravity, because it is not currently available in your location.

确认代理网络正常后，可按如下步骤修改 Google 账号归属地区：

1. 前往 [Google 服务条款](https://policies.google.com/terms) 查看当前账号所在地区；若不在支持范围内，继续下一步。
2. 前往 [账号关联地区更改请求](https://policies.google.com/country-association-form) 提交表单；地区填写当前代理节点位置（可用 [ping0.cc](https://ping0.cc) 查询），原因选择「其他原因」：

![地区选择](https://cdn.dwj601.cn/images/20260520193829589.png)

![选择其他原因](https://cdn.dwj601.cn/images/20260520193858853.png)

3. 申请说明可参考如下模板（例如节点在美国华盛顿，则填写 `Washington, USA`）：

> To access US-only developer tools and early access programs required for my current project, I need to update my account region. Please assist me in changing my location to <你的节点地址>.

### 其他新兴 Code Agent 与通用 Agent

| 产品 | 形态定位 | 核心优势与适用场景 | 主要局限 |
| :-- | :-- | :-- | :-- |
| [OpenCode](./coding-agent/opencode.md) | 开源 CLI Code Agent | 高度可定制，便于自控模型、MCP 与权限边界 | 工程配置门槛高于商业闭源产品 |
| Cursor | AI IDE | 深度整合代码编辑、项目上下文与行内重构，交互极短 | 重度绑定编辑器内工作流 |
| GitHub Copilot | 生态集成 Coding Agent | 紧密联动 GitHub PR、Code Review 与 Actions | 主要服务 GitHub 托管工作流 |
| Devin | 云端异步软件工程师 | 支持远程独立读文档、改代码、跑测与提 PR | 任务重、成本与过程可控性需严格评估 |
| Kiro | Spec-driven Agentic IDE | 先规范需求与设计再拆解任务编码，适合中大型功能 | 流程偏重，不适合快速零散修改 |
| Manus | 云端通用 Agent | 覆盖调研、网页浏览、写作、PPT 与表格交付 | 开放任务高度依赖规划与工具稳定性 |
| Genspark | All-in-One AI 工作台 | 聚合聊天、搜索、文档、幻灯片与多媒体生成 | 深度复杂工程任务能力弱于专业垂直 Agent |
