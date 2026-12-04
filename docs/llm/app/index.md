---
title: 应用
---

随着大模型能力的演进，单纯的网页端单轮对话已难以释放模型潜力，需要结合系统化的工程架构将语言模型接入外部数据、业务系统与执行环境。应用层的核心演进遵循「应用基础 -> 工程范式 -> 检索与智能体 -> 具体产品形态」的路径。

```mermaid
flowchart LR
    A[模型 API 与供应商] --> B[Messages、Structured Output 与 Function Calling]
    B --> C[提示词、上下文与 Harness 工程]
    C --> D[RAG 知识检索]
    C --> E[Agent 自主循环]
    D --> F[Chatbot / AI Search / Copilot / Coding Agent / General Agent]
    E --> F
```

## 工程方法演进

1. **提示词工程 (Prompt Engineering)**：通过零样本/少样本示例、思维链 (CoT) 与结构化模板提高单次调用稳定性。
2. **上下文工程 (Context Engineering)**：在有限窗口内动态检索、筛选并压缩历史、知识片段与工具结果，把正确的信息送入模型。
3. **约束工程 (Harness Engineering)**：围绕模型构建执行循环、状态持久化、权限边界与校验测试，使系统在长任务中保持可控可靠。

## 内容导航

| 专题 | 主要内容 | 说明 |
| :-- | :-- | :-- |
| [应用基础](./base.md) | 模型 API、Messages 角色协议、Structured Output 与 Function Calling | 应用侧接入与参数校验基础 |
| [API 供应商](./api-provider.md) | 官方平台、聚合中转站、科研与编码选购、API Key 管理 | 渠道选择与多 Key 管理实践 |
| [工程范式](./paradigm.md) | 提示词工程、上下文工程与约束工程 | 组织输入、管理窗口与构建执行边界 |
| [RAG](./rag.md) | Chunking、Embedding、向量与混合检索、Reranker 与 Graph RAG | 连接私有与实时知识的检索增强链路 |
| [Agent](./agent/index.md) | ReAct、工具使用、规划、记忆、MCP、多智能体与实践专题 | 构建多步自主规划与执行的智能体系统 |
| [应用形态](./forms.md) | Chatbot、AI Search、Copilot、Coding Agent 与 General Agent | 各产品形态边界与主流厂商生态 |

上线前应基于端到端任务成功率、延迟与成本进行评估（见 [模型评测](../data/evaluation.md) ），并按 [安全与治理](../others/security.md) 落实提示词注入防护、权限沙箱、数据脱敏与合规审计。
