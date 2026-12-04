---
title: 模型压缩
---

模型压缩通过降低数值表示精度、移除冗余结构或迁移教师能力，在可接受的质量退化范围内削减显存占用、访存带宽与部署成本。压缩效果必须基于统一输入评测任务准确率、结构化输出解析率以及端到端 TTFT/TPOT/吞吐；仅凭权重文件体积变小无法代表实际推理加速。

## 量化

量化 (Quantization) 将 FP32、BF16 或 FP16 的权重或激活映射至 INT8、INT4 或 FP8 等低位宽表示。仿射量化的基本映射与反量化过程如下：

$$
r = s \cdot (q - z), \qquad q = \operatorname{clip}\left(\operatorname{round}\left(\frac{r}{s}\right) + z,\ q_{\min},\ q_{\max}\right)
$$

其中 $s$ 为步长 (Scale)，$z$ 为零点 (Zero Point)。对称量化取 $z = 0$，实现简单；非对称量化适合偏态分布。按粒度划分，Per-channel 或 Per-group 相比全张量共享单一 Scale (Per-tensor) 能更精细地控制通道方差差异导致的误差。

```python
import torch

def symmetric_int8_quantize(x):
    scale = x.abs().max() / 127.0
    q = torch.round(x / scale).clamp(-128, 127).to(torch.int8)
    dq = q.float() * scale
    return q, scale, dq
```

### 训练后量化与量化感知训练

- **PTQ (Post-Training Quantization)**：无需重新训练，仅靠少量校准样本统计激活与权重范围，部署成本低，是当前大模型量化主流。代表方法包括按列利用二阶 Hessian 近似信息补偿量化误差的 [GPTQ](https://arxiv.org/abs/2210.17323) 、基于激活幅值识别并等比缩放显著权重的 [AWQ](https://arxiv.org/abs/2306.00978) ，以及针对正态权重分布分位数设计的 4-bit [NF4](https://arxiv.org/abs/2305.14314) 。
- **QAT (Quantization-Aware Training)**：在训练前向中插入伪量化节点模拟舍入误差，精度保持最优，但训练成本较高。

### 量化对象选择与回退排查

权重量化 (W4A16/W8A16) 最直接降低显存占用并加速 Decode 访存；权重与激活同时量化 (W8A8/FP8) 可利用 Tensor Core 进一步提升计算吞吐；KV Cache 量化则专攻长上下文并发瓶颈。若 4-bit 量化后发现 JSON 格式解析错误或逻辑退化明显，可按「调整分组大小 (Group Size) -> 升级至 8-bit -> 对 `lm_head` 与 Embedding 等敏感层保留高精度」的顺序逐级回退验证。

## 剪枝与蒸馏衔接

剪枝 (Pruning) 移除不重要的权重或网络组件（经典幅值剪枝与[彩票假设](https://arxiv.org/abs/1803.03635)见 [Han 等人](https://arxiv.org/abs/1506.02626) ），依据粒度分为两类：

- **非结构化剪枝**：将幅值低于阈值 $\theta$ 的单个权重置零。虽然压缩率高，但生成的稀疏模式极不规则，通用矩阵乘法内核难以跳过零值计算，通常只能减小静态存储而无法缩短推理延迟。NVIDIA Ampere 及更新架构支持的 2:4 半结构化稀疏（每 4 个连续权重至少保留 2 个非零）可在硬件与内核配合下兼顾速度与精度。
- **结构化剪枝**：直接整组移除注意力头、通道、Transformer 层或 MoE 专家，同步缩小矩阵乘法维度，无需稀疏硬件即可在推理引擎上获得真实的延迟与显存收益，但通常需结合微调或知识蒸馏恢复精度。

若压缩后仍难以满足低延迟服务要求，可参考 [蒸馏](../train/distillation.md) 将大教师模型的能力迁移至更紧凑的学生架构。
