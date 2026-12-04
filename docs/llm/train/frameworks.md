---
title: 训练框架
---

大模型训练框架处于底层算子与上层算法之间，负责把模型定义、并行切分、优化器调度与强化学习采样落地到集群硬件。例如在两张消费级 GPU 上用 QLoRA 微调 7B 模型时，选择配置驱动的微调框架即可快速上线；而在数百张 GPU 上从头预训练千亿参数 MoE 模型，则需要高度定制的多维并行框架。选型前应先明确训练阶段、硬件拓扑与团队工程维护能力。

## 框架选型定位

| 框架 | 核心定位 | 典型适用场景 |
| :-- | :-- | :-- |
| [PyTorch](./pytorch.md) | 张量计算、自动微分与原生分布式基础设施 | 自定义模型研究、中小规模训练与 FSDP2 实践 |
| DeepSpeed | ZeRO 状态切分、CPU/NVMe 卸载与通信重叠 | 显存受限的多机训练与混合精度加速 |
| Megatron-LM | Transformer 多维并行与高性能融合内核 | 超大规模预训练、3D 并行与长序列并行 |
| LLaMA-Factory | 配置化与可视化一体化微调工作流 | 开源模型 SFT、LoRA/QLoRA 与轻量偏好对齐 |
| TRL | Hugging Face 生态后训练算法库 | 快速验证 SFT、DPO、PPO 与 GRPO 算法原型 |
| veRL | 混合执行引擎驱动的分布式 RL 框架 | 大规模在线 RLHF、GRPO 与可验证奖励训练 |
| SLIME | 深度连接 Megatron 训练与 SGLang 生成的 RL 框架 | 大规模在线强化学习、OPD 与 Agent 轨迹训练 |

无论使用哪类高层框架，全局有效 Batch、并行进程拓扑、学习率调度与检查点跨规模转换等底层约束依然存在。评估框架时应重点考察其对目标架构的支持度、检查点可恢复性、异步权重同步效率以及故障定位便利度。

## 通用与大规模预训练框架

### DeepSpeed

[DeepSpeed](https://www.deepspeed.ai/) 是微软开源的深度学习训练优化系统，核心特色是以 [ZeRO](./distributed.md#zero) 消除数据并行中的优化器状态、梯度与参数冗余（[ZeRO 原论文](https://arxiv.org/abs/1910.02054) ），并通过 ZeRO-Offload / ZeRO-Infinity 支持将训练状态卸载至主机内存或 NVMe 存储，从而显著突破单卡显存上限。

使用时通常通过 JSON 配置文件接管混合精度、梯度累积、优化器与 ZeRO 阶段，经由 `deepspeed --num_gpus=8 train.py --deepspeed ds_config.json` 启动，并结合梯度通信重叠降低跨卡延迟。工程上需注意全局 Batch 换算关系 (`train_batch_size = micro_batch * grad_accum * dp_size`)，当 ZeRO-3 的 All-Gather 通信占比过高时，应实测吞吐并权衡是否回退至 ZeRO-2。

### Megatron-LM

[Megatron-LM](https://github.com/NVIDIA/Megatron-LM) 是 NVIDIA 开源的大规模 Transformer 训练框架（[原论文](https://arxiv.org/abs/1909.08053) ），专注于解决超大规模集群上的多维并行与硬件利用率问题。其核心能力包括：

- **3D 并行与序列并行**：将张量并行 (TP)、流水线并行 (PP) 与数据并行 (DP) 组合为统一进程网格，并利用序列并行 (Sequence Parallelism) 将 LayerNorm 与 Dropout 层的激活显存按序列维度切分分摊。
- **融合算子与数据流水线**：内置面向 Transformer 的高效融合内核（如融合旋转位置编码、层归一化与注意力算子）以及高性能序列打包加载管线。

Megatron-LM 配置和集群运维门槛较高，变更并行拓扑时通常需要专用脚本转换检查点格式，适合具备成熟多机调度与通信调优经验的团队用于大规模预训练。

## 微调与后训练框架

### LLaMA-Factory

[LLaMA-Factory](https://github.com/hiyouga/LLaMA-Factory) 将百余种主流开源大模型及多模态模型的词表模板、数据注册与微调流程封装为统一的 YAML 配置、CLI 工具 (`llamafactory-cli train` / `llamafactory-cli webui`) 与 Web UI，大幅降低单机或中小规模集群进行 SFT、LoRA/QLoRA 及 DPO/ORPO/GRPO 微调的工程门槛。

使用 LLaMA-Factory 时需注意：训练产出的 LoRA adapter 与基座模型的精确 revision 及对话模板强绑定，版本变更后不可直接混用；对于需要数百卡精细控制 3D 并行拓扑的预训练任务，应切换回 Megatron-LM 或 DeepSpeed。

### TRL

[TRL](https://huggingface.co/docs/trl/index) (Transformer Reinforcement Learning) 是 Hugging Face 生态下的后训练库，与 `transformers`、`peft` 及 `accelerate` 无缝衔接。它围绕 `SFTTrainer`、`DPOTrainer`、`PPOTrainer` 与 `GRPOTrainer` 抽象了常见对齐算法的训练循环，适合快速开展不同后训练目标的消融对比实验。在开展大规模在线 RL 训练时，TRL 常需对接 vLLM 等外部推理引擎加速 rollout，超大规模场景下则建议转向专用分布式 RL 框架。

## 强化学习框架

```mermaid
flowchart LR
    A[训练引擎：更新策略权重] -->|同步最新权重| B[Rollout 引擎：并行采样轨迹]
    B --> C[环境沙箱 / 规则验证器：计算奖励]
    C -->|带奖励轨迹与 Mask| A
```

在线强化学习系统同时包含策略生成 (Rollout)、奖励评分与梯度更新三类异构负载，计算形态和并行需求截然不同。

### veRL

[veRL](https://github.com/volcengine/verl) (Volcano Engine Reinforcement Learning) 采用「单一控制器 + 多可调度 Worker」的混合执行模型，将 Actor、Critic、Reference、Reward Model 与 Rollout 引擎统一编排在同一集群拓扑内，支持根据各角色特性分配独立的并行策略与 GPU 资源。对于数学竞赛或代码验证等 GRPO 任务，veRL 能够灵活调度大规模并发采样并同步监控 KL 散度、奖励均值与策略更新比率。

### SLIME

[SLIME](https://github.com/THUDM/slime) 是面向大规模在线 RL 与 Agent 轨迹训练的框架，将 Megatron-LM 训练端与高吞吐 SGLang 生成端整合为一体，同时支撑 On-Policy Distillation (OPD) 与多轮工具环境交互。

在异步权重同步架构下，Rollout 端使用的策略版本可能短暂滞后于训练端最新权重，若版本差过大导致重要性采样比 $\rho_t(\theta)$ 剧烈偏离 1，将频繁触发 PPO/GRPO 裁剪并削弱有效梯度。工程上不仅需要关注总生成吞吐，更应跟踪有效样本率 (`valid_rate`)——即剔除格式错误与超时后真正进入策略更新的轨迹比例，并建立沙箱中断重试与轨迹重放机制。
