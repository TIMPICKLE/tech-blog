# 用 Claude 构建知识图谱：从非结构化文本到多跳图谱问答（Knowledge graph construction with Claude）

- **原文标题**：Knowledge graph construction with Claude
- **原文链接**：[https://platform.claude.com/cookbook/capabilities-knowledge-graph-guide](https://platform.claude.com/cookbook/capabilities-knowledge-graph-guide)
- **原始 Notebook**：[anthropics/claude-cookbooks · `capabilities/knowledge_graph/guide.ipynb`](https://github.com/anthropics/claude-cookbooks/blob/main/capabilities/knowledge_graph/guide.ipynb)
- **发布时间**：2026 年 3 月 23 日
- **作者与团队**：Anthropic (`@Anthropic`) · Anthropic Claude Cookbook
- **主题标签**：RAG & Retrieval · Tools · Knowledge Graph · Structured Outputs · Entity Resolution · 译文+解读

![Knowledge graph construction with Claude 原文封面](../assets/2026-12-22-knowledge-graph-construction/cover.png)

> 💡 **阅读说明**：本文为 Anthropic 官方 Cookbook 的中文学习笔记版译文。
> - **原图完整保留**：文中完整保留了原文封面图以及第 6 节由 NetworkX + Matplotlib 渲染的《阿波罗计划知识图谱》原始可视化结果图（分别存放在 `assets/2026-12-22-knowledge-graph-construction/` 下）。
> - **增补内容**：在不改动原文代码与原始运行输出的前提下，补充了 2 张 Mermaid 架构/路径图、原图与示意图的「图例解读」，以及面向工程落地的「引用注释 / 工程笔记」（包括双模型成本分工、跨类型同名实体覆盖细节、子图序列化边界与规模化落地要点）。

## 导读速览

- **为什么 RAG 不够用**：当问题需要跨越多个文档做**多跳推理**（例如“谁和参与过 X 项目的人共事过？”“哪些供应商与这次事故有关？”），单篇文档里并没有现成答案，常规向量 RAG 也难以自动把分散在不同文本里的事实串成链路。知识图谱把**实体**变成节点、把**带类型的关系**变成有向边，让多跳推理转化为确定的图遍历。
- **核心架构**：用 **Haiku**（`claude-haiku-5-5`）配合 `client.messages.parse()` 结构化输出跑高频的实体与三元组抽取；用 **Sonnet**（`claude-sonnet-5-5`）处理需要跨文档权衡语义的**实体消歧（Entity Resolution）**、**核心节点画像综合（Entity Summarization）**与**子图多跳问答**。
- **工程闭环**：全流程在内存中用 `NetworkX` 跑通、零外部数据库依赖，但数据结构可直接平滑迁移到 Neo4j、Amazon Neptune 或三张 Postgres 关系表；文末还给出了针对黄金标注集（Gold Set）计算 Precision / Recall / F1 的评测框架。

### 本篇学习目标

读完这篇笔记，你将能够：

1. 使用**结构化输出（Structured Outputs）**零训练数据地从任意文本中抽取带类型实体和“主语–谓语–宾语”三元组；
2. 利用 **Claude 驱动的实体消歧**将不同表述归并到规范节点，替代脆弱的字符串相似度规则；
3. 在内存中装配并查询知识图谱，通过**序列化子图**让 Claude 完成带边级溯源的多跳问答；
4. 对照黄金标注集用 **Precision / Recall / F1** 量化抽取质量，并理解 Haiku 与 Sonnet 之间的成本/质量权衡。

```mermaid
flowchart LR
    D["非结构化语料<br/>(6 篇阿波罗计划 Wiki 摘要)"] --> EX["1. 实体与关系抽取<br/>Haiku · client.messages.parse()<br/>→ 40 原始实体, 44 原始关系"]
    EX --> ER["2. 实体消歧聚类<br/>Sonnet · 按实体类型分组<br/>→ 23 唯一名称归并为 21 规范节点"]
    ER --> GR["3. 图谱装配<br/>NetworkX MultiDiGraph<br/>→ 21 节点, 44 有向边, 1 连通分量"]
    GR --> SUM["4. Hub 节点画像综合<br/>Sonnet · 汇总跨文档摘录+邻域边<br/>→ Top-3 核心节点结构化档案"]
    GR --> QA["5. 2-Hop 子图多跳问答<br/>Sonnet · 仅凭图谱边作答并引用边"]
    ER -.-> EV["6. Gold Set 质量评测<br/>Precision / Recall / F1 反馈闭环"]
```

> **图例解读（图 1 · 知识图谱端到端构建流水线与双模型分工）**
> - **实线主链路**展示了从原始文本到可问答知识图谱的五个阶段。
> - **双模型分工原则**：阶段 1（高频、Schema 强约束）交给速度快、单价低的 **Haiku**；阶段 2、4、5（跨文档证据融合与推理）交给理解力更强的 **Sonnet**。
> - **虚线闭环**（阶段 6）负责把“改 Prompt → 重跑抽取 → 看 F1 变化”变成可量化的工程迭代，而不是凭感觉调参。

## 1. 前置条件与环境初始化

### 前置要求

- Python 3.11+
- Anthropic API Key（可在 [Anthropic Console](https://console.anthropic.com) 获取）
- 对图论基本概念（节点、边、遍历）有基础了解

### 安装依赖与初始化客户端

```python
%%capture
%pip install anthropic requests networkx matplotlib python-dotenv pydantic
```

```python
import json
from collections import defaultdict
from pathlib import Path
from typing import Literal
from urllib.parse import quote

import anthropic
import matplotlib.pyplot as plt
import networkx as nx
import requests
from dotenv import load_dotenv
from pydantic import BaseModel

load_dotenv()
client = anthropic.Anthropic()

EXTRACTION_MODEL = "claude-haiku-5-5"
SYNTHESIS_MODEL = "claude-sonnet-5-5"
```

原文采用双模型策略：**Haiku** 负责高吞吐、Schema 强约束的抽取任务（速度与成本优先）；**Sonnet** 负责实体消歧与摘要综合（需要跨文档权衡冲突或隐含证据）。

## 2. 构建测试语料（Building a corpus）

为了让实体消歧真正“有活可干”，我们需要一组反复提到重叠实体的文档。阿波罗计划（Apollo program）是理想的测试集：6 篇简短的维基百科摘要都会提到 NASA、月球、几位宇航员和运载火箭，但不同文章对同一实体的叫法略有差异。

为了控制 Token 成本，这里调用 Wikipedia REST API 拉取摘要而非全文。生产流水线中只需要先对长文档分块（chunking），后续抽取逻辑完全一致。

```python
ARTICLE_TITLES = [
    "Apollo program",
    "Apollo 11",
    "Neil Armstrong",
    "Saturn V",
    "Buzz Aldrin",
    "Kennedy Space Center",
]

WIKI_API = "https://en.wikipedia.org/api/rest_v1/page/summary/"
HEADERS = {"User-Agent": "claude-cookbooks/1.0 (https://github.com/anthropics/claude-cookbooks)"}


def fetch_summary(title: str) -> str:
    slug = quote(title.replace(" ", "_"), safe="")
    r = requests.get(WIKI_API + slug, headers=HEADERS, timeout=10)
    r.raise_for_status()
    return r.json()["extract"]


documents = []
for i, title in enumerate(ARTICLE_TITLES):
    try:
        documents.append({"id": i, "title": title, "text": fetch_summary(title)})
    except requests.RequestException as e:
        print(f"Skipping {title}: {e}")

if not documents:
    raise RuntimeError("No documents loaded — check network and Wikipedia API availability")
print(f"Loaded {len(documents)} documents\n")
print(f"Sample — {documents[0]['title']}:\n{documents[0]['text'][:300]}...")
```

**原始输出**：

```text
Loaded 6 documents

Sample — Apollo program:
The Apollo program, also known as Project Apollo, was the United States human spaceflight program led by NASA, which landed the first humans on the Moon in 1969. The Apollo program was conceived in 1960 in the Dwight D. Eisenhower presidency during Project Mercury and executed after Project Gemini. ...
```

## 3. 实体与关系抽取（Entity and relation extraction）

传统 NLP 流水线通常拆成两步：先做命名实体识别（NER）给文本片段打标签（PERSON、ORG、LOC），再做关系抽取（RE）对实体对分类。两步传统上都需要针对具体业务领域准备大量标注训练数据。

这里直接把两步合并为**每篇文档一次 Claude 调用**。关键在于**结构化输出（Structured Outputs）**：用 Pydantic 模型定义输出结构并传给 `client.messages.parse()`，返回的直接是经过 Schema 严格校验的强类型 Python 对象——不再需要写正则提取、处理 JSON 解析异常或堆砌防御性的 `isinstance` 检查。

```python
EntityType = Literal["PERSON", "ORGANIZATION", "LOCATION", "EVENT", "ARTIFACT"]
ENTITY_TYPES = ["PERSON", "ORGANIZATION", "LOCATION", "EVENT", "ARTIFACT"]


class Entity(BaseModel):
    name: str
    type: EntityType
    description: str


class Relation(BaseModel):
    source: str
    predicate: str
    target: str


class ExtractedGraph(BaseModel):
    entities: list[Entity]
    relations: list[Relation]


EXTRACTION_PROMPT = """Extract a knowledge graph from the document below.

<document>
{text}
</document>

Guidelines:
- Extract only entities that are central to what this document is about — skip incidental mentions.
- For each entity, write a one-sentence description grounded in this document. These descriptions are used later to disambiguate entities with similar names.
- Predicates should be short verb phrases ("commanded", "launched from", "part of").
- Every relation must connect two entities you extracted."""


def extract(text: str) -> ExtractedGraph:
    response = client.messages.parse(
        model=EXTRACTION_MODEL,
        max_tokens=4096,
        messages=[{"role": "user", "content": EXTRACTION_PROMPT.format(text=text)}],
        output_format=ExtractedGraph,
    )
    return response.parsed_output
```

对 6 篇文档批量执行抽取：

```python
raw_entities = []
raw_relations = []

for doc in documents:
    try:
        result = extract(doc["text"])
    except anthropic.APIError as e:
        print(f"Skipping {doc['title']}: {e}")
        continue
    for ent in result.entities:
        raw_entities.append({**ent.model_dump(), "source_doc": doc["title"]})
    for rel in result.relations:
        raw_relations.append({**rel.model_dump(), "source_doc": doc["title"]})
    print(
        f"{doc['title']:<25} {len(result.entities):>3} entities  {len(result.relations):>3} relations"
    )

print(f"\nTotal: {len(raw_entities)} raw entities, {len(raw_relations)} raw relations")
```

**原始输出**：

```text
Apollo program              7 entities    6 relations
Apollo 11                   7 entities    6 relations
Neil Armstrong              3 entities    3 relations
Saturn V                    6 entities    6 relations
Buzz Aldrin                 8 entities   10 relations
Kennedy Space Center        9 entities   13 relations

Total: 40 raw entities, 44 raw relations
```

按类型查看抽取出的原始实体名称，可以看到同一个现实世界实体在不同文档里以不同表面形式出现：

```python
by_type = defaultdict(list)
for e in raw_entities:
    by_type[e["type"]].append(e["name"])

for etype, names in sorted(by_type.items()):
    print(f"{etype} ({len(names)}):")
    for name in sorted(set(names)):
        print(f"  {name}")
    print()
```

**原始输出**：

```text
ARTIFACT (3):
  Lunar Module Eagle
  Saturn V
  Skylab

EVENT (13):
  Apollo
  Apollo 11
  Apollo program
  Artemis
  Gemini 12
  Project Gemini
  Project Mercury
  Skylab
  Space Shuttle

LOCATION (9):
  Cape Canaveral Space Force Station
  Kennedy Space Center Launch Complex 39
  Merritt Island
  Moon

ORGANIZATION (6):
  John F. Kennedy Space Center
  NASA

PERSON (9):
  Buzz Aldrin
  Dwight D. Eisenhower
  Edwin Aldrin
  John F. Kennedy
  Michael Collins
  Neil Armstrong
```

> **引用注释（抽取阶段的“描述字段”与隐蔽的跨类型同名现象）**
> 1. **为什么强迫抽取时写一句 `description`？** 这句话不是多余装饰，而是给下一步实体消歧准备的**语境锚点**——只看名字很难判断两个“Armstrong”是不是同一个人，但带上文档内的一句话描述就能轻松区分。
> 2. **留心原始输出里的 `Skylab`**：它同时出现在 `ARTIFACT` 和 `EVENT` 两个分类里！因为不同文档对天空实验室的语境不同（一处当空间站“器物”，一处当“任务/计划”）。记住这个细节，下一节我们会看到它如何影响合并逻辑。

## 4. 实体消歧（Entity resolution）

原始抽取里充斥着指代同一对象的不同叫法，例如 `"Apollo"` 与 `"Apollo program"`、`"Edwin Aldrin"` 与 `"Buzz Aldrin"`。如果直接建图，同一个概念会被拆成彼此孤立的碎片节点。

传统做法依赖字符串相似度（编辑距离、词元 Jaccard）加分块规则。这对拼写误差有效，但在 `"Edwin Aldrin"` vs. `"Buzz Aldrin"` 面前完全失效——两者姓氏之外的名字字符几乎没有重合，却指向同一个人。

原文的解法是让 **Sonnet** 按实体类型聚类，并把上一步抽出来的一句话描述一并送入作为消歧依据（例如 `"Armstrong — first person to walk on the Moon"` 和 `"Armstrong — jazz trumpeter"` 虽然同名，但不会被错误合并）。

```python
class Cluster(BaseModel):
    canonical: str
    aliases: list[str]


class ResolvedClusters(BaseModel):
    clusters: list[Cluster]


RESOLVE_PROMPT = """Below are {entity_type} entities extracted from several documents. Some are different surface forms of the same real-world entity.

<entities>
{entity_list}
</entities>

Cluster them. Each input name must appear in exactly one cluster's aliases list. Entities that are genuinely distinct get their own single-element cluster. Use the descriptions to avoid merging entities that merely share a name. The canonical name should be the most complete, unambiguous form."""


def resolve(entity_type: str, entities: list[dict]) -> list[Cluster]:
    unique = {}
    for e in entities:
        unique.setdefault(e["name"], e["description"])
    entity_list = "\n".join(f"- {name}: {desc}" for name, desc in unique.items())

    response = client.messages.parse(
        model=SYNTHESIS_MODEL,
        max_tokens=4096,
        messages=[
            {
                "role": "user",
                "content": RESOLVE_PROMPT.format(entity_type=entity_type, entity_list=entity_list),
            }
        ],
        output_format=ResolvedClusters,
    )
    return response.parsed_output.clusters
```

原文特别提醒了实体消歧的**两种典型失效模式**：

1. **漏掉节点（Omission）**：如果模型在返回的聚类列表里漏掉了某个原始名称，该名称在 `alias_to_canonical` 中没有映射，后续建图时会静默丢失。生产级消歧器应当为所有未匹配名称兜底生成单元素聚类；
2. **过度合并（Over-merging）**：例如把具体任务 `"Gemini 12"` 误并入更宽泛的 `"Project Gemini"`（因为两者描述高度重叠）。前者丢节点，后者丢粒度精度，都值得抽检。

```python
alias_to_canonical = {}
canonical_info = {}

for etype in ENTITY_TYPES:
    entities_of_type = [e for e in raw_entities if e["type"] == etype]
    if not entities_of_type:
        continue
    try:
        clusters = resolve(etype, entities_of_type)
    except anthropic.APIError as e:
        print(f"Resolve failed for {etype}: {e}; treating each name as its own cluster")
        clusters = [
            Cluster(canonical=n, aliases=[n]) for n in {x["name"] for x in entities_of_type}
        ]
    for cluster in clusters:
        canonical_info[cluster.canonical] = {"type": etype, "aliases": cluster.aliases}
        for alias in cluster.aliases:
            alias_to_canonical[alias] = cluster.canonical

before = len({e["name"] for e in raw_entities})
after = len(canonical_info)
print(f"Entity resolution: {before} unique names → {after} canonical entities\n")

for canonical, info in sorted(canonical_info.items()):
    aliases = [a for a in info["aliases"] if a != canonical]
    alias_str = f"  (also: {', '.join(aliases)})" if aliases else ""
    print(f"{info['type']:<14} {canonical}{alias_str}")
```

**原始输出**：

```text
Entity resolution: 23 unique names → 21 canonical entities

EVENT          Apollo 11
EVENT          Apollo program  (also: Apollo)
EVENT          Artemis
PERSON         Buzz Aldrin  (also: Edwin Aldrin)
LOCATION       Cape Canaveral Space Force Station
PERSON         Dwight D. Eisenhower
EVENT          Gemini 12
PERSON         John F. Kennedy
ORGANIZATION   John F. Kennedy Space Center
LOCATION       Kennedy Space Center Launch Complex 39
ARTIFACT       Lunar Module Eagle
LOCATION       Merritt Island
PERSON         Michael Collins
LOCATION       Moon
ORGANIZATION   NASA
PERSON         Neil Armstrong
EVENT          Project Gemini
EVENT          Project Mercury
ARTIFACT       Saturn V
ARTIFACT       Skylab
EVENT          Space Shuttle
```

> **引用注释（回看 `Skylab` 的跨类型覆盖细节）**
> 上面的代码按 `ENTITY_TYPES = ["PERSON", "ORGANIZATION", "LOCATION", "EVENT", "ARTIFACT"]` 的顺序遍历，并直接以字符串 `cluster.canonical` 作为字典键写入 `canonical_info`。
> 因为 `Skylab` 先在 `EVENT` 里被写成 `canonical_info["Skylab"] = {"type": "EVENT", ...}`，紧接着又在 `ARTIFACT` 里被覆盖成了 `ARTIFACT`！在本次实验里这刚好顺手把两个 `Skylab` 合并成了一个节点（`23 unique names → 21 canonical entities`），但在严肃生产系统里，**键名应当包含类型或引入专门的跨类型裁决步骤**，否则不同语义的同名实体（例如同名的公司与地名）会被后遍历的类型静默覆盖。

## 5. 装配图谱与可视化（Assembling the graph）

有了干净的别名映射表后，我们把所有关系的起止点重写为规范名称，装入 `NetworkX` 的 `MultiDiGraph`。选用 **`MultiDiGraph`（多重有向图）** 有两个硬原因：

- **多重边（Multi）**：两个实体之间可能同时存在多条不同谓语的关系（例如 `"launched from"` 和 `"operated by"`）；
- **有向性（Di）**：方向决定语义（`"Armstrong commanded Apollo 11"` 和 `"Apollo 11 commanded Armstrong"` 完全不同）。

```python
G = nx.MultiDiGraph()

for e in raw_entities:
    canonical = alias_to_canonical.get(e["name"])
    if canonical is None:
        continue
    if canonical not in G:
        G.add_node(
            canonical,
            type=canonical_info[canonical]["type"],
            description=e["description"],
            source_docs=[],
            mentions=0,
        )
    G.nodes[canonical]["source_docs"].append(e["source_doc"])
    G.nodes[canonical]["mentions"] += 1

for r in raw_relations:
    src = alias_to_canonical.get(r["source"])
    tgt = alias_to_canonical.get(r["target"])
    if src and tgt and src != tgt:
        G.add_edge(src, tgt, predicate=r["predicate"], source_doc=r["source_doc"])

for n in G.nodes:
    G.nodes[n]["source_docs"] = sorted(set(G.nodes[n]["source_docs"]))

print(f"Graph: {G.number_of_nodes()} nodes, {G.number_of_edges()} edges")
print(f"Connected components: {nx.number_weakly_connected_components(G)}")
print("\nMost connected entities:")
for node, deg in sorted(G.degree(), key=lambda x: -x[1])[:5]:
    print(f"  {node:<35} degree {deg:>2}  ({G.nodes[node]['type']})")
```

**原始输出**：

```text
Graph: 21 nodes, 44 edges
Connected components: 1

Most connected entities:
  Apollo 11                           degree 12  (EVENT)
  Apollo program                      degree 11  (EVENT)
  John F. Kennedy Space Center        degree  9  (ORGANIZATION)
  Moon                                degree  7  (LOCATION)
  NASA                                degree  6  (ORGANIZATION)
```

接下来用 Matplotlib 绘制整张知识图谱：

```python
COLOR = {
    "PERSON": "#4e79a7",
    "ORGANIZATION": "#f28e2c",
    "LOCATION": "#76b7b2",
    "EVENT": "#e15759",
    "ARTIFACT": "#af7aa1",
}

plt.figure(figsize=(14, 10))
pos = nx.spring_layout(G, k=1.5, seed=42)
node_colors = [COLOR[G.nodes[n]["type"]] for n in G.nodes]
node_sizes = [300 + 200 * G.degree(n) for n in G.nodes]

nx.draw_networkx_nodes(G, pos, node_color=node_colors, node_size=node_sizes, alpha=0.9)
nx.draw_networkx_labels(G, pos, font_size=8)
nx.draw_networkx_edges(G, pos, alpha=0.3, arrows=True, arrowsize=10)

handles = [
    plt.Line2D([0], [0], marker="o", color="w", markerfacecolor=c, markersize=10, label=t)
    for t, c in COLOR.items()
    if any(G.nodes[n]["type"] == t for n in G.nodes)
]
plt.legend(handles=handles, loc="upper left")
plt.title("Apollo Program Knowledge Graph")
plt.axis("off")
plt.tight_layout()
plt.show()
```

![Apollo Program Knowledge Graph 原文可视化原图](../assets/2026-12-22-knowledge-graph-construction/fig-01-knowledge-graph.png)

> **图例解读（原文原图 · Apollo Program Knowledge Graph）**
> - **五类实体配色（左上角图例）**：
>   - 🔵 **蓝色 `PERSON`**：宇航员与总统（`Neil Armstrong`、`Buzz Aldrin`、`Michael Collins`、`John F. Kennedy`、`Dwight D. Eisenhower`）；
>   - 🟠 **橙色 `ORGANIZATION`**：核心机构（`John F. Kennedy Space Center`、`NASA`）；
>   - 🟢 **青绿色 `LOCATION`**：地点与天体（`Kennedy Space Center Launch Complex 39`、`Moon`、`Merritt Island`、`Cape Canaveral Space Force Station`）；
>   - 🔴 **红色 `EVENT`**：任务与计划（`Apollo 11`、`Apollo program`、`Project Gemini`、`Project Mercury`、`Gemini 12`、`Artemis`、`Space Shuttle`）；
>   - 🟣 **紫色 `ARTIFACT`**：航天器与火箭（`Saturn V`、`Skylab`、`Lunar Module Eagle`）。
> - **节点大小 = 度数（`300 + 200 * degree`）**：越大的圆点说明连接的关系越多，是把整个语料串联起来的**枢纽节点（Hub）**——图中最显眼的正是 `Apollo 11`（度 12）、`Apollo program`（度 11）和 `John F. Kennedy Space Center`（度 9）。
> - **颜色分布与连通分量诊断**：
>   - 图中 5 种颜色分布均衡，说明抽取器没有偏科，完整捕获了人、机构、地点、事件与器物；
>   - 整张图只有 **1 个弱连通分量（`Connected components: 1`）**，没有孤立小岛，直接印证了实体消歧把跨文档的同指节点成功粘合在了一起。

## 6. 核心节点画像综合（Entity summarization）

到此为止，每个节点上只存着“第一次提到它的那篇文档”给出的一句话描述。对于反复出现在多篇文档里的枢纽节点（Hub nodes），我们可以做得好得多：把所有提到它的文档摘录和它的入边/出边全部汇总，让 **Sonnet** 综合出一份结构化的实体档案（包含摘要、3–5 条可溯源关键事实以及时间范围）。

原文指出：**这一步才是把“标签图”真正变成“知识图”的分水岭**——生成的节点档案可以直接用于搜索结果展示或下游问答。

```python
class TimeRange(BaseModel):
    start: str  # YYYY or YYYY-MM, or "unknown"
    end: str  # YYYY or YYYY-MM, or "ongoing"


class EntityProfile(BaseModel):
    summary: str
    key_facts: list[str]
    time_range: TimeRange


SUMMARIZE_PROMPT = """Generate a knowledge-graph profile for this entity.

Entity: {name} ({etype})

Source excerpts mentioning this entity:
{excerpts}

Known relations in the graph:
{relations}

Write a 2-3 paragraph factual summary synthesized from the excerpts, resolving any contradictions by preferring the most specific claim. Include 3-5 atomic key facts, each traceable to the sources. For the time range, use YYYY or YYYY-MM format, or "unknown"/"ongoing" where appropriate. Do not invent facts not supported by the excerpts."""


def summarize_entity(name: str) -> EntityProfile:
    # Reads module-level G and documents built earlier in the notebook.
    docs_with_entity = G.nodes[name]["source_docs"]
    excerpts = "\n\n".join(
        f"[{d['title']}]\n{d['text']}" for d in documents if d["title"] in docs_with_entity
    )
    relations = (
        "\n".join(
            f"- {name} --{d['predicate']}--> {tgt}" for _, tgt, d in G.out_edges(name, data=True)
        )
        + "\n"
        + "\n".join(
            f"- {src} --{d['predicate']}--> {name}" for src, _, d in G.in_edges(name, data=True)
        )
    )

    response = client.messages.parse(
        model=SYNTHESIS_MODEL,
        max_tokens=4096,
        messages=[
            {
                "role": "user",
                "content": SUMMARIZE_PROMPT.format(
                    name=name, etype=G.nodes[name]["type"], excerpts=excerpts, relations=relations
                ),
            }
        ],
        output_format=EntityProfile,
    )
    return response.parsed_output
```

对度数最高的 3 个 Hub 节点生成档案：

```python
hub_nodes = [n for n, _ in sorted(G.degree(), key=lambda x: -x[1])[:3]]

for node in hub_nodes:
    profile = summarize_entity(node)
    G.nodes[node]["profile"] = profile.model_dump()
    print(f"═══ {node} ═══")
    print(profile.summary)
    print(f"\nTime range: {profile.time_range.start} – {profile.time_range.end}")
    print("Key facts:")
    for fact in profile.key_facts:
        print(f"  • {fact}")
    print()
```

**原始输出（节选重点）**：

- **Apollo 11**：`Time range: 1969 – 1969`，综合出登月任务序号（第五次载人任务）、三位宇航员分工、阿姆斯特朗与奥尔德林登月顺序及健在情况等 5 条原子事实。
- **Apollo program**：`Time range: 1960 – unknown`（**非常好的反幻觉表现**：模型明确写出 `The sources do not state an exact end date for the program`，没有用预训练记忆去硬补 `1972`）。
- **John F. Kennedy Space Center**：`Time range: 1968 – ongoing`，涵盖梅里特岛位置、发射台 LC-39 管理的四大计划以及与卡纳维拉尔角太空军基地的协作关系。

> **引用注释（为什么 `Apollo program` 的结束时间标成 `unknown` 反而证明 Prompt 写得好？）**
> 任何大模型都在预训练里背过阿波罗计划结束于 1972 年。但在 `SUMMARIZE_PROMPT` 加上 `"Do not invent facts not supported by the excerpts"` 后，Sonnet 严格忠于传入的 6 篇摘要，老老实实标成了 `unknown`。在企业私有知识库场景里，这种**克制不越界**比“显得很懂”重要得多。

## 7. 图谱多跳问答与无图谱对照（Querying the graph）

构建知识图谱的真正回报在于**多跳推理（multi-hop reasoning）**：把从未在同一篇文档里同时出现的事实串联起来。例如提问：

> “Which locations are connected to people who flew on Apollo 11, and how?”（哪些地点与参与过阿波罗 11 号的人员有关，是怎么关联的？）

要答对这道题，必须：在一篇文档抽到 `人 → 任务` 的边，在另一篇文档抽到 `人 → 地点` 的边，并且实体消歧把同一个人归并到了同一个节点上。

代码通过 BFS 提取中心节点的 **2-hop 邻域子图**，序列化成 `(s) --[predicate]--> (t)` 三元组文本传给 Sonnet，并与**不给图谱上下文**的基线回答做直接对照：

```python
def serialize_subgraph(center: str, hops: int = 2) -> str:
    nodes = {center}
    frontier = {center}
    for _ in range(hops):
        nxt = set()
        for n in frontier:
            nxt |= set(G.successors(n)) | set(G.predecessors(n))
        frontier = nxt - nodes
        nodes |= frontier
    sub = G.subgraph(nodes)
    lines = [f"({s}) --[{d['predicate']}]--> ({t})" for s, t, d in sub.edges(data=True)]
    return "\n".join(sorted(set(lines)))


def ask(question: str, graph_context: str | None = None) -> str:
    if graph_context is not None:
        prompt = f"""Answer using only the knowledge graph below. Cite the specific edges that support your answer.

<graph>
{graph_context}
</graph>

Question: {question}"""
    else:
        prompt = question
    response = client.messages.create(
        model=SYNTHESIS_MODEL,
        max_tokens=4096,  # leaves room for adaptive thinking before the answer
        messages=[{"role": "user", "content": prompt}],
    )
    text_block = next((b for b in response.content if b.type == "text"), None)
    if text_block is None:
        raise ValueError(f"No text block in response (stop_reason={response.stop_reason})")
    return text_block.text
```

```python
center = next((n for n in G.nodes if "Apollo" in n), hub_nodes[0])
print(f"Querying 2-hop neighborhood of: {center}\n")
subgraph = serialize_subgraph(center, hops=2)

question = "Which locations are connected to people who were part of Apollo 11, and how?"

print("WITHOUT graph context:")
print(ask(question))
print("\n" + "─" * 60 + "\n")
print("WITH graph context:")
print(ask(question, subgraph))
```

### 对照结果对比

| 维度 | 无图谱上下文（WITHOUT graph context） | 注入 2-Hop 子图（WITH graph context） |
|---|---|---|
| **信息来源** | 依赖模型预训练记忆，罗列了出生地（俄亥俄、罗马）、母校（普渡、西点、MIT）、退役居住地与安葬地等大量图外知识 | **100% 受限于传入的子图边**，明确指出“图中直接与阿波罗 11 号宇航员相连的地点只有月球（Moon）” |
| **可溯源性** | 无法验证每条结论来自哪篇内部文档 | **边级溯源**：每一句都精确引用三元组，如 `(Buzz Aldrin) --[walked on]--> (Moon)` |
| **多跳推理与边界判断** | 容易把不同层次的关系混为一谈 | 清晰区分**直接连接**（阿姆斯特朗/奥尔德林 → 月球）、**间接连接**（柯林斯经由 `Apollo 11` 连到月球；全员经由 `Apollo program` 连到 KSC / 梅里特岛 / 卡纳维拉尔角），并主动排除非地点节点（`Lunar Module Eagle`、`Gemini 12`） |

```mermaid
flowchart LR
    BA["Buzz Aldrin<br/>(PERSON)"] -->|crewed / part of| A11["Apollo 11<br/>(EVENT)"]
    NA["Neil Armstrong<br/>(PERSON)"] -->|commanded| A11
    MC["Michael Collins<br/>(PERSON)"] -->|crewed / part of| A11

    BA -->|walked on（直连）| M["Moon<br/>(LOCATION)"]
    NA -->|walked on（直连）| M
    A11 -->|landed on（柯林斯间接路径）| M

    A11 -->|part of| AP["Apollo program<br/>(EVENT)"]
    KSC["John F. Kennedy Space Center<br/>(ORGANIZATION)"] -->|managed launch operations for| AP
    LC39["Launch Complex 39<br/>(LOCATION)"] -->|launched| AP
    KSC -->|located on| MI["Merritt Island<br/>(LOCATION)"]
    KSC -->|adjacent to| CC["Cape Canaveral SFS<br/>(LOCATION)"]
```

> **图例解读（图 2 · WITH graph context 答案背后的多跳推理链）**
> - **1-hop 直连**：`Buzz Aldrin` 与 `Neil Armstrong` 都有直接指向 `Moon` 的 `walked on` 边；
> - **2-hop 间接**：`Michael Collins` 在图中没有直连地点的边，但通过 `Michael Collins → Apollo 11 → Moon` 完成了两跳连接；
> - **跨计划弱关联**：通过 `Apollo 11 → Apollo program ← KSC → Merritt Island / Cape Canaveral SFS` 串起了发射场地链条。
> - **工程笔记（私有语料的决定性差异）**：正如原文所说，阿波罗 11 号是公开名事，所以无图谱也能答出不少真话；但在企业内部事故排查、供应链依赖或代码库变更影响分析等**私有语料**上，模型毫无预训练记忆，只有注入子图的方案能给出可审计的准确答案。

## 8. 质量评测（Evaluation）

知识图谱的抽取质量需要对照**黄金标注集（Gold Set）**测量 Precision、Recall 与 F1。官方仓库自带了覆盖两篇文章的手工标注 `data/sample_triples.json` 以及归一化同义表 `data/alias_map.json`（让 `"the Moon"` 和 `"Moon"` 算作同一命中）。

原文还指出了一个非常容易误判的**评测伪影（Scoring artifact）**：如果消歧器选了一个比标注集更完整的规范名（比如 `"Neil Alden Armstrong"`），而 `alias_map.json` 里没收录这个全名，消歧后的召回率反而会“看似下降”。这不是消歧器出了 Bug，而是评分词典没覆盖，只需扩充 `alias_map.json` 即可。

```python
# Expects the kernel launched from this notebook's directory
# (capabilities/knowledge_graph/). Falls back to repo root.
data_dir = Path("data")
if not data_dir.exists():
    data_dir = Path("capabilities/knowledge_graph/data")

with open(data_dir / "sample_triples.json", encoding="utf-8") as f:
    gold = json.load(f)
with open(data_dir / "alias_map.json", encoding="utf-8") as f:
    ALIASES = json.load(f)


def norm(name: str) -> str:
    lower = name.lower().strip()
    return ALIASES.get(lower, lower)


def prf(predicted: set, gold: set) -> tuple[float, float, float]:
    tp = len(predicted & gold)
    p = tp / len(predicted) if predicted else 0.0
    r = tp / len(gold) if gold else 0.0
    f1 = 2 * p * r / (p + r) if (p + r) else 0.0
    return p, r, f1


print("Raw extraction vs resolved-graph recall against gold:\n")
for doc_title, labels in gold.items():
    gold_names = {norm(e["name"]) for e in labels["entities"]}

    raw = {norm(e["name"]) for e in raw_entities if e["source_doc"] == doc_title}
    rp, rr, rf = prf(raw, gold_names)

    resolved = {
        norm(alias_to_canonical.get(e["name"], e["name"]))
        for e in raw_entities
        if e["source_doc"] == doc_title
    }
    _, resolved_r, _ = prf(resolved, gold_names)

    print(f"{doc_title:<20}  raw F1={rf:.2f} (P={rp:.2f} R={rr:.2f})  resolved R={resolved_r:.2f}")
    missed = gold_names - resolved
    if missed:
        print(f"  still missed after resolution: {', '.join(sorted(missed))}")
```

**原始输出**：

```text
Raw extraction vs resolved-graph recall against gold:

Apollo 11             raw F1=0.78 (P=1.00 R=0.64)  resolved R=0.64
  still missed after resolution: columbia, kennedy space center, lunar module eagle, saturn v
Neil Armstrong        raw F1=0.55 (P=1.00 R=0.38)  resolved R=0.38
  still missed after resolution: gemini 8, korean war, nasa, purdue university, united states navy
```

> **引用注释（如何读懂 `P=1.00, R=0.38` 这组数字？）**
> 两篇文章的 Precision 都是 **1.00**（抽出来的全对，零噪声），但 Recall 偏低（0.64 和 0.38）。原因就写在前面 `EXTRACTION_PROMPT` 的第一条规则里：`Extract only entities that are central to what this document is about — skip incidental mentions`。
> Haiku 严格执行了“宁缺毋滥”，把阿姆斯特朗词条里顺带提到的 `Purdue University`、`Korean War`、`United States Navy` 都跳过了。这就是评测闭环的价值：**如果你想要更高的覆盖度（Recall），放宽该条款再重跑评分脚本，立刻就能看到 Precision 与 Recall 的此消彼长。**
>
> 如需同时评测关系抽取，可在仓库根目录运行独立脚本：`uv run python capabilities/knowledge_graph/evaluation/eval_extraction.py`（注意其关系匹配忽略谓语措辞、只比对 `(source, target)` 对，因此关系召回率属于上界估计）。

## 9. 走向生产规模（Scaling up）

本篇演示只在内存里跑了 6 篇文档，但生产级知识图谱通常面对数千上万篇文档。原文给出了四个关键扩展策略：

1. **抽取成本控制**：Haiku 本身已足够便宜，配合 **[Prompt Caching](https://docs.claude.com/en/docs/build-with-claude/prompt-caching)** 缓存固定的 System Prompt 与输出 Schema（只对每篇文档正文付全价），以及对允许 24 小时异步批处理的任务使用 **[Message Batches API](https://docs.claude.com/en/docs/build-with-claude/batch-processing)**（直接打 **5 折**），能把建图成本压到极低。
2. **大规模实体消歧（Blocking 先分块，再让 LLM 裁决）**：把一万个 PERSON 实体一次性塞进 Prompt 是行不通的。正确做法是先用廉价信号做**粗分块（Blocking）**——例如同姓、词元重叠或向量相似度聚类——把候选集切分成每组 **50–100 个**的小块，再复用完全相同的消歧 Prompt 交给 Claude 精细裁决。
3. **增量更新（Incremental updates）**：新文档进来时，只抽取新文档的实体，然后将其**与已有的规范实体集合对齐**（而不是全库重算），仅追加新边；只有当某个节点的来源文档集合发生实质变化时，才触发重新生成画像摘要。
4. **存储层平滑迁移**：几十万条边以内 `NetworkX` 足够用；超过这个规模后，同一套数据模型可以直接落盘到图数据库（Neo4j、Amazon Neptune），或者三张非常直观的 Postgres 表：
   - `entities(id, name, type, summary)`
   - `relations(source_id, target_id, predicate)`
   - `aliases(entity_id, alias)`
   整个抽取与消歧代码一行都不用改，只需替换持久化层。

## 10. 总结与延伸阅读

仅靠 Prompt 与结构化输出，我们就走通了一套完整的知识图谱工程流水线：

- **抽取（Extraction）**：每篇文档一次 `messages.parse()` 替代传统的 NER + 关系分类双模型训练，Pydantic Schema 就是唯一的“训练配置”；
- **消歧（Resolution）**：用抽取阶段附带的描述作为上下文，成功合并 `"Edwin Aldrin" → "Buzz Aldrin"` 这类字符串相似度束手无策的同指实体；
- **综合（Summarization）**：为高频 Hub 节点生成跨文档画像、时间范围与可溯源关键事实；
- **多跳问答（Querying）**：把 2-hop 子图序列化成三元组喂给 Claude，实现带边级引用的可审计推理；
- **评测（Evaluation）**：借助 `evaluation/` 里的黄金集与评分脚本，建立“改 Prompt → 看 F1”的工程反馈闭环。

### 相关 Cookbook 延伸阅读

- [Extracting structured JSON](https://github.com/anthropics/claude-cookbooks/blob/main/tool_use/extracting_structured_json.ipynb) — 基于 Tool Use 的结构化抽取模式，适合已经处于 Agent 工具调用循环中的场景
- [Retrieval augmented generation](https://github.com/anthropics/claude-cookbooks/blob/main/capabilities/retrieval_augmented_generation/guide.ipynb) — 当你的需求偏向文档片段检索而非跨文档事实遍历时的互补方案
- [Contextual embeddings](https://github.com/anthropics/claude-cookbooks/blob/main/capabilities/contextual-embeddings/guide.ipynb) — 在向量化前为分块补充上下文，与本文“索引前先增强语境”一脉相承
