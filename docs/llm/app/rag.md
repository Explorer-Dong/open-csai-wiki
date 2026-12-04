---
title: RAG
---

检索增强生成 (Retrieval-Augmented Generation, RAG) 在模型生成前先从外部知识库召回相关证据，把动态更新的知识与数据访问权限保留在应用侧管理，从而有效缓解参数知识的时效滞后与事实幻觉（[原始论文](https://arxiv.org/abs/2005.11401) ）。一套完整 RAG 系统由离线索引构建与在线检索生成两条链路组成：

```mermaid
flowchart LR
    subgraph 离线索引
        A1[原始文档] --> A2[解析与 Chunking]
        A2 --> A3[Embedding 向量化]
        A3 --> A4[写入向量 / 关键词 / 图索引]
    end
    subgraph 在线检索生成
        B1[用户提问] --> B2[权限过滤与查询改写]
        B2 --> B3[双路召回：向量 + BM25]
        B3 --> B4[Reranker 精排与证据组装]
        B4 --> B5[带引用生成或拒答]
    end
    A4 -. 提供索引服务 .-> B3
```

## 文档切分与 Embedding

### Chunking

Chunking 决定检索的最小粒度，直接影响召回完整度。切分太碎会截断关键限定条件（如将「退款 7 天」与「特定品类除外」拆到不同块中），切分太大则会稀释语义并挤占上下文窗口。工程上应优先沿标题层级、段落、代码块或表格等自然语义边界进行递归切分，使表格与其前后说明保留在同一块内，并为每个块附加文档 ID、父级标题路径、版本号、时间戳与权限标签元数据。相邻块之间可按句子保留适度重叠 (`chunk_overlap`)。

```python
from langchain_text_splitters import RecursiveCharacterTextSplitter

splitter = RecursiveCharacterTextSplitter(
    chunk_size=500,
    chunk_overlap=50,
    separators=["\n\n", "\n", "。", " ", ""],
)
chunks = splitter.split_text(document)
```

### Embedding 一致性

查询与文档必须由完全相同的双编码器 (Bi-Encoder) 模型（常见如 [BGE](https://huggingface.co/BAAI/bge-large-zh-v1.5) 、[E5](https://huggingface.co/intfloat/e5-large-v2) 系列，选型可参考 [MTEB](https://arxiv.org/abs/2210.07316) 对应语言子榜）及相同的预处理（包括特定模型要求的前缀如 `query:`）与归一化策略编码至同一向量空间。归一化 ($\|q\| = \|d\| = 1$) 后，余弦相似度 $\cos(q, d) = \frac{q \cdot d}{\|q\|\,\|d\|}$ 与内积 $q \cdot d$ 等价；建索引与线上查询的度量口径必须严格一致。每当更换 Embedding 模型或修改切分策略时，必须对全量文档重建新索引并灰度对比测试，不可新旧向量混查。

## 向量检索与混合检索

### Vector Search

大规模向量库采用近似最近邻 (ANN) 索引（如 [Faiss](https://github.com/facebookresearch/faiss) 中的聚类倒排 `IVF` 或多层图 [HNSW](https://arxiv.org/abs/1603.09320) ）平衡召回精度与查询延迟。在多租户与版本共存系统中，**元数据权限与版本过滤必须先于或伴随 ANN 检索执行**，切勿先全库召回 Top-k 再硬过滤——后者不仅可能在过滤后导致结果数量不足，一旦过滤逻辑失误还会造成跨租户越权数据泄漏。

### Hybrid Search

向量检索擅长语义同义改写，但对精确错误码（如 `E1001`）、产品型号或生僻专有名词敏感度不足；关键词检索 (BM25) 则刚好相反。混合检索并行执行两路召回并融合排序：

$$
\text{score}_{\text{BM25}}(D, Q) = \sum_{i=1}^{n} \text{IDF}(q_i) \cdot \frac{f(q_i, D) \cdot (k_1 + 1)}{f(q_i, D) + k_1\left(1 - b + b \frac{|D|}{\text{avgdl}}\right)}
$$

由于向量相似度与 BM25 分数量纲完全不同，直接相加难以校准。工程上广泛采用仅依赖各路排名的倒数排名融合 (Reciprocal Rank Fusion, RRF) 作为默认融合基线（常取平滑常数 $k = 60$，见 [Cormack 等人](https://dl.acm.org/doi/10.1145/1571941.1572114) ）：

$$
\text{RRF}(d) = \sum_{r \in R} \frac{1}{k + \text{rank}_r(d)}
$$

评估融合策略时，应将「精确编号类查询」与「语义理解类查询」分开统计 `Recall@k`，避免总体均值掩盖某一路的退化。

## 重排序与 Graph RAG

### Reranker 精排

双编码器分别编码查询与文档，难以捕捉版本号、精细限定词等跨文本细粒度交互。工程上常采用「双编码器/混合广泛召回（如 Top-20~50）-> 交叉编码器 (Cross-Encoder) 精排 -> 截取 Top-5 送入模型」的两段式级联（常见实现如 [BGE Reranker](https://huggingface.co/BAAI/bge-reranker-v2-m3) ）。交叉编码器将查询与候选拼接送入模型做全层交互打分，精度显著更高但无法预计算文档向量，因此需根据验证集与延迟预算控制送入重排的候选数量。

### Graph RAG

当问题需要跨越多个文档串联多跳实体关系（如「某产品 -> 适用地区 -> 监管条款」）或做全库主题聚合时，纯段落召回往往难以凑齐完整推理链。[GraphRAG](https://arxiv.org/abs/2404.16130) 从文本块抽取三元组（实体、关系、实体）构建知识图谱，并借助 Leiden 等社区检测算法生成高层社区摘要，分别支持局部邻居展开 (Local Search) 与全局社区聚合 (Global Search)。

图谱构建与增量维护成本较高，落地时应强制每条边记录原文出处与时间戳——图只是派生索引，原文才是事实基准，一旦原文修订而图未同步，应自动降级至纯文本检索以防依据过期关系给出错误结论。

## 评测与安全边界

RAG 评测必须将检索环节与生成环节解耦诊断，防止生成流畅度掩盖召回失败：

- **检索侧指标**：统计 `Recall@k`、MRR、nDCG、权限过滤准确率以及关系路径覆盖率（针对 Graph RAG）。
- **生成侧指标**：检验回答对证据的忠实度、引用链接可核验性以及证据不足时的诚实拒答率。
- **安全防线**：知识库文档属于不可信外部数据，需防范文档投毒与间接提示词注入；入库前校验来源与版本，在线阶段使用独立角色或标签隔离检索证据与系统指令，并在输出前校验引用存在性（安全细节见 [安全与治理](../others/security.md) ）。
