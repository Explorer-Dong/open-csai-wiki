---
title: 训练
---

模型训练把语料、网络结构与优化算法组织为可复现的参数更新流程。学习训练体系时，应先理解单次前向、反向传播与参数更新的基本机制（前置知识见 [深度学习](../../base/ai/deep-learning.md#全连接神经网络) 与 [PyTorch](./pytorch.md) ），再按监督信号来源依次掌握各训练阶段、参数高效微调以及规模化所需的分布式并行与工程框架。

```mermaid
flowchart LR
    A[通用语料] --> B[预训练]
    B --> C[SFT 有监督微调]
    C --> D[RL 强化学习]
    C --> E[蒸馏学生模型]
    D --> F[领域教师模型]
    F --> E
```

## 训练阶段与监督信号

| 主题 | 训练数据或状态 | 直接监督信号 | 代表方法 |
| :-- | :-- | :-- | :-- |
| [预训练](./pre-training.md) | 大规模连续语料 | 真实 token 或被遮蔽文本 | CLM、MLM、持续预训练 |
| [有监督微调](./sft.md) | 指令与目标示范回答 | Assistant 与 Tool Call token | Full SFT、LoRA、QLoRA |
| [强化学习](./rl.md) | 偏好对、当前策略回答或交互轨迹 | 偏好奖励、可验证规则、环境回报 | RLHF、DPO、PPO、GRPO、DAPO、GSPO |
| [模型蒸馏](./distillation.md) | 固定数据、教师序列或学生 rollout | 教师概率分布、序列或隐藏表示 | KD、SeqKD、OPD、MOPD |

上述路径可以根据目标灵活裁剪：轻量化场景可以直接基于成熟教师做蒸馏，通用对话助手也不一定引入在线 RL；无论采用哪种组合，都应明确数据来源、监督信号与参与 loss 计算的 token 范围（即 loss mask）。

## 微调方式、并行与框架

- **[参数高效微调](./peft.md)**：LoRA 与 QLoRA 改变的是可训练参数集合与基座权重存储精度，可用于 SFT、偏好优化或蒸馏。
- **[分布式训练](./distributed.md)**：单卡无法容纳模型或吞吐不足时，按显存与互联拓扑组合 DDP、ZeRO/FSDP、Tensor Parallel、Pipeline Parallel 与 Expert Parallel。
- **[训练框架](./frameworks.md)**：结合训练规模与阶段选择 PyTorch、DeepSpeed、Megatron-LM、LLaMA-Factory、TRL、veRL 或 SLIME。

## 检查点与实验复现规范

可恢复检查点至少应包含模型权重、优化器状态、学习率调度器、随机数状态、数据读取位置、Tokenizer 配置与全局步数。分布式写入检查点时，建议先写入临时目录，待所有分片校验通过后再原子切换版本目录，避免故障留下无法恢复的半成品。

每次训练实验还应记录代码 commit、数据 manifest（见 [数据管线](../data/pipeline.md) ）、模型配置、并行拓扑、随机种子与超参数。评估效果时需保留训练前基线并覆盖多维 [模型评测](../data/evaluation.md) ，仅靠训练 loss 下降无法确认模型是否真正获得目标能力且未出现通用能力退化。
