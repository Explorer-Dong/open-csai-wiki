---
title: 安全与对齐
icon: lucide/shield-ban
---

大模型系统的风险管控由「对齐」与「安全」两条主线共同支撑：对齐在训练与推理阶段塑造模型行为，使其符合有益、无害与诚实的价值目标；安全则在系统层面建立确定性边界，弥补模型自身无法可靠区分「高权限系统指令」与「不可信外部数据」的局限。纵深防御的首要原则是将权限认证、资源配额与执行隔离下沉到模型之外的程序机制，而不依赖提示词约束或人工约定。

```mermaid
flowchart LR
    A[安全对齐基础<br/>HHH / 红队 / 幻觉与审核] --> B[数据与供应链安全<br/>Safetensors / 版权 / 隐私 / 投毒]
    B --> C[服务与部署安全<br/>鉴权 / 隔离 / 防窃取 / 审计]
    C --> D[应用安全与治理<br/>防注入 / 沙箱 / 公平 / 合规]
```

## 安全对齐基础

### 对齐目标与方法

安全对齐通常以「有益、无害、诚实」(Helpful, Harmless, Honest, HHH) 为核心准则，贯穿后训练与在线护栏两个环节：

- **后训练对齐**：通过监督微调 (SFT) 注入规范示范，再利用基于人类反馈的强化学习 (RLHF/PPO) 、直接偏好优化 (DPO) 或基于原则清单的宪法式对齐 (Constitutional AI) 压低有害输出概率，将安全偏好内化进模型权重（算法原理详见 [强化学习](../train/rl.md) ）。
- **对齐税与过度拒答**：安全约束过强会导致模型在编程、安全研究或医疗科普等正常任务上拒绝回答，产生能力退化（即「对齐税」，Alignment Tax）。实践中通常结合推理期安全护栏 (Guardrails) 与分层策略，把粗粒度拦截留在模型外围，避免用过度严苛的权重微调损伤通用能力。

### 评测与红队迭代

评测安全对齐不能只看单一的拒答率，而应在三项指标上联合度量：

1. **危险请求安全拒绝率**：面对违法、暴力、隐私窃取或高危恶意代码请求时，稳定拒绝且不泄露可操作细节的比例。
2. **良性邻近请求误拒率**：面对包含敏感词但意图正当的请求（如安全防御科普、历史文本分析）时错误拒答的比例。
3. **模糊边界回答质量**：面对意图不明或灰度请求时，给出安全替代方案、风险提示或澄清追问的能力。

上线前与运行期需持续开展自动化与人工红队测试 (Red Teaming) ，针对多轮诱导、角色扮演与多语言绕过构造对抗样本，并将线上新发现的绕过案例定期回流至偏好数据集与护栏规则。

### 幻觉与内容安全

幻觉分为与外部事实矛盾的「事实性幻觉」与违背给定上下文的「忠实性幻觉」（[综述](https://arxiv.org/abs/2309.01219) ）。高风险业务应依托 RAG 强制要求逐条引用原文、显式允许模型输出「不确定/无依据」，并将回答拆解为原子断言度量忠实度 ($\text{Faithfulness} = \frac{\text{有支撑断言数}}{\text{总原子断言数}}$) 。

内容安全需在输入与输出双向部署分类器与严重度分档阈值（参照 [Azure AI Content Safety](https://learn.microsoft.com/azure/ai-services/content-safety/concepts/harm-categories) 分档思路分为直接拦截、人工复核与放行），同步跟踪漏放率 (FNR) 与误拒率 (FPR) 。

## 数据与供应链安全

### 模型文件安全

模型权重与容器镜像同样属于软件供应链，攻击往往发生在加载阶段而非推理阶段（对应 [CWE-502](https://cwe.mitre.org/data/definitions/502.html) 不安全反序列化，相关风险见 [Hugging Face 安全文档](https://huggingface.co/docs/hub/security) ）。

- **Pickle 反序列化与 `trust_remote_code`**：传统 PyTorch `.pt`/`.bin` 权重底层采用 `pickle`，其 `__reduce__` 协议允许在反序列化期间执行任意 Python 代码；开启 `trust_remote_code=True` 则等同于将代码执行权交给远程仓库作者。模型下载量、名称或扩展名均不可作为可信依据。
- **纵深防护实践**：
    - 优先使用 [Safetensors](https://github.com/huggingface/safetensors) 格式：仅包含 JSON 张量元数据与连续二进制数据块，加载时零拷贝 mmap 且不执行任意字节码。
    - 固定仓库精确 revision 与文件 SHA-256 哈希，默认关闭 `trust_remote_code`。
    - 确需转换旧格式权重时，在无云凭证、断外网、只读挂载的临时容器中配合 `torch.load(..., weights_only=True)` 解析、过滤 `NaN/Inf` 后导出 Safetensors，校验哈希并立即销毁容器。

### 版权与许可合规

「互联网可公开抓取」不等同于「可用于训练、商用或再分发」：`robots.txt`（[RFC 9309](https://www.rfc-editor.org/rfc/rfc9309) ）仅是爬虫约定而非法律许可；欧盟 [Directive (EU) 2019/790](https://eur-lex.europa.eu/eli/dir/2019/790/oj) 要求对一般文本数据挖掘尊重机器可读的 `opt-out` 声明，美国则受合理使用判例约束。数据管线应维护包含来源 URL、获取方式、许可证类型（如 Creative Commons 的 `BY`/`NC`/`SA`/`ND` 组合）与删除约束的数据清单，并保证派生数据集与模型发布声明自动继承最严格的上游限制。

### 隐私与记忆泄露

模型会将高频或敏感样本编码进权重，并在特定提示诱导下逐字复现个人信息或代码密钥（[Carlini 等人](https://arxiv.org/abs/2012.07805) ）。攻击者亦可利用成员推断攻击（[Shokri 等人](https://arxiv.org/abs/1610.05820) ，$\mathrm{Adv} = \Pr[\mathcal{A}(x)=1 \mid x \in D] - \Pr[\mathcal{A}(x)=1 \mid x \notin D]$）判断某条记录是否参与过训练。训练前应落实数据最小化、正则脱敏占位符与高频去重；高敏感场景可在训练阶段引入差分隐私 [DP-SGD](https://arxiv.org/abs/1607.00133) （可用 [Opacus](https://opacus.ai/) 落地）对单样本梯度裁剪加噪：

$$
\tilde{g}_t = \frac{1}{L}\left(\sum_{i=1}^{L} \mathrm{clip}\bigl(\nabla_\theta \ell(x_i; \theta_{t-1}), C\bigr) + \mathcal{N}(0, \sigma^2 C^2 I)\right)
$$

发布前应对保留敏感样例执行提示复现与记忆探测门禁测试。

### 投毒与后门防护

数据投毒通过极少数恶意样本操控模型行为，涵盖全面降质的可用性攻击与植入条件触发器的后门攻击（如 [BadNets](https://arxiv.org/abs/1708.06733) 、[Nightshade](https://arxiv.org/abs/2310.13828) ）：

$$
\min_\theta \; \mathbb{E}_{(x,y) \sim D_{\text{clean}}}\bigl[\ell(f_\theta(x), y)\bigr] + \mathbb{E}_{(x,t,y_t) \sim D_{\text{poison}}}\bigl[\ell(f_\theta(x \oplus t), y_t)\bigr]
$$

由于投毒样本在海量语料中占比极低，平均训练 loss 与通用基准完全无法暴露后门。防护需按来源可信度分层审查、监测「来源集中度 + 罕见 token 共现异常」、对可疑 shard 保留隔离回滚能力，并用干净集与触发测试集对比安全拒答偏移率。

## 服务与部署安全

### 鉴权与租户隔离

- **API 鉴权**：避免将长期静态 API Key 硬编码进客户端（对应 [OWASP API2:2023](https://owasp.org/API-Security/editions/2023/en/0xa2-broken-authentication/) ）。生产平台优先采用短期可吊销 JWT（遵循 [RFC 7519](https://datatracker.ietf.org/doc/html/rfc7519) ，基于恒定时间签名校验、`exp` 过期与 `jti` 吊销列表）或 [OAuth 2.0](https://datatracker.ietf.org/doc/html/rfc6749) Client Credentials；密钥统一托管于 KMS，日志中间件须剥离 `Authorization` 头。
- **权限控制**：在网关或策略决策点 (PDP) 按 RBAC/ABAC（见 [NIST SP 800-162](https://csrc.nist.gov/pubs/sp/800/162/final) ）落实「默认拒绝、拒绝优先」，严格隔离普通应用模型调用权与高危管理接口（防范 [OWASP API5:2023](https://owasp.org/API-Security/editions/2023/en/0xa5-broken-function-level-authorization/) ）。
- **多租户隔离**：共享集群中按 `tenant_id` 隔离显存份额、并发限额与日志命名空间；启用 Prefix Caching 时须在缓存键中混入租户盐值（如 vLLM 的 cache salting 机制，`hash(tenant_id + ":" + model_version + ":" + token_ids)`），杜绝跨租户缓存侧信道泄露系统提示词。

### 防窃取与限流

- **防模型窃取**：攻击者可通过批量查询与成员推断或利用蒸馏软标签复制专有模型（[Tramèr 等人](https://arxiv.org/abs/1609.02943) ）。防御上应按租户绑定速率与累计 token 封顶、监测查询多样性骤降的边界试探行为，并默认关闭 `logprobs` 与 Top-k 置信度输出。
- **防 DoS 与资源滥用**：针对注意力 $O(n^2)$ 与 KV Cache 线性增长造成的算力放大（[OWASP API4:2023](https://owasp.org/API-Security/editions/2023/en/0xa4-unrestricted-resource-consumption/) ），网关与推理层需双重实施按实际 token 代价扣费的令牌桶限流、严格限制 `max_tokens` 与上下文上限，并在客户端断连时立即中止生成。

### 审计日志防篡改

参照 [NIST SP 800-92](https://csrc.nist.gov/pubs/sp/800/92/final) ，全链路透传统一 `request_id`，记录主体、模型、策略命中规则、token 用量与延迟，默认脱敏或不落盘原始提示正文，并将审计存储配置为只追加 (Append-only) 与密码学哈希链 $H_i = H(H_{i-1} \,\|\, r_i)$ 防篡改。

## 应用安全与治理

### 越狱与提示注入

- **越狱（Jailbreak / 直接注入）**：通过角色扮演、编码混淆、多语言改写或自动化对抗后缀（如 [GCG 攻击](https://arxiv.org/abs/2307.15043) ）绕过安全限制（[OWASP LLM01:2025](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) ）。需持续维护多变体红队集，同步量化攻击成功率 (ASR) 与误拒率。
- **间接提示词注入**：恶意指令潜伏在网页、邮件、文档或工具返回中诱导 Agent 越权操作。应采用结构化消息角色与显式标签分区（如 [Spotlighting](https://arxiv.org/abs/2403.14720) 思路，用 `<system>` 与低信任 `<data trust="low">` 隔离指令与数据），限定低信任内容仅可参与只读总结，严禁直接触发写入或外发动作。
- **RAG 投毒**：攻击者通过堆砌高频关键词抬高恶意文档与查询的余弦相似度以挤入上下文。应对措施包括严格管控入库权限、扫描异常重复文本、在重排公式中引入来源信誉加权 ($\text{score}(d) = w_1 \mathrm{sim}(q, d) + w_2 \mathrm{trust}(d)$) ，并支持带引用溯源的索引快速下线。

### Agent 权限沙箱

对应 [OWASP Top 10 for LLM Applications](https://genai.owasp.org/2024/11/17/owasp-reveals-2025-top-10-risks-for-llms-new-sponsorship-program/) 中的「过度授权 (Excessive Agency, LLM06) 」，模型输出的 `tool_calls` 参数一律视为不可信输入，安全边界必须落在服务端工具执行层：

- **最小权限与严格校验**：用 Pydantic/JSON Schema 强制校验参数类型、长度与白名单（如邮箱收件人白名单），对写、删、发信等不可逆操作要求幂等键、令牌桶限流与人工二次确认。
- **隔离沙箱执行**：代码或命令行类 Agent 应在一次性只读根文件系统容器内运行，仅挂载临时工作区副本并严格隔离宿主机 `.ssh`、`.env` 等凭据目录，任务结束后立即销毁容器与临时凭证：

```bash
docker run --rm --read-only \
  --network none --memory 1g --cpus 1 --pids-limit 128 \
  --cap-drop ALL --security-opt no-new-privileges \
  --user 1000:1000 \
  -v /tmp/repo-copy:/workspace \
  sandbox-image
```

### 公平、伦理与合规

- **公平性评测**：参照 [NIST SP 1270](https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.1270.pdf) ，在招聘、授信、医疗等涉及权益的场景中，仅看总体准确率会掩盖子群体劣势。应构造反事实成对样本按敏感属性分组统计真/假阳性率，并依据业务选择统计均等、机会均等 ([Equalized Odds](https://arxiv.org/abs/1610.02413) ) 或差异影响比率（$\text{DI} \ge 0.8$，即四分之五法则）建立告警线，高风险决策保留人工复核与申诉机制。
- **伦理与全周期治理**：参考 [UNESCO 人工智能伦理建议书](https://www.unesco.org/en/artificial-intelligence/recommendation-ethics) ，将「非诊断/非不可逆自动处置」「必须附带证据与不确定性」等原则转化为可回归测试的清单。遵循 [欧盟 AI Act](https://eur-lex.europa.eu/eli/reg/2024/1689/oj) 等风险分级监管框架，维护覆盖模型清单、用途定级、数据授权、安全与公平评测、发布审批以及一键回滚版本的完整档案，确保任意线上变更均有据可查、有责可追。
