---
title: 参数高效微调
---

在单张或少数消费级 GPU 上为 7B 基座模型做领域微调时，全参数更新需要同时存储完整梯度与 Adam 优化器状态，显存往往难以承受。参数高效微调 (Parameter-Efficient Fine-Tuning, PEFT) 通过冻结基座权重、仅更新少量附加参数解决这一瓶颈。其中低秩适配 (Low-Rank Adaptation, LoRA) 假设下游任务所需的权重增量具有较低的内在秩，在保留基座能力的同时大幅压缩训练状态与多任务存储开销（[LoRA 论文](https://arxiv.org/abs/2106.09685) ）。

## 方法定位与低秩参数化

### 方法定位

LoRA 只改变线性层的参数化方式与梯度更新范围，不改变 SFT、DPO 或蒸馏自身的损失函数。它主要削减三类成本：

- **可训练参数**：仅更新低秩旁路矩阵，基座权重保持冻结 (`requires_grad = False`)。
- **梯度与优化器状态**：冻结参数不产生梯度，也不需要存储一阶、二阶动量。
- **多任务部署存储**：一份基座权重可按需挂载多个轻量 adapter。

需要注意的是，LoRA 不会自动缩减前向/反向激活值与注意力矩阵的显存，也不会改变基座权重本身的加载占用；长上下文训练下激活值仍可能是主要显存消耗。

### 数学形式与张量形状

设线性层冻结权重为 $W_0 \in \mathbb{R}^{d_{\text{out}} \times d_{\text{in}}}$，输入激活为 $X \in \mathbb{R}^{B \times S \times d_{\text{in}}}$。LoRA 引入两个低秩矩阵 $A \in \mathbb{R}^{r \times d_{\text{in}}}$ 与 $B_{\text{LoRA}} \in \mathbb{R}^{d_{\text{out}} \times r}$（$r \ll \min(d_{\text{in}}, d_{\text{out}})$），前向计算为：

$$
\Delta W = \frac{\alpha}{r} B_{\text{LoRA}} A, \qquad
Y = X W_0^\top + \frac{\alpha}{r} (X A^\top) B_{\text{LoRA}}^\top \in \mathbb{R}^{B \times S \times d_{\text{out}}}
$$

以 $d_{\text{in}} = d_{\text{out}} = 4096$、$r = 16$ 为例，单层全量参数为 $16{,}777{,}216$，而 LoRA 分支仅包含 $r(d_{\text{in}} + d_{\text{out}}) = 131{,}072$ 个参数，约占 $0.78\%$。工程上通常随机初始化 $A$、零初始化 $B_{\text{LoRA}}$，确保训练初始时刻 $\Delta W = 0$，模型输出与基座完全一致。

```python
from peft import LoraConfig, get_peft_model

config = LoraConfig(
    r=16,
    lora_alpha=32,
    lora_dropout=0.05,
    target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
    bias="none",
    task_type="CAUSAL_LM",
)
model = get_peft_model(base_model, config)
model.print_trainable_parameters()
```

## 目标模块与关键超参数

| 参数 | 作用 | 调整原则 |
| :-- | :-- | :-- |
| `r` | 控制低秩增量矩阵的秩与容量 | 通常从 8 或 16 起步；若更高 `r` 仅压低训练 loss 而验证指标未提升，说明多余容量未转化为泛化能力 |
| `lora_alpha` | 通过 $\alpha / r$ 缩放增量输出幅度 | 横向比较不同 `r` 时建议保持 $\alpha / r$ 比值恒定 |
| `lora_dropout` | 对低秩分支输入施加正则化 | 小数据集可设 `0.05` 缓解过拟合 |
| `target_modules` | 指定注入低秩旁路的线性层 | 轻量适配先覆盖注意力投影 `q/k/v/o_proj`，任务差异大时再扩展至 MLP (`gate/up/down_proj`) |
| `bias` | 控制是否微调偏置项 | 默认保持 `none` 以控制任务专属参数数量 |

不同模型家族的模块命名存在差异，配置前应先检查 `model.named_modules()`，避免命中零个模块。

## QLoRA

[QLoRA](https://arxiv.org/abs/2305.14314) 在 LoRA 基础上进一步将冻结基座压缩至 4-bit 存储，由三项技术协同组成：

- **NF4 (4-bit NormalFloat)**：针对近似正态分布的预训练权重设计的非均匀信息论最优 4-bit 量化网格；前向/反向矩阵乘时按块反量化至 `bfloat16` 或 `float16` 参与计算，LoRA 旁路与梯度仍保持高精度。
- **双重量化 (Double Quantization)**：对每个量化块伴随的缩放常数再做一次量化，进一步摊薄量化元数据占用的显存。
- **分页优化器 (Paged Optimizer)**：借助 CUDA 统一内存机制，在长序列等瞬时显存尖峰期间将部分优化器状态临时换出至主机内存，避免 OOM。

```python
import torch
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from transformers import AutoModelForCausalLM, BitsAndBytesConfig

quant_config = BitsAndBytesConfig(
    load_in_4bit=True,
    bnb_4bit_quant_type="nf4",
    bnb_4bit_use_double_quant=True,
    bnb_4bit_compute_dtype=torch.bfloat16,
)
model = AutoModelForCausalLM.from_pretrained(base_model_id, quantization_config=quant_config)
model = prepare_model_for_kbit_training(model)
model = get_peft_model(
    model,
    LoraConfig(r=16, lora_alpha=32, target_modules="all-linear", task_type="CAUSAL_LM"),
)
```

QLoRA 会引入一定量化误差并依赖特定量化内核（详细量化原理见 [模型压缩](../inference/compression.md) ）。若效果明显弱于全精度 LoRA，需优先排查计算 `dtype`、学习率以及是否将关键层意外量化。

## 保存、合并与故障定位

保存产物时除 adapter 权重和 `r`/`lora_alpha`/目标模块配置外，还必须记录基座模型的精确 revision、Tokenizer 与聊天模板。推理部署时支持两种模式：固定单任务可直接按 $W_{\text{merged}} = W_0 + \frac{\alpha}{r} B_{\text{LoRA}} A$ 合并回基座以消除旁路开销；多任务场景则可保持基座共享并动态切换不同 adapter（量化基座合并需关注反量化与重量化引入的精度偏差）。

| 现象 | 优先排查方向 |
| :-- | :-- |
| 可训练参数量为 0 | `target_modules` 名称是否与实际模型层名匹配 |
| 训练 loss 几乎不变 | 标签掩码、学习率设置或梯度是否正常传至 LoRA 分支 |
| 重新加载 adapter 输出异常 | 基座 revision、Tokenizer 或聊天模板是否与训练时一致 |
| 显存降幅不及预期 | 序列长度、Batch Size、激活值或参考模型占用 |
| 合并前后推理输出不一致 | `lora_alpha / r` 缩放系数、合并精度或重复加载 adapter |
