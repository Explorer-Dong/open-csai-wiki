---
title: 推理与测试时扩展
---

大模型在复杂数学、代码调试与多步逻辑规划中的表现，不仅取决于参数规模，还取决于解题过程的组织方式以及在回答阶段投入的计算预算。围绕推理能力的增强逐步形成了两条路径：一是在推理期通过思维链、多路径采样、树搜索与验证器组织求解过程；二是在训练期结合过程监督与可验证奖励强化，形成长思考模型。

## 推理能力的来源

| 来源 | 作用 | 典型方式 |
| :-- | :-- | :-- |
| 预训练 | 积累题型结构、代码逻辑与符号模式 | 数学语料、代码仓库、技术讨论 |
| SFT | 掌握步骤化解题格式与推导模板 | CoT 轨迹数据、分步证明与解释 |
| 可验证强化学习 | 用客观结果奖励筛选可靠推理轨迹 | RLVR、GRPO 与答案/单测校验 |
| 测试时计算 | 在回答阶段投入更多采样、搜索与验证 | Self-Consistency、Best-of-N、Tree-of-Thought |

推理模型能力来自训练期分布塑造与推理期计算分配的协同作用，而非单纯拉长输出提示。

## 链式推理与多路径采样

### Chain-of-Thought 与 Zero-shot CoT

思维链 (Chain-of-Thought, CoT) 引导模型在给出最终结论前显式输出中间推导步骤，将单步跨度过大的推理拆解为多个局部子步，从而降低单次预测压力并方便结果校验。Zero-shot CoT 则通过简单的触发提示（如分步分析指令）激活预训练阶段学到的推理模式；经过现代后训练的助手模型通常已默认具备分步输出习惯。

需要注意的是，CoT 文本是可观察的外显求解轨迹，未必严格对应模型内部的真实计算路径，模型仍可能生成自圆其说但逻辑断裂的「事后合理化」步骤。

### Self-Consistency

单条推理链在某一步出错就会导致最终结论失败。Self-Consistency 对同一问题采样多条独立推理路径，再通过多数投票聚合最终答案：

```mermaid
flowchart LR
    A[输入问题] --> B[采样推理链 1]
    A --> C[采样推理链 2]
    A --> D[采样推理链 N]
    B --> E[提取答案并多数投票]
    C --> E
    D --> E
```

该方法通过线性增加推理采样成本换取更高的答案稳定性，若答案无法直接离散比对，可由验证器或奖励模型替代投票环节。

### Best-of-N 与验证器

Best-of-N 先采样 $N$ 个候选解，再借助外部验证器 $v(x, y)$ 选出最高分结果：

$$
y^* = \arg\max_{y_i}\ v(x, y_i)
$$

```python
def best_of_n(model, verifier, question, n=8):
    candidates = []
    for _ in range(n):
        answer = model.generate(question)
        candidates.append((verifier(question, answer), answer))
    return max(candidates, key=lambda item: item[0])[1]
```

根据判断对象的不同，验证器主要分为四类：

| 类型 | 判断对象 | 适用场景 |
| :-- | :-- | :-- |
| Outcome Verifier | 最终答案是否正确 | 数学数值校验、选择题、代码单元测试 |
| Process Verifier | 中间推导步骤是否合理 | 多步数学证明、复杂逻辑推演 |
| Tool Verifier | 外部工具执行反馈 | 代码编译器、解释器、数据库查询 |
| Human Verifier | 人类偏好与事实可靠性 | 开放式写作、主观质量与安全评估 |

## 搜索式推理与过程监督

### Tree-of-Thought

思维树 (Tree-of-Thought, ToT) 将线性思维链扩展为显式树搜索，使模型在遇到死胡同时能够评估、剪枝并回溯到早期状态：

```mermaid
flowchart TD
    A[当前状态] --> B[生成多个候选思路]
    B --> C[评估各分支得分]
    C --> D[保留 Top-k 分支]
    D --> E[继续向下扩展]
    E --> F{是否已求解?}
    F -->|否| B
    F -->|是| G[输出最终答案]
```

与线性的 CoT 相比，ToT（以及结合蒙特卡洛树搜索的变体）在组合搜索、谜题和复杂修复任务上具备更强的容错与回溯能力，但搜索步数与状态调度成本也大幅升高。

### 过程监督

结果监督仅依据最终答案提供反馈，容易放过「过程错误但碰巧蒙对」的路径；过程监督 (Process Supervision) 直接对每一步中间推导打分，能够准确定位错误起点。过程监督与 [强化学习](../train/rl.md) 结合后，可以引导模型优先学习可靠的中间推理结构，主要代价在于高质量步骤级标注数据的获取成本较高。

## 测试时扩展与长思考模型

测试时扩展 (Test-time Scaling) 指在推理响应阶段追加计算预算（更长的思考轨迹、多次并行采样、树搜索或验证器筛选）以换取更高的解题成功率。其与训练期扩展的差异在于算力发生阶段与适用场景：

| 维度 | Train-time Scaling | Test-time Scaling |
| :-- | :-- | :-- |
| 扩展对象 | 参数量、训练语料、训练 FLOPs | 采样数、推理长度、搜索分支、验证器 |
| 成本发生阶段 | 离线预训练与后训练阶段 | 每次在线请求响应阶段 |
| 适用场景 | 通用知识、语言流畅度与基础能力 | 数学、代码、规划等可验证复杂任务 |

测试时扩展的总推理成本可近似表示为：

$$
\text{Cost} \approx N_\text{samples} \cdot (T_\text{prompt} + T_\text{reasoning} + T_\text{answer}) + \text{Cost}_\text{verifier}
$$

长思考模型通常在后训练阶段（如基于 SFT 轨迹和 GRPO 可验证奖励）强化长推理链与自我反思修正行为。产品实践中应针对低延迟日常问答控制思考预算，避免简单任务产生不必要的冗余延迟；同时在展示推导过程时提供摘要化依据与验证结论，而不将其等同于模型内部机理的完整呈现。

## 常见误区

| 误区 | 更准确的理解 |
| :-- | :-- |
| CoT 就是模型真实内部思考 | CoT 是外显生成序列，可能包含得出答案后的事后解释 |
| 增加采样次数一定提高准确率 | 若模型或验证器存在系统性偏置，多次采样可能放大错误答案 |
| 长思考对所有任务都有收益 | 开放式主观问答或简单检索任务启用长思考反而会拉高延迟与成本 |
| 验证器总是客观可靠 | 验证器本身可能被输出格式漏洞绕过或存在覆盖盲区 |

## 参考资料

- [Chain-of-Thought Prompting Elicits Reasoning in Large Language Models](https://arxiv.org/abs/2201.11903)
- [Self-Consistency Improves Chain of Thought Reasoning in Language Models](https://arxiv.org/abs/2203.11171)
- [Tree of Thoughts: Deliberate Problem Solving with Large Language Models](https://arxiv.org/abs/2305.10601)
- [Let's Verify Step by Step](https://arxiv.org/abs/2305.20050)
- [DeepSeekMath: Pushing the Limits of Mathematical Reasoning in Open Language Models](https://arxiv.org/abs/2402.03300)
