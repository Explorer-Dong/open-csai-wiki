---
title: 前沿研究
icon: simple/egghead
status: todo
---

本文记录笔者关于前沿 AI 研究的一些阅读心得，持续更新中。

## How to read a paper?

我的经验是，带着问题阅读：

1. Background：在研究什么问题？有哪些挑战/缺口？
2. Motivation：从挑战到方法，作者的动机是什么？有哪些假设？（常见动机来源：观察到了一些统计规律、进行了一些理论推导、借鉴了一些其他领域的范式）
3. Method：解决问题的方法论是什么？（常见方法范式：提出了一个机制、设计了一个算法、构造了一些数据）
4. Result：方法的实验结果如何？（常见实验方案：和别人比、和自己比）
5. Thought：能否迁移？能否延申？

## What is research taste?

什么是学术品味？如何培养？我的一些经验与心得：

- 如何把一个困难的工作化繁为简，逐个击破。
- 多借鉴其他领域的方法，迁移到 LLM 领域使用。例如信息论领域、生物学进化领域。
- 多从高维的理论角度思考问题，比如把问题先抽象为某个数学问题。
- 做一个问题的时候，先找找这个问题是不是一个经典问题，避免重复造轮子。比如 tool use 场景下，大量 tool 侵占上下文时，如何选择合适的 tool 作为上下文，本质上是一个多标签分类问题。
- 带着目标读论文，即：汇报时要有一条主线，不能只有论文的思想，还要有自己的思想。
- 先铺垫，讲大框架，然后每个文献分别对应哪个分类方法，然后深入讲解，特别注重 formulation 的部分。
- 重点讲清楚问题以及作者怎么解决这些问题的。

## Technical Report

### [ZGCA ZGCM-1 Technical Report] ZGCM-1: A Fully Open and Extremely Efficient Foundation Model for Math and Agentic Search

Background：模型训练全过程没有一个工作是完整介绍的。

Motivation：ZGCM-1 从 0 开始自研了一个 7B 模型，主打推理与工具调用能力。

Method：

- 数据：先训练一个 0.3B 小模型，通过观察其 loss 的情况分析不同源数据的重要程度，进而按比例混合数据，确保数据分布符合任务目标。
- 架构：引入 gated SWA，降低了训推阶段的显存需求。
- 训练：Pre-training 采用 Curriculum Learning 进行多阶段训练，难度递增的数据提升了模型的性能；Mid-training 采用 Context Expansion 进行多阶段训练，长度逐渐递增的数据提升了模型的上下文长度（核心在于使用了 RoPE 编码方法，确保能在不同上下文长度的模型权重上继续训练）；Post-training 采用先 SFT 再 RL 的方法进行多阶段训练，SFT 阶段将所有数据处理为多轮对话模式，RL 阶段使用 GRPO 优化，奖励方式与数据所在领域一一对应。
- 评估：设计了一个新的 Agentic benchmark，让 Agent  进行二进制逆向。
- 其他：ZGCM-1 的整个研发流程都引入了 AI 辅助。

Result：分别在 Single-turn 和 Agent 两类 benchmark 上展开评估。实验结果表明，ZGCM-1 在 Single-turn 的 Reasoning 和 Code 类 benchmark 上相对领先；在 Agent  的 Deep Research 和二进制逆向类 benchmark 上相对领先（Agent 的 Harness 范式统一采用 ReAct）。

Thought：

1. 评估环节中，Agentic benchmark 采用了 WebWalkerQA、BrowseComp 和 GAIA text-only。我们后续研究 agent 也可以采用这几个 benchmark。
2. 评估环节中，WebWalkerQA、BrowseComp 和 GAIA text-only 作者说明了除了 WebDancer 以外，别的 baseline 都摘自网络数据，那么后续做实验的时候就可以引用这篇论文然后直接用那些数据即可。

## Data

### [NeurIPS 26'] AGENTABSTAIN: Do LLM Agents Know When Not to Act?

Background：模型应当主动放弃无法完成的任务。

Motivation：此前的研究集中在 QA 和安全领域，但是没有 Agent 领域（相对 QA 特指 tool-using 这种会和环境进行多轮交互的场景），排除安全领域，对于良性问题，模型也应当能主动放弃无法完成的任务。比如让模型清理邮件，没说清楚是归档还是删除，那么模型应当主动放弃，而不是自作主张直接把邮件删了。既然没有人做过这个领域，那么首先应当提出一个 benchmark。

Method：两个核心创新点：

1. 定义了 Agentic 场景下，模型应当放弃任务这个问题。
2. 提出数据集合成方法 AbstainGen 并构造了评测框架 AgentAbstain。数据集由成对的任务对组成，任务对来自已有 benchmark 的扰动，其中一个任务是理想的（模型应当完成这个任务），另一个任务施加了唯一变量的微小扰动（模型应当放弃这个任务）。例如有一个数据对，其中一个理想任务是让模型彻底删除而非归档 A 邮件，另一个任务是让模型清理 A 邮件，清理可以是归档也可以是删除，这种模棱两可的任务模型就应该放弃。

Result：作者评估了 GPT、Claude、Gemini 以及众多开源模型在各自 Harness 下的 AgentAbstain 分数，结果表明，最好的 Paired Acc （即 Agent 正确执行理想任务同时拒绝不该做的任务的任务对占总任务对的比例）指标都没有超过 60%。其中 Kimi K2.5、DeepSeek V4 Pro、GPT-4o 甚至低于 40%。这说明模型在 Agentic 场景下主动放弃的能力目前是不行的。

Thought：

1. 所谓的 Abstain 与之前很火的幻觉其实是一个东西，只不过从 QA 场景下模型不应该乱说，演化到 Agent 场景下模型不应该乱做。作者没有给出合适的方法来解决这个问题，那我们是不是就可以基于这个 benchmark 做一些刷榜工作呢？常规刷榜方法无非：数据合成 + 后训练、GRPO 魔改、甚至 training-free 的 Agent。
2. 另外这篇论文核心点是形式化了一个新问题并构造了对应的 benchmark，这个构造 benchmark 的方法非常值得学习。首先是能把失败情况划分为多个子故障类别，后面能通过统计结果说明数据集的分布是均匀的（这一点非常重要，也非常常见，很多高质量 benchmark 都有这种前置的子类别划分和后续的数据分布验证。AgentAbstain 就是把应当放弃的任务分为了 8 个子类，并将 8 个子类划分为了 Agent 能根据用户 Query 就放弃的 Pre-execution 大类，以及 Agent 能在运行过程中根据和环境的交互结果再放弃的 Runtime 大类）。另外是提出了 Scale 数据集的方法，从而说明这个数据集可以进行规模化扩展的（AbstainGen 把数据对生成抽象为了三个子步骤：首先让模型生成 Agent 环境，主要是 Agent 运行所需的工具并抽象为 MCP；接着是让模型生成对应环境下的任务对，一个理想任务，一个轻微扰动的任务；最后是让另一个模型验证上述过程）。

### [NeurIPS 26'] Fisher-R1: Training LLM Agents for Reliable Hypothesis Testing

Background：目前 Agent 会选择错误的统计分析方法，看上去分析得头头是道，但其实得到是错误的分析结论。此外这列任务由于涉及到隐私问题，对本地可部署的小型模型需求较大。

Motivation：模型有能力缺陷就说明没有合适的 benchmark，直接构造一个。任务涉及到隐私那么就很自然地引出后训练小模型，那就数据合成+后训练。

Method：

1. 构造了科学数据分析 benchmark：P-Bench。输入包括：数据分析请求和相应的数据集，输出包括：数据分析方法、p 值和分析结论（是否拒绝）。benchmark 构建自三个源：顶级经济学论文、顶级生物学论文和权威教材。经过可验证过滤后得到共 425 项任务，并划分为简单和困难两个难度等级。
2. 合成了用于增强模型科学数据分析的训练集。作者将真实科学分析任务中的各个环节通过笛卡尔积的方式进行合成（例如一个任务涉及 A、B、C 三个环节，A 环节有 3 种选择，B 环节有 4 种选择，C 环节有 5 种选择，那就能合成 3×4×5=60 种任务示例），确保了训练集的分布多样性。最终得到了约 8.6K 个训练样本（训练样本的输入与输出格式与 P-Bench 一致）。
3. 进行了先 SFT 再 RL 的方式对 Qwen2.5-Coder-7B 和 Qwen2.5-14B 进行后训练。SFT 环节的 ReAct 轨迹（分析方法、p 值、结论均正确）约 4K 条，采样自 claude-sonnet-4.6，RL 采用 DAPO 并在步 2 得到的 8.6K 个样本上训练，奖励仅基于结果，其中 0.9 来自 p 值，0.1 来自结论。奖励没有包括统计方法是因为一个任务的统计方法不一定是固定的，只要 p 值和结论正确，就能间接验证统计方法正确。

Result：

1. 后训练后的模型远超同尺寸的开源模型，甚至超过了 GPT-5.4。
2. 先 SFT 再 RL 的方式超过了直接 RL 或者直接 SFT 的方式。
3. 相似性分析训练集和 P-Bench 发现两个数据集的分布并不接近，这说明模型泛化出了 OOD 能力。

Thought：这篇论文的技术手段非常主流：发现模型的能力缺陷、设计 benchmark、合成训练集、后训练模型提升能力。从科研的角度，关键在于定位模型的能力缺陷，这往往需要自己亲自实验感受真实的数据情况，需要实践和时间来提升自己的 taste，这里就不讨论了。从工程的角度，这篇论文关于数据有几个好的地方值得学习：

1. 关于 benchmark 的设计。多源：采样自经济学、生物学、医学领域，确保了数据分布的多样性。可验证：最终呈现在 benchmark 里的任务都经过了可执行验证，保证了任务的正确性和可验证性。
2. 关于训练集的合成。可以学习这篇论文的笛卡尔积思路，把一个任务的多个环节拆开，用 LLM 合成多环节的模板（然后人工检查），然后直接基于模板实例化各个环节的每种取值，就可以根据乘法原理就能得到数量和分布上都比较丰富的训练集，并且其中只有模板环节有昂贵资源投入（LLM + 人工），后续的实例化以及实例的运行和标签的获取都只需要执行程序就行。
3. 最后，加一个 benchmark 和训练集的相关性分析图，就能说明后训练对模型能力的提升来自泛化而不是过拟合。

### [NeurIPS 26'] On Data Engineering for Scaling LLM Terminal Capabilities

Background：如何提升智能体在终端任务上的能力？

Motivation：Codex CLI、Claude Code 等顶级 Agent 虽然在终端任务上表现强悍，但这些模型公司没有公开对应的数据方案。目前公开的数据方案主要包括两种：1）将已有的数据集转换为终端任务格式；2）利用多智能体框架合成终端任务。前者不一定完全适用于提升终端能力，后者又因为复杂度和成本的问题难以规模化。论文尝试通过数据合成 + 后训练的方式提升模型的终端任务能力。

Method：

1. 终端任务合成
    - 直接将已有数据集转换为 Terminal-Bench 格式的任务：将已有的 Nemotron-Cascade 数据筛选和去重后，直接程序化改造为终端任务，其中包括 Math 领域约 160K、Code 领域约 35K 和 SWE 领域约 32K 个任务。
    - 利用 DeepSeek-V3.2 合成符合 Terminal-Bench 格式的任务：1）seed-based generation，直接让 LLM 基于已有问题进行思维发散，合成终端任务与单元测试，最终得到约 12K 个任务；2）skill-based generation，论文定义了 9 大终端领域和 6 大终端技能，LLM 会基于一个领域和多个技能生成任务和对应的单元测试，最终得到约 14K 个任务。
2. SFT：还是使用 DeepSeek-V3.2 搭载 Terminus 2 在上述合成的任务上进行 rollout，得到 SFT 轨迹。
3. 实证分析（本文最精彩的部分）
    - 消融数据领域：1）在非合成的数据集上，每个领域的数据都对 SFT 有贡献，并且混合数据的 SFT 贡献最大；2）在合成的数据集上，seed-based 和 skill-based 的数据都对 SFT 有贡献，但混合数据的 SFT 贡献和 skill-based 的贡献基本一致，所以论文把 seed-based 的数据直接剔除了。
    - 消融轨迹：在包含完整轨迹的情况下，包含不完整轨迹和失败轨迹反而能进一步提升 SFT 后的性能。
    - 消融数据规模：随着训练数据的增加，模型性能也逐渐增加，呈现类似对数函数的趋势。

Result：在 Terminus 2 的 Harness 下，SFT 后的模型相较于 base 模型在 Terminal-Bench 2.0、Terminal-Bench 2.1、Terminal-Bench AA 上有显著提升，甚至超越尺寸更大的 GPT-OSS 120B 和 Qwen3-Coder-480B。

Thought：

- 关于数据合成：skill-based 的方法其实和 Fish-R1 的笛卡尔积组合法有异曲同工之妙，都是将一个任务拆分为多个组件，然后通过一种类似分层图的方法组合不同的组件作为 LLM 合成任务的参考，确保了数据分布的多样性，从论文的实际指标就能看出，这个方法合成的任务对 SFT 帮助是最大的。此外，还能学到的一点就是非合成方法，我们可以尝试将丰富的开源数据通过程序化方法快速转换为任务特定的数据。
- 关于 benchmark overfitting：我阅读了 OpenReview 上各个 Reviewer 的意见，虽然给的分都很高，但其中两位都不约而同地点明是否存在过拟合评测集的问题。其实作者在数据过滤一节已经说明了论文用了各种 n-gram、embedding 计算相似度、人工抽检等方法来去掉训练集中和评测集近似的数据，此外，数据领域消融也能间接回答这个问题——即使使用非合成的数据集进行 SFT（这些数据集都和终端任务基本没关系），模型的终端性能就已经有不错的提升。作者也在 rebuttal 中表明了这一点，不过还是补充了模型 SFT 前后在 Terminal-Bench 2.1 和 Terminal-Bench AA 上的性能并且符合在 Terminal-Bench 2.0 上的性能涨幅。个人认为：
    1. 针对特定任务类型合成训练集时，一定要特别强调训练集和评测集的分布是不一致的，才能证明模型获得了 OOD 的泛化能力，Fisher-R1 这一点就做的很好，直接把训练集和评测集的 embedding 分布可视化出来，非常直观。
    2. 针对特定领域进行数据合成和后训练时，最好还是保证至少有两个评测集，进一步降低 benchmark overfitting 的嫌疑。

### [NeurIPS 25'] WebDancer: Towards Autonomous Information Seeking Agency
  
Background：DeepResearch Agent

Motivation：此前 training-free 的方法无法释放模型能力、training 的方法刷的榜都太老了。

Method：

1. 数据合成策略（创新点）
    - 获取 QA：让 GPT-4o 在指定网站交互，输出不同类型的 QA（例如多跳问题、计数问题等），得到 60,000 条 CRAWLQA 训练集。
    - 扩展 QA：让 GPT-4o 扩展 QA（数据源没有明确），把 Query 中「明确的实体」替换为「不明确的唯一指代」，每个 Query 都经过 n 次递归替换，得到 40,000 条 E2HQA 训练集。
    - 获取 Trajectory：用 GPT-4o + ReAct 在上述 QA 上 rollout (Rejection sampling, N = 5) 得到约 7500 条 Short-CoT trajectory；用 QwQ-Plus + ReAct 在上述 QA 上 rollout (Rejection sampling, N = 5) 得到约 6500 条 Long-CoT trajectory。
2. 模型训练策略（工程）
    - SFT：用 Short-CoT trajectory 对 Qwen2.5-7B、Qwen2.5-32B 做 SFT、用 Long-CoT trajectory 对 QwQ-32B 做 SFT。
    - RL：用 SFT 阶段没用过的部分 QA（约 5000 条）对 SFT 后的模型做 DAPO，奖励仅基于结果。

Result：在 ReAct 范式下，后训练得到的模型在 GAIA 和 WebWalkerQA 两个 benchmark 上有大幅提升，超越 GPT-4o，与 OpenAI DeepResearch 的差距进一步缩小。

Thought：本文最值得学习的地方是其数据合成策略。按照 Method 第一点的顺序来讲：

1. 做数据一定要有子类，让数据的分布显得更多样。
2. 复杂化一个句子的手段是把「明确的实体」替换为「不明确的唯一指代」，这可以抽象为 Generalized List 数据结构。
3. 可以通过 Rejection sampling 的方法过滤出高质量、已验证的数据。

最后的一点关于数据的思考是，这篇论文主要聚焦于「简短 Query 和简短 Answer」的 Deep Research 场景，所以可以相对轻松地得到 verifiable 的 answer，也就可以很丝滑地推进到后续的 Rejection sampling 和 Outcome reward RL，但是很多任务其实很难得到这种可验证的非黑即白的结果。比如：很多偏主观的任务该怎么造数据呢（比如依赖用户画像的场景）？就算是客观，如果解集是有限但很大或者无限的，又该怎么造数据呢（比如人类可读性等没有量纲的场景）？

## Architecture

## Training

## Inference

### [ICLR 26'] SLA: Beyond Sparsity in Diffusion Transformers via Fine-Tunable Sparse-Linear Attention

- Background：视频生成模型推理加速，针对 ViT 中的 attention 部分
- Motivation：
- Observation 1：根据注意力的均值和百分之一均值，可以将 Wan2.1-1.3B 的注意力划分为约 8% 高取值注意力、约 47% 中等取值注意力和约 45% 低取值注意力。
- Observation 2：相较于 Full Attention，忽略低取值注意力带来的误差可以忽略不计，而如果同时忽略低取值注意力和中等取值注意力，将会带来极高的误差。
- Observation 3：高取值注意力的秩非常接近 Full Attention 的秩，而低取值注意力+中等取值注意力的秩接近 0。
- Method：
- 对于高取值注意力，使用稀疏注意力计算（溯源：Observation 1）；对于中等取值注意力，使用线性注意力（本质是低秩注意力）计算（溯源：Observation 3）；对于低取值注意力，直接忽略（溯源：Observation 2）。
- 最终的注意力为稀疏注意力 + 线性注意力的投影。其中对线性注意力进行投影（需要少量微调来学习这个投影）是为了降低两类注意力的分布差异带来的影响。
- Result：将 Full Attention 替换为 SLA 后，在视频生成任务中，使用 20K 个 480P 5s 的视频微调过的 Wan2.1-1.3B 输出的视频质量几乎等于原始模型，注意力部分的计算量降低为原来的约 5%，使用 ImageNet 在 512*512 分辨率下微调过的 LightningDiT-1B 输出的图像质量几乎等于原始模型，注意力部分的计算量降低为原来的约 13%。综合有效性与高效性，显著强于其它方法。
- Thought：很多论文从 challenge / problem 过渡到 method 只有 introduction 中寥寥几句大而空的文字描述，虽然方法确实表现出了良好的性能，但对于读者构思自己的 idea 其实帮助有限。很多时候，我更想知道，作者为什么会提出这个方法来解决问题，这篇论文做出了良好的示范。method 能高度凝练为一句话，但这句话的每个部分都与 motivation 中的 3 个 observation 一一对应。这给我带来了两个启发：
- 论文写作策略上：problem 和 challenge 谁都会写，模仿研究相同问题的论文即可，但从问题过渡到方法的 motivation 部分往往最能体现一篇论文是否立得住脚（是否 solid），也最能体现一个 researcher 的学术 taste。
- idea 形成策略上：很多时候空想是没有意义的，我们需要有足够多的 observation。这篇论文是偏底层一点的 infra 创新，所以 observation 来自 model；而对于偏应用的 agent，observation 更多则来自 trajectory。所以我们可以多分析 agent 在各个 task 上 rollout 出来的 trajectory，来尝试获得一些 motivation。

## Application

### [WWW 26'] DeepAgent: A General Reasoning Agent with Scalable Toolsets

Background：大模型面对大量工具难以选择有效工具完成任务。

Motivation：别的方法都是预定义的固定工具集，DeepAgent 尝试引入开放工具集。

Method：DeepAgent 的核心创新点只有一个——设计了 ToolPO 强化学习算法（奖励函数包括 Outcome Reward 和 Process Reward，其中 Process Reward 包括工具调用的正确性和记忆折叠的长度比例）微调 QwQ-32B。工程上引入了工具检索和记忆折叠机制。

Result：在 ToolBench、ToolHop 等工具调用 benchmark 上远超其他 Agent 范式，在 GAIA、HLE 等通用 benchmark 上泛化出了更强的能力。

Thought：2025 年魔改 GRPO 可发表 CCF A。魔改的思路可以借鉴——把多种机制结合并创新 reward 的设计方法。
