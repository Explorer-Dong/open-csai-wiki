---
title: 强化学习
---

大语言模型强化学习 (Reinforcement Learning, RL) 让当前策略主动生成回答或与外部环境交互，并依据奖励信号更新参数，突破 [SFT](./sft.md) 仅能模仿静态示范的局限。当优化目标涉及「答案客观正确」「回答 A 优于回答 B」或「多步工具任务最终成功」时，RL 通过奖励评分与信用分配直接塑造产生结果的 token 概率分布。

本文统一梳理偏好优化与在线策略梯度算法（RLHF、DPO、PPO、GRPO、DAPO、GSPO）及 Agentic RL。需要注意区分概念边界：RLHF 描述人类反馈来源，RLVR 描述可验证奖励性质，PPO/GRPO/DAPO/GSPO 描述策略更新算法，而标准 DPO 基于静态偏好对直接优化，不依赖在线采样。

## 训练循环与符号约定

```mermaid
flowchart LR
    A[当前策略 Rollout] --> B[奖励模型或规则验证器评分]
    B --> C[优势估计与信用分配]
    C --> D[策略 Loss 与 KL 约束]
    D --> E[参数更新]
    E --> A
```

大规模训练前需先在可自动评分的小任务上核验四项前提：rollout 序列与旧策略 `log-prob` 严格对齐、response mask 精准排除 prompt 与环境 observation、正优势确实提高对应动作概率，以及监控指标（KL、熵、回答长度、裁剪比例与任务成功率）完整记录。

以每个 prompt 采样 $G$ 条回答为例，全文统一张量符号如下（以 $B=2, G=4, L=512, V=151936$ 为参考量级）：

| 张量 | 含义 | 形状 |
| :-- | :-- | :-- |
| $X$ | Prompt token IDs | $[B, S_x]$ |
| $Y$ | Response token IDs | $[B, G, L]$ |
| $M$ | Response 有效 token mask | $[B, G, L]$ |
| $Z$ | 策略输出 logits（通常不长期全量保存） | $[B, G, L, V]$ |
| $\log P_\theta, \log P_{\text{old}}$ | 采样 token 在新/旧策略下的对数概率 | $[B, G, L]$ |
| $R$ | 回答级标量奖励 | $[B, G]$ |
| $A$ | Token 级优势（或由 $[B, G]$ 广播） | $[B, G, L]$ |
| $V_\psi$ | Critic 网络对每个状态的价值估计 | $[B, G, L]$ |

## 策略建模与奖励基础

### 从语言模型到策略梯度

在给定 prompt $x$ 与已生成前缀 $y_{<t}$ 时，语言模型即定义了自回归策略 $\pi_\theta(y_t \mid x, y_{<t}) = \operatorname{softmax}(Z_{t,:})_{y_t}$；多步 Agent 场景进一步扩展为包含动作与环境观察的轨迹 $\tau = (s_0, a_0, o_1, \dots, s_T)$。基础策略梯度以优势 $A_{b,g,t}$ 对采样动作的对数概率加权：

$$
\mathcal{L}_{\text{PG}} = -\frac{\sum_{b,g,t} M_{b,g,t} A_{b,g,t} \log \pi_\theta(Y_{b,g,t} \mid X_b, Y_{b,g,<t})}{\sum_{b,g,t} M_{b,g,t}}
$$

当 $A > 0$ 时增大对应 token 概率，$A < 0$ 时压低对应概率。

### 奖励模型、RLHF 与 RLAIF

```mermaid
flowchart LR
    A[SFT 策略] --> B[同一 Prompt 采样多条回答并比较]
    B --> C[训练奖励模型 RM]
    C --> D[带 KL 惩罚的在线策略优化]
```

[InstructGPT](https://arxiv.org/abs/2203.02155) 确立的 RLHF 流程首先基于成对偏好 $(x, y_w, y_l)$ 训练奖励模型 $r_\phi$，最小化 Bradley-Terry 负对数似然：

$$
\mathcal{L}_{\text{RM}} = -\frac{1}{B} \sum_{b=1}^{B} \log \sigma(s_{w,b} - s_{l,b})
$$

在随后的在线策略优化中，加入固定参考策略 $\pi_{\text{ref}}$ 的 KL 惩罚防止策略在奖励漏洞上过度漂移：

$$
\max_\pi \; \mathbb{E}_{y \sim \pi(\cdot \mid x)}[r_\phi(x, y)] - \beta D_{\mathrm{KL}}\!\left(\pi(\cdot \mid x) \,\|\, \pi_{\text{ref}}(\cdot \mid x)\right)
$$

RLAIF 则改用 AI 依据明确原则生成偏好信号（如 [Constitutional AI](https://arxiv.org/abs/2212.08073) 先经历批评-修订 SFT，再由 AI 偏好驱动 RL），可降低人工标注成本但仍需防范反馈模型自身偏差。对于复合奖励 $R = \sum_k w_k R^{(k)}$，日志中必须分别记录各原始分量，以便排查权重冲突或奖励投机。

## 偏好优化与策略梯度算法

### DPO

[直接偏好优化](https://arxiv.org/abs/2305.18290) (Direct Preference Optimization, DPO) 由带 KL 约束的奖励目标解析推导得到静态偏好对上的分类损失，无需显式训练奖励模型或在线采样。设 $\ell_{\theta,w}, \ell_{\theta,l}, \ell_{\text{ref},w}, \ell_{\text{ref},l} \in \mathbb{R}^B$ 为策略与参考模型在 chosen/rejected 回答上的 masked log-prob 之和：

$$
\Delta_b = \beta \left[(\ell_{\theta,w,b} - \ell_{\text{ref},w,b}) - (\ell_{\theta,l,b} - \ell_{\text{ref},l,b})\right], \qquad
\mathcal{L}_{\text{DPO}} = -\frac{1}{B} \sum_{b=1}^{B} \log \sigma(\Delta_b)
$$

DPO 实现简洁且训练稳定，但无法探索静态偏好集未覆盖的分布，且对标注噪声、长度偏差及模板不一致高度敏感。

### PPO

[PPO](https://arxiv.org/abs/1707.06347) 同时维护 Actor 与体量相近的 Critic 网络 $V_\psi$。利用时序差分误差 $\delta_t = r_t + \gamma V_\psi(s_{t+1}) - V_\psi(s_t)$ 计算广义优势估计 (GAE) $\hat{A}_t = \sum_{l \ge 0} (\gamma \lambda)^l \delta_{t+l}$，在拟合价值函数均方误差的同时最大化裁剪代理目标：

$$
\rho_{b,g,t}(\theta) = \exp\left(\log P_{\theta,b,g,t} - \log P_{\text{old},b,g,t}\right)
$$

$$
J_{\text{PPO}} = \frac{1}{\sum M} \sum_{b,g,t} M_{b,g,t} \min\left(\rho_{b,g,t} \hat{A}_{b,g,t},\ \operatorname{clip}(\rho_{b,g,t}, 1-\varepsilon, 1+\varepsilon)\hat{A}_{b,g,t}\right)
$$

注意区分两类约束：PPO 的 $\operatorname{clip}$ 限制当前策略相对 rollout 策略 $\pi_{\text{old}}$ 的单步步长，而参考模型 KL 惩罚限制策略相对初始 SFT 锚点 $\pi_{\text{ref}}$ 的长期漂移。PPO 的主要工程瓶颈在于需同时驻留 Actor、Critic、Reference 与 Reward 四个模型。

### GRPO

[DeepSeekMath](https://arxiv.org/abs/2402.03300) 提出的组相对策略优化 (Group Relative Policy Optimization, GRPO) 移除了昂贵的 Critic 网络，改对每个 prompt 采样 $G$ 条回答并用组内标准化奖励直接作为优势：

$$
\hat{A}_{b,g} = \frac{R_{b,g} - \operatorname{mean}_{j=1}^{G} R_{b,j}}{\operatorname{std}_{j=1}^{G} R_{b,j} + \epsilon} \in \mathbb{R}^{B \times G}
$$

同一回答内所有有效 token 共享标量 $\hat{A}_{b,g}$，Sample-level 目标先按每条回答长度 $L_{b,g} = \sum_t M_{b,g,t}$ 归一化：

$$
J_{\text{GRPO}} = \frac{1}{B} \sum_{b=1}^{B} \frac{1}{G} \sum_{g=1}^{G} \frac{1}{L_{b,g}} \sum_{t=1}^{L} M_{b,g,t} \min\left(\rho_{b,g,t}\hat{A}_{b,g},\ \operatorname{clip}(\rho_{b,g,t}, 1-\varepsilon, 1+\varepsilon)\hat{A}_{b,g}\right)
$$

需区分算法与奖励来源：GRPO 是策略更新规则，而可验证奖励强化学习 (RLVR) 指奖励来自数学答案校验或代码单元测试。在 [DeepSeek-R1](https://arxiv.org/abs/2501.12948) 的正式训练路线中，依然需要先以少量冷启动长推理数据做 SFT 改善格式与可读性，再结合 GRPO 与拒绝采样多阶段迭代，才能兼顾推理深度与通用对话质量。

### DAPO

针对长思考 GRPO 中的熵坍缩、全对/全错零梯度组与截断长度噪声，[DAPO](https://arxiv.org/abs/2503.14476) 引入四项联合改进：

1. **Clip-Higher**：解耦裁剪上下界（令 $\varepsilon_{\text{high}} > \varepsilon_{\text{low}}$），为低概率正优势探索 token 留出更大的概率抬升空间，同时保持下界以防止分布坍塌。
2. **Dynamic Sampling**：动态过滤组内全对或全错（$\operatorname{std}(R_{b,:}) = 0$）的无效 prompt，仅将满足 $0 < \sum_{g=1}^{G} \mathbb{1}[R_{b,g} = 1] < G$ 的有效组纳入训练（需同步监控难度过滤率）。
3. **Token-Level Policy Gradient Loss**：取消单条长度 $L_{b,g}$ 归一化，改用全局有效 token 总数 $\sum M$ 作为分母，使长短回答中的每个 token 具有同等梯度权重：

$$
J_{\text{DAPO}} = \frac{\sum_{b,g,t} M_{b,g,t} \min\left(\rho_{b,g,t}\hat{A}_{b,g},\ \operatorname{clip}(\rho_{b,g,t}, 1-\varepsilon_{\text{low}}, 1+\varepsilon_{\text{high}})\hat{A}_{b,g}\right)}{\sum_{b,g,t} M_{b,g,t}}
$$

4. **Overlong Reward Shaping**：在缓冲区间 $(L_{\max} - L_{\text{cache}}, L_{\max}]$ 内施加线性递减的软长度惩罚（或屏蔽超长截断样本的策略梯度），避免把合理但刚好超长的推理与无意义死循环混同处罚。

### GSPO

[GSPO](https://arxiv.org/abs/2507.18071) (Group Sequence Policy Optimization) 主张奖励施加在整条序列上，因此 off-policy 校正与裁剪单位也应统一到序列级。它定义长度归一化的序列重要性比 $s_{b,g}(\theta)$，防止长序列概率连乘引起的数值极小化：

$$
s_{b,g}(\theta) = \exp\left[\frac{1}{L_{b,g}} \sum_{t=1}^{L} M_{b,g,t} \left(\log P_{\theta,b,g,t} - \log P_{\text{old},b,g,t}\right)\right] \in \mathbb{R}^{B \times G}
$$

$$
J_{\text{GSPO}} = \frac{1}{BG} \sum_{b=1}^{B} \sum_{g=1}^{G} \min\left(s_{b,g}\hat{A}_{b,g},\ \operatorname{clip}(s_{b,g}, 1-\varepsilon, 1+\varepsilon)\hat{A}_{b,g}\right)
$$

整条回答要么整体保留、要么整体裁剪，特别适合长推理与 MoE 模型的稳定优化；由于 $s$ 的尺度定义不同于逐 token 的 $\rho$，裁剪阈值 $\varepsilon$ 需单独标定。

### 算法横向对照

| 方法 | 数据来源 | 优势与监督形式 | 重要性比与裁剪单位 | 是否需要 Critic |
| :-- | :-- | :-- | :-- | :--: |
| DPO | 静态偏好对 | Chosen / Rejected Margin | 无 PPO 式比率 | 否 |
| PPO | 在线 Rollout | Critic + GAE | Token 级 | 是 |
| GRPO | 在线 Rollout | 组内相对奖励 | Token 级（Sample-level 归一化） | 否 |
| DAPO | 在线 Rollout（动态过滤） | 组内相对奖励 | Token 级（非对称裁剪、Token-level 归约） | 否 |
| GSPO | 在线 Rollout | 组内相对奖励 | 长度归一化 Sequence Ratio | 否 |

## Agentic RL 与多步交互

当模型在沙箱中读写文件、执行命令、检索网页并经历数十步反馈后才获得结果回报时，任务便进入多步 Agentic RL 范畴。此时需严格锁定可重置、隔离的沙箱快照（防止 Agent 修改测试断言或跨轨迹残留文件污染），并在动作掩码中排除工具返回的环境 Observation，仅对模型实际发出的思考与工具调用算梯度。

需要注意区分推理提示工程与参数更新型 RL：诸如 ReAct、Reflexion 仅在推理期组织思维链或文本反思，不更新模型权重；Toolformer 属于自监督构造工具调用 SFT 数据；唯有经由环境回报归因并实际优化策略参数的管线（如端到端轨迹训练框架 [Agent Lightning](https://arxiv.org/abs/2508.03680) 或 [训练框架](./frameworks.md) 中的 veRL/SLIME），才属于真正的 Agentic RL。

## 失败模式与诊断

| 失败模式 | 典型表现 | 应对策略 |
| :-- | :-- | :-- |
| Reward / Verifier Hacking | 奖励曲线飙升但实际能力或格式退化 | 引入隔离隐藏测试、反例校验与人工抽样 |
| Entropy Collapse | 模型输出迅速同质化、失去探索能力 | 调整温度、非对称裁剪上界或 KL 系数 |
| Zero-Variance Group | 组内全对或全错导致优势归零 | 实施动态采样过滤并调节题目难度分布 |
| Stale Rollout | 异步生成权重滞后导致大量裁剪 | 缩短训练与 rollout 权重同步周期，监控比率分布 |
| Catastrophic Forgetting | 专项指标提升而通用对话与安全回退 | 维持参考模型 KL 惩罚并混入通用回归任务 |
