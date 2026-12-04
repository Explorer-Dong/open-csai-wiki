---
title: 架构
---

大模型并非单一技术，而是一条从统计语言建模、表示学习、Transformer、稀疏扩展到推理与多模态生成逐步演化出来的技术链。本章节按结构演进与规模规律组织，重点关注各阶段的目标函数、计算瓶颈、架构约束与可扩展性。

## 学习路径

| 目标 | 推荐阅读 | 关注重点 |
| :-- | :-- | :-- |
| 建立基础概念 | [Transformer 与基础组件](./transformer.md) -> [预训练](../train/pre-training.md) | Token、语言建模、注意力机制、训练目标 |
| 理解现代 LLM 架构 | [Transformer 与基础组件](./transformer.md) -> [MoE](./moe.md) | Decoder-only、KV Cache、GQA、MoE |
| 理解能力来源 | [预训练](../train/pre-training.md) -> [Scaling Law](./scaling-law.md) -> [SFT](../train/sft.md) | 参数、数据、算力配比与监督适配 |
| 研究推理模型 | [强化学习](../train/rl.md) -> [推理与测试时扩展](./reasoning.md) -> [Scaling Law](./scaling-law.md) | RLVR、GRPO、Verifier、Test-time Scaling |
| 研究多模态生成 | [多模态与扩散模型](./multimodal.md) -> [Transformer 与基础组件](./transformer.md) | 图文对齐、视觉 Token、DDPM 与 CFG |

## 技术演化脉络

```mermaid
flowchart TD
    A[统计语言模型] --> B[分布式表示]
    B --> C[序列模型]
    C --> D[Seq2Seq 与 Attention]
    D --> E[Transformer]
    E --> F[预训练范式]
    F --> G[Scaling Law]
    F --> H[后训练]
    G --> I[MoE 稀疏扩展]
    E --> J[高效架构]
    J --> G
    J --> K[长上下文与低成本推理]
    H --> L[推理能力]
    L --> M[测试时扩展]
    F --> N[多模态模型]
    N --> R[视频理解模型]
    O[生成模型] --> P[扩散模型]
    P --> Q[DiT 与 Flow Matching]
    Q --> N
    Q --> S[视频生成模型]
```

| 阶段 | 代表技术 | 核心问题 | 后续影响 |
| :-- | :-- | :-- | :-- |
| 统计语言模型 | n-gram | 用条件概率建模词序列 | 定义语言建模任务 |
| 分布式表示 | Word2Vec、GloVe | 缓解 one-hot 表示稀疏问题 | 建立词向量与语义空间 |
| 序列模型 | RNN、LSTM、GRU | 处理变长文本序列 | 形成上下文状态建模思路 |
| 编码器-解码器 | Seq2Seq、Attention | 支持输入到输出序列映射 | 推动机器翻译和生成任务 |
| Transformer | Self-Attention | 并行建模长距离依赖 | 成为大模型主架构 |
| 预训练模型 | ELMo、BERT、GPT、T5 | 从大规模语料中学习通用能力 | 形成基础模型 (Foundation Model) 范式 |
| 扩展定律 | Kaplan Scaling Law、Chinchilla | 研究参数、数据、算力的配比 | 指导大规模训练预算分配 |
| 稀疏扩展 | MoE、Switch Transformer、Mixtral | 降低单 token 计算成本 | 支持更大总参数规模 |
| 后训练 | SFT、RLHF、DPO、GRPO | 让模型更符合指令和偏好 | 形成对话与助手类交互模型 |
| 推理能力 | CoT、Self-Consistency、Verifier | 显式组织多步求解过程 | 推动测试时计算扩展 |
| 高效架构 | RoPE、GQA、FlashAttention、KV Cache | 降低训练和推理开销 | 支持长上下文与高吞吐服务 |
| 多模态与生成 | CLIP、LLaVA、DDPM、DiT | 对齐跨模态信号与连续信号生成 | 走向原生多模态理解与生成 |

## 现代大模型的分层视角

| 层次 | 典型对象 | 关键问题 | 对应章节 |
| :-- | :-- | :-- | :-- |
| 表示层 | Token、Embedding、Positional Encoding | 如何把离散输入变成可计算表示 | [Transformer 与基础组件](./transformer.md) |
| 架构层 | Attention、FFN、Normalization、MoE | 如何组织参数和计算路径 | [Transformer 与基础组件](./transformer.md)、[MoE](./moe.md) |
| 规模规律层 | 参数量、Token 数、FLOPs 配比 | 如何规划训练与计算预算 | [Scaling Law](./scaling-law.md) |
| 推理层 | CoT、搜索树、Verifier、Test-time Scaling | 如何在回答时分配计算预算 | [推理与测试时扩展](./reasoning.md) |
| 多模态层 | VLM、Diffusion、DiT | 如何理解和生成非文本模态 | [多模态与扩散模型](./multimodal.md) |

## 常见误区

| 误区 | 更准确的理解 |
| :-- | :-- |
| 参数越大模型一定越强 | 参数量必须和 token 数、数据质量、训练预算、后训练策略一起评估 |
| Transformer 等于大模型全部 | Transformer 只是主干结构，能力还高度依赖数据、训练、对齐与推理优化 |
| 推理能力只来自 CoT 提示词 | 推理能力依赖预训练语料、SFT 轨迹、RLVR、Verifier 与测试时计算共同塑造 |
| 多模态只是给 LLM 接图像编码器 | 还涉及跨模态空间对齐、视觉 token 压缩、模板一致性和幻觉控制 |

## 参考资料

- [CS 336: Language Modeling from Scratch](https://stanford-cs336.github.io/spring2025/)
- [深度学习论文精读](https://github.com/mli/paper-reading)
- [LLM 架构图集](https://sebastianraschka.com/llm-architecture-gallery/)
- [Attention Is All You Need](https://arxiv.org/abs/1706.03762)
- [Scaling Laws for Neural Language Models](https://arxiv.org/abs/2001.08361)
- [Training Compute-Optimal Large Language Models](https://arxiv.org/abs/2203.15556)

![LLM 架构](https://cdn.dwj601.cn/images/20260320143032502.webp)
