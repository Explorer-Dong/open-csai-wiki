---
title: 多模态与扩散模型
---

文本大模型在符号序列上表现优异，但真实任务往往需要理解图像、音频与视频，或生成连续的视觉与听觉信号。当前主流架构沿两条互补路线演进：一条是以图文对齐与视觉 token 接入为核心的多模态理解架构，另一条是以逐步去噪为核心的扩散生成模型。

## 多模态理解架构

多模态理解模型的核心是将非文本信号编码并对齐到语言模型的语义空间，使同一模型能够联合处理文本与多模态输入。在 [ViT](https://arxiv.org/abs/2010.11929) 将图像切分为 patch 序列、[CLIP](https://arxiv.org/abs/2103.00020) 通过对比学习实现图文语义对齐之后，以 [BLIP-2](https://arxiv.org/abs/2301.12597) 与 [LLaVA](https://arxiv.org/abs/2304.08485) 为代表的「模态编码器 + 投影对齐层 + 大语言模型」成为视觉语言模型 (Vision-Language Model, VLM) 的主流结构。

```mermaid
flowchart LR
    A[图像 / 音频 / 视频] --> B[模态编码器 ViT 等]
    B --> C[投影对齐层 Linear / Q-Former]
    D[文本提示] --> E[Tokenizer & Embedding]
    C --> F[交叉注意力或序列拼接]
    E --> F
    F --> G[大语言模型主干]
```

### 模态编码与 Token 开销

视觉与音频编码器首先把连续信号转换为特征序列。图像通常采用 ViT 按固定边长 $P$ 切分为 patch；给定输入分辨率 $H \times W$，生成的视觉 token 数量为：

$$
n_{\text{patch}} = \left\lfloor \frac{H}{P} \right\rfloor \times \left\lfloor \frac{W}{P} \right\rfloor
$$

例如分辨率为 $336 \times 336$、$P = 14$ 时，单张图像会产生 $24 \times 24 = 576$ 个视觉 token。图像分辨率与视频抽帧率直接决定了上下文长度占用、显存压力和首字延迟，训练与推理阶段的图像缩放、归一化参数及拼接模板必须保持严格一致。

### 跨模态对齐与融合

- **投影层对齐**：编码器输出维度通常与语言模型隐藏层维度不同，需经线性投影、MLP (LLaVA) 或可学习查询压缩模块（BLIP-2 的 Q-Former）映射到语言模型空间。
- **信息融合方式**：常见策略包括「Token 拼接」（将视觉 token 直接插入文本序列共同参加自注意力）与「Cross Attention」（文本 token 在特定层查询视觉特征）。在多模态微调（如图表问答）中，通常对图像占位符与问题部分屏蔽损失，仅针对答案部分计算交叉熵，并需重点防范模型绕过图像信息而编造数值。

## 扩散生成模型

扩散模型 (Diffusion Model) 通过学习逆转逐步加噪过程来生成图像、音频或视频。从 [DDPM](https://arxiv.org/abs/2006.11239) 建立简洁的去噪训练目标，到 [DDIM](https://arxiv.org/abs/2010.02502) 将采样推广为少步确定性过程，再到 DiT (Diffusion Transformer) 与 Flow Matching，扩散模型已经成为连续信号生成的主流范式。

### 前向加噪与反向去噪

前向过程向干净数据 $x_0$ 逐步注入高斯噪声；设噪声系数为 $\beta_t$，$\alpha_t = 1 - \beta_t$ 且累积乘积为 $\bar{\alpha}_t = \prod_{s=1}^{t} \alpha_s$，则任意时间步 $t$ 的加噪状态 $x_t$ 具有闭式分布：

$$
q(x_t \mid x_0) = \mathcal{N}\left(x_t; \sqrt{\bar{\alpha}_t}\,x_0, (1 - \bar{\alpha}_t)\mathbf{I}\right)
$$

训练时可直接采样时间步 $t$ 与标准高斯噪声 $\epsilon$ 构造 $x_t = \sqrt{\bar{\alpha}_t}\,x_0 + \sqrt{1 - \bar{\alpha}_t}\,\epsilon$，并让网络 $\epsilon_\theta(x_t, t)$ 学习预测所加噪声（或等价预测速度 $v$ 与原图 $x_0$）：

$$
\mathcal{L} = \mathbb{E}_{x_0, \epsilon, t}\left[\lVert \epsilon - \epsilon_\theta(x_t, t) \rVert^2\right]
$$

```python
def add_noise(x0, noise, t, alphas_cumprod):
    a = alphas_cumprod[t][:, None, None, None]
    return a.sqrt() * x0 + (1 - a).sqrt() * noise
```

### 条件控制与采样调度

推理阶段从纯噪声 $x_T$ 出发，沿调度器 (Scheduler) 定义的时间步逐步去噪至 $x_0$。文本条件通常经文本编码器后通过 Cross Attention 或自适应归一化注入去噪网络。为增强条件控制强度，常采用分类器无关引导 (Classifier-Free Guidance, CFG)：

$$
\hat{\epsilon} = \epsilon_\theta(x_t, t, \emptyset) + w\left(\epsilon_\theta(x_t, t, c) - \epsilon_\theta(x_t, t, \emptyset)\right)
$$

其中 $w$ 为引导尺度，$w = 1$ 退化为普通条件生成，增大 $w$ 会让结果更贴合提示词 $c$，但过高容易导致过饱和与伪影。同时，采样步数与去噪前向次数呈线性关系；使用 DDIM、DPM-Solver 等少步调度器或一致性蒸馏可以在质量饱和的前提下显著降低生成延迟。调度器、时间步范围与数据类型精度 (`dtype`) 必须与模型训练配置匹配。
