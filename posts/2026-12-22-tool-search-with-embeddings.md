# 基于向量嵌入的工具搜索：让 Claude 扩展到数千个工具（Tool search with embeddings）

* **原文标题**：Tool search with embeddings — Scaling Claude to Thousands of Tools

* **原文链接**：<https://platform.claude.com/cookbook/tool-use-tool-search-with-embeddings>

* **原始 Notebook**：[anthropics/claude-cookbooks · `tool_use/tool_search_with_embeddings.ipynb`](https://github.com/anthropics/claude-cookbooks/blob/main/tool_use/tool_search_with_embeddings.ipynb)

* **发布时间**：2025 年 11 月 24 日

* **作者与团队**：Henry Keetay (`@henrykeetay`) · Anthropic Claude Cookbook

* **主题标签**：Tools · RAG & Retrieval · Tool Search · Embeddings · Context Engineering · 译文+解读

> 💡 **阅读说明**：本文为 Anthropic 官方 Cookbook 的中文学习笔记版译文。
>
> * **原图说明**：经核对网页端与 GitHub 原始 `.ipynb`，原文正文中不包含内嵌架构图或实验图表，仅包含一张 Open Graph 封面图（已原样保存在仓库 `assets/2026-12-22-tool-search-with-embeddings/cover.png` 并置于文首）。
>
> * **增补内容**：在不改动原文代码与原始运行输出的前提下，补充了 3 张 Mermaid 示意图及「图例解读」，并在关键位置加入了「引用注释 / 工程笔记」解读。尤其在第 8、9 节标注了原 Notebook 中一处**容易踩坑的细节**（未给 `TOOL_LIBRARY` 加 `defer_loading: True`，导致示例输出跳过了 `tool_search`）。

## 导读速览

* **核心问题**：当 Agent 接入几十上百个工具（API、数据库操作、MCP 工具）时，把所有 JSON Schema 一股脑塞进上下文会迅速吃光窗口、推高延迟和费用，还会干扰模型选对工具。

* **解决思路**：把工具当成“可检索资源”而不是“常驻提示词”。初始阶段只给模型暴露一个轻量的 `tool_search` 元工具，模型在需要某项能力时用自然语言发起检索，客户端用本地向量模型（`all-MiniLM-L6-v2`）算余弦相似度，再以 `tool_reference` 内容块按需把目标工具的定义激活进上下文。

* **实测收益**：按原文表述，该模式可将初始上下文中的工具定义占用减少 **90%+**，并让工具库平滑扩展到数千个工具量级。

### 本篇学习目标

读完这篇笔记，你将能够：

1. 实现客户端侧的 `tool_search` 机制，把 Claude 应用从几十个工具扩展到数千个工具；

2. 利用语义向量（semantic embeddings）根据任务语境动态发现相关工具；

3. 将这一模式迁移到自己的垂直工具库（业务 API、数据库、内部微服务或飞书/MCP 工具集）。

## 1. 引言：为什么需要语义工具搜索

当你在构建带有几十个专用工具的 Claude 应用时，很快会撞上一堵墙：在请求开头一次性提供所有工具定义会大量消耗上下文窗口（context window）、增加延迟与调用成本，并且让 Claude 更难准确找到真正需要的那一个工具。一旦工具数量超过约 **100 个**，这种做法就会变得不再现实。

语义工具搜索（Semantic tool search）通过把工具视为可发现的资源（discoverable resources）来解决这个问题。你不再预先塞进几百份工具定义，而是只给 Claude 提供一个 `tool_search` 工具，按需返回相关能力——这样既能砍掉 **90%+** 的上下文占用，也能让应用扩展到数千个工具。

这一模式已经在需要极致上下文效率的大规模工具生态生产团队中得到应用。为了演示清晰，下文只使用 8 个工具，但同样的架构无需改动就能扩展到数百甚至数千个工具。

```
flowchart LR
    subgraph Before["传统做法：全量前置加载（工具 > 100 时失效）"]
        direction TB
        B1["全量工具定义<br/>(Tool 1 ... Tool N<br/>数万 Token 常驻上下文)"] --> B2["Claude 每次请求<br/>都要扫描全部 Schema"]
        B2 --> B3["高成本 · 高延迟 · 易选错工具"]
    end

    subgraph After["语义工具搜索：按需动态发现"]
        direction TB
        A1["初始仅暴露<br/>tool_search 元工具<br/>(仅 ~100 Token)"] --> A2["Claude 发起自然语言检索<br/>query: 'check weather'"]
        A2 --> A3["客户端向量检索<br/>Top-K 余弦相似度匹配"]
        A3 --> A4["返回 tool_reference<br/>按需激活目标工具定义"]
    end

```

> **图例解读（图 1 · 全量前置加载 vs. 语义工具搜索）**
>
> * **左侧（传统模式）**：每轮对话都会把工具库里所有工具的 `name`、`description` 和 `input_schema` 完整发给模型。即使本轮只需要查天气，模型也得为所有金融、运维、日历工具付 Token 费。
>
> * **右侧（Tool Search 模式）**：通过“元工具发现 + 按需加载”，常驻上下文只剩一个轻量的 `tool_search` 入口；只有被检索命中的 Top-K 工具才会在后续轮次展开完整 Schema。

## 2. 前置条件与环境初始化

### 前置要求

* **知识基础**：

  * 熟悉 Python 基础（函数、字典与常见数据结构）；

  * 了解 Claude Tool Use 的基本机制，建议先阅读官方 [Tool Use Guide](https://www.google.com/search?q=https%3A%2F%2Fdocs.anthropic.com%2Fen%2Fdocs%2Fbuild-with-claude%2Ftool-use)。

* **工具环境**：

  * Python 3.11 或更高版本；

  * Anthropic API Key（可在 [Anthropic Getting Started](https://www.google.com/search?q=https%3A%2F%2Fdocs.anthropic.com%2Fclaude%2Freference%2Fgetting-started-with-the-api) 获取）。

### 安装依赖

```
# Note: we use -q to avoid printing too much to stdout
# Use --only-binary to avoid build issues with pythran
%pip install --only-binary :all: -q anthropic sentence-transformers numpy python-dotenv

```

**原始输出**：

```
huggingface/tokenizers: The current process just got forked, after parallelism has already been used. Disabling parallelism to avoid deadlocks...
To disable this warning, you can either:
	- Avoid using `tokenizers` before the fork if possible
	- Explicitly set the environment variable TOKENIZERS_PARALLELISM=(true | false)
Note: you may need to restart the kernel to use updated packages.

```

> **引用注释（依赖安装）**：原文特意加上 `--only-binary :all:` 是为了避免在部分环境中编译 `pythran` 等 C/Fortran 依赖失败。输出里的 `TOKENIZERS_PARALLELISM` 是 HuggingFace `tokenizers` 在 fork 后的常见提示，不影响功能，工程中在入口设置环境变量 `TOKENIZERS_PARALLELISM=false` 即可静音。

### 配置环境变量与初始化客户端

确保你的 `.env` 文件中包含：

```
ANTHROPIC_API_KEY=your_key_here

```

随后加载环境变量，初始化 Claude 客户端与本地向量模型：

```
import json
import random
from datetime import datetime, timedelta
from typing import Any

import anthropic
import numpy as np
from dotenv import load_dotenv
from sentence_transformers import SentenceTransformer

# 从 .env 文件加载环境变量
load_dotenv()

# 定义模型常量，方便后续统一切换
MODEL = "claude-sonnet-5-5"

# 初始化 Claude 客户端（自动读取环境变量中的 API Key）
claude_client = anthropic.Anthropic()

# 加载 SentenceTransformer 模型
# all-MiniLM-L6-v2 是轻量级模型，输出 384 维向量，首次使用会从 HuggingFace 自动下载
print("Loading SentenceTransformer model...")
embedding_model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")

print("✓ Clients initialized successfully")

```

**原始输出**：

```
Loading SentenceTransformer model...
✓ Clients initialized successfully

```

> **工程笔记（本地 Embedding 选型）**：`all-MiniLM-L6-v2` 只有约 22M 参数、384 维向量，纯 CPU 推理也非常快，非常适合做**工具检索**这种短文本匹配——你不需要为了找工具再多付一次远程 Embedding API 的网络延迟和费用。不过要注意：**它主要是为英文优化的**；如果你的工具描述和检索 query 是中文，建议换成多语言模型（如 `BAAI/bge-m3` 或 `intfloat/multilingual-e5-small`）。

## 3. 定义工具库（Define Tool Library）

实现语义检索之前，我们需要先有一批可供检索的工具。原文构建了横跨 **Weather（天气）** 与 **Finance（金融）** 两个领域的 8 个工具。

```
# Define our tool library with 2 domains
TOOL_LIBRARY = [
    # Weather Tools
    {
        "name": "get_weather",
        "description": "Get the current weather in a given location",
        "input_schema": {
            "type": "object",
            "properties": {
                "location": {
                    "type": "string",
                    "description": "The city and state, e.g. San Francisco, CA",
                },
                "unit": {
                    "type": "string",
                    "enum": ["celsius", "fahrenheit"],
                    "description": "The unit of temperature",
                },
            },
            "required": ["location"],
        },
    },
    {
        "name": "get_forecast",
        "description": "Get the weather forecast for multiple days ahead",
        "input_schema": {
            "type": "object",
            "properties": {
                "location": {
                    "type": "string",
                    "description": "The city and state",
                },
                "days": {
                    "type": "number",
                    "description": "Number of days to forecast (1-10)",
                },
            },
            "required": ["location", "days"],
        },
    },
    {
        "name": "get_timezone",
        "description": "Get the current timezone and time for a location",
        "input_schema": {
            "type": "object",
            "properties": {
                "location": {
                    "type": "string",
                    "description": "City name or timezone identifier",
                }
            },
            "required": ["location"],
        },
    },
    {
        "name": "get_air_quality",
        "description": "Get current air quality index and pollutant levels for a location",
        "input_schema": {
            "type": "object",
            "properties": {
                "location": {
                    "type": "string",
                    "description": "City name or coordinates",
                }
            },
            "required": ["location"],
        },
    },
    # Finance Tools
    {
        "name": "get_stock_price",
        "description": "Get the current stock price and market data for a given ticker symbol",
        "input_schema": {
            "type": "object",
            "properties": {
                "ticker": {
                    "type": "string",
                    "description": "Stock ticker symbol (e.g., AAPL, GOOGL)",
                },
                "include_history": {
                    "type": "boolean",
                    "description": "Include historical data",
                },
            },
            "required": ["ticker"],
        },
    },
    {
        "name": "convert_currency",
        "description": "Convert an amount from one currency to another using current exchange rates",
        "input_schema": {
            "type": "object",
            "properties": {
                "amount": {
                    "type": "number",
                    "description": "Amount to convert",
                },
                "from_currency": {
                    "type": "string",
                    "description": "Source currency code (e.g., USD)",
                },
                "to_currency": {
                    "type": "string",
                    "description": "Target currency code (e.g., EUR)",
                },
            },
            "required": ["amount", "from_currency", "to_currency"],
        },
    },
    {
        "name": "calculate_compound_interest",
        "description": "Calculate compound interest for investments over time",
        "input_schema": {
            "type": "object",
            "properties": {
                "principal": {
                    "type": "number",
                    "description": "Initial investment amount",
                },
                "rate": {
                    "type": "number",
                    "description": "Annual interest rate (as percentage)",
                },
                "years": {"type": "number", "description": "Number of years"},
                "frequency": {
                    "type": "string",
                    "enum": ["daily", "monthly", "quarterly", "annually"],
                    "description": "Compounding frequency",
                },
            },
            "required": ["principal", "rate", "years"],
        },
    },
    {
        "name": "get_market_news",
        "description": "Get recent financial news and market updates for a specific company or sector",
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Company name, ticker symbol, or sector",
                },
                "limit": {
                    "type": "number",
                    "description": "Maximum number of news articles to return",
                },
            },
            "required": ["query"],
        },
    },
]

print(f"✓ Defined {len(TOOL_LIBRARY)} tools in the library")

```

**原始输出**：

```
✓ Defined 8 tools in the library

```

> **引用注释（工具描述质量就是召回率）**：在语义工具搜索里，`description` 和参数说明不仅给 Claude 看，更直接决定了它能不能被向量检索召回。写模糊的描述（如 `"Query data"`）会导致召回失败；清晰写明**动作 + 对象 + 关键同义词**（如 `stock price`, `market data`, `ticker symbol`）能显著提高命中率。

## 4. 生成工具向量（Create Tool Embeddings）

语义搜索比较的是文本的**含义**，而不仅仅是关键词字面重合。为此，我们要把每个工具定义转换成**向量（embedding vector）**。

因为工具定义是结构化的 JSON 对象（包含名称、描述和参数），我们先用一个函数将其拼接成人类可读的文本，再用 `all-MiniLM-L6-v2` 生成向量。原文选择该模型的三个理由：

* **轻量快速**：仅 384 维（相比常见大模型的 768+ 维更省内存与算力）；

* **本地运行**：无需调用外部 API；

* **效果够用**：足以覆盖工具搜索场景（追求更高精度时可换用更大模型）。

```
def tool_to_text(tool: dict[str, Any]) -> str:
    """
    Convert a tool definition into a text representation for embedding.
    Combines the tool name, description, and parameter information.
    """
    text_parts = [
        f"Tool: {tool['name']}",
        f"Description: {tool['description']}",
    ]

    # Add parameter information
    if "input_schema" in tool and "properties" in tool["input_schema"]:
        params = tool["input_schema"]["properties"]
        param_descriptions = []
        for param_name, param_info in params.items():
            param_desc = param_info.get("description", "")
            param_type = param_info.get("type", "")
            param_descriptions.append(f"{param_name} ({param_type}): {param_desc}")

        if param_descriptions:
            text_parts.append("Parameters: " + ", ".join(param_descriptions))

    return "\n".join(text_parts)


# Test with one tool
sample_text = tool_to_text(TOOL_LIBRARY[0])
print("Sample tool text representation:")
print(sample_text)

```

**原始输出**：

```
Sample tool text representation:
Tool: get_weather
Description: Get the current weather in a given location
Parameters: location (string): The city and state, e.g. San Francisco, CA, unit (string): The unit of temperature

```

接着批量为全部工具生成向量矩阵：

```
# Create embeddings for all tools
print("Creating embeddings for all tools...")

tool_texts = [tool_to_text(tool) for tool in TOOL_LIBRARY]

# Embed all tools at once using SentenceTransformer
# The model returns normalized embeddings by default
tool_embeddings = embedding_model.encode(tool_texts, convert_to_numpy=True)

print(f"✓ Created embeddings with shape: {tool_embeddings.shape}")
print(f"  - {tool_embeddings.shape[0]} tools")
print(f"  - {tool_embeddings.shape[1]} dimensions per embedding")

```

**原始输出**：

```
Creating embeddings for all tools...
✓ Created embeddings with shape: (8, 384)
  - 8 tools
  - 384 dimensions per embedding

```

> **引用注释（关于归一化向量与矩阵规模）**：代码注释提到 `all-MiniLM-L6-v2` 默认输出归一化向量，不过在生产中显式传入 `normalize_embeddings=True` 更稳妥（因为更换其他 Embedding 模型时未必默认归一化）。算一笔内存账：即使有 **10,000 个工具**，每个存 384 维 `float32` 向量，总共也只需要 `10000 × 384 × 4 ≈ 15 MB` 内存，纯 NumPy 矩阵乘法一次检索只需几毫秒。

## 5. 实现语义工具搜索（Implement Tool Search）

有了工具向量矩阵后，语义检索的流程只有三步：

1. **向量化查询（Embed the query）**：把 Claude 发来的自然语言检索请求编码到同一个向量空间；

2. **计算相似度（Calculate similarity）**：计算查询向量与每个工具向量之间的**余弦相似度（cosine similarity）**；

3. **排序返回（Rank and return）**：按分数降序返回 Top-K 个最匹配的工具。

```
flowchart LR
    Q["Claude 自然语言查询<br/>'I need to check the weather'"] --> E["SentenceTransformer<br/>all-MiniLM-L6-v2"]
    E --> QV["query_embedding<br/>shape: (384,)"]
    T["tool_embeddings<br/>shape: (8, 384)"] --> DOT["np.dot(tool_embeddings, query_embedding)<br/>（已归一化 → 点积等价余弦相似度）"]
    QV --> DOT
    DOT --> SORT["np.argsort[-top_k:][::-1]<br/>降序取 Top-K"]
    SORT --> RES["1. get_weather (0.560)<br/>2. get_forecast (0.508)<br/>3. get_air_quality (0.401)"]

```

> **图例解读（图 2 · 向量相似度检索流水线）**
>
> * **离线阶段**只需跑一次：把 `TOOL_LIBRARY` 编码成 `(N, 384)` 的向量矩阵 `tool_embeddings`（可缓存到磁盘）。
>
> * **在线阶段**每次 `tool_search` 只编码 1 条短查询，做一次矩阵-向量点积 `np.dot`，即可拿到所有工具的相似度得分并取 Top-K。

```
def search_tools(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    """
    Search for tools using semantic similarity.

    Args:
        query: Natural language description of what tool is needed
        top_k: Number of top tools to return

    Returns:
        List of tool definitions most relevant to the query
    """
    # Embed the query using SentenceTransformer
    query_embedding = embedding_model.encode(query, convert_to_numpy=True)

    # Calculate cosine similarity using dot product
    # SentenceTransformer returns normalized embeddings, so dot product = cosine similarity
    similarities = np.dot(tool_embeddings, query_embedding)

    # Get top k indices
    top_indices = np.argsort(similarities)[-top_k:][::-1]

    # Return the corresponding tools with their scores
    results = []
    for idx in top_indices:
        results.append({"tool": TOOL_LIBRARY[idx], "similarity_score": float(similarities[idx])})

    return results


# Test the search function
test_query = "I need to check the weather"
test_results = search_tools(test_query, top_k=3)

print(f"Search query: '{test_query}'\n")
print("Top 3 matching tools:")
for i, result in enumerate(test_results, 1):
    tool_name = result["tool"]["name"]
    score = result["similarity_score"]
    print(f"{i}. {tool_name} (similarity: {score:.3f})")

```

**原始输出**：

```
Search query: 'I need to check the weather'

Top 3 matching tools:
1. get_weather (similarity: 0.560)
2. get_forecast (similarity: 0.508)
3. get_air_quality (similarity: 0.401)

```

> **引用注释（相似度分数的解读）**：不要看到 `0.560` 就以为“匹配度只有 56%”。在 `all-MiniLM-L6-v2` 这类通用短文本模型里，查询词与包含 `Tool: / Description: / Parameters:` 模板的结构化工具文本之间，`0.4–0.6` 已经属于很强的语义相关区间。真正需要关注的是**排序间隔**（如后面的 `stock market data` 检索中，`get_stock_price` 为 `0.524`，而跨子话题的 `calculate_compound_interest` 仅 `0.244`）。在生产中，可以加一个最低阈值过滤掉明显无关的尾部工具。

## 6. 定义 `tool_search` 元工具与处理器

接下来实现允许 Claude 按需发现其他工具的**元工具（meta-tool）**。当 Claude 发现自己缺少某项能力时，就调用 `tool_search`，在返回的 `tool_result` 中获得匹配的工具引用，然后立即调用这些新发现的工具。

```
# The tool_search tool definition
TOOL_SEARCH_DEFINITION = {
    "name": "tool_search",
    "description": "Search for available tools that can help with a task. Returns tool definitions for matching tools. Use this when you need a tool but don't have it available yet.",
    "input_schema": {
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Natural language description of what kind of tool you need (e.g., 'weather information', 'currency conversion', 'stock prices')",
            },
            "top_k": {
                "type": "number",
                "description": "Number of tools to return (default: 5)",
            },
        },
        "required": ["query"],
    },
}

print("✓ Tool search definition created")

```

**原始输出**：

```
✓ Tool search definition created

```

下面编写处理 `tool_search` 调用的函数，注意它返回的不是完整的 JSON Schema，而是 **`tool_reference` 内容块列表**：

```
def handle_tool_search(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    """
    Handle a tool_search invocation and return tool references.

    Returns a list of tool_reference content blocks for discovered tools.
    """
    # Search for relevant tools
    results = search_tools(query, top_k=top_k)

    # Create tool_reference objects instead of full definitions
    tool_references = [
        {"type": "tool_reference", "tool_name": result["tool"]["name"]} for result in results
    ]

    print(f"\n🔍 Tool search: '{query}'")
    print(f"   Found {len(tool_references)} tools:")
    for i, result in enumerate(results, 1):
        print(f"   {i}. {result['tool']['name']} (similarity: {result['similarity_score']:.3f})")

    return tool_references


# Test the handler
test_result = handle_tool_search("stock market data", top_k=3)
print(f"\nReturned {len(test_result)} tool references:")
for ref in test_result:
    print(f"  {ref}")

```

**原始输出**：

```
🔍 Tool search: 'stock market data'
   Found 3 tools:
   1. get_stock_price (similarity: 0.524)
   2. get_market_news (similarity: 0.469)
   3. calculate_compound_interest (similarity: 0.244)

Returned 3 tool references:
  {'type': 'tool_reference', 'tool_name': 'get_stock_price'}
  {'type': 'tool_reference', 'tool_name': 'get_market_news'}
  {'type': 'tool_reference', 'tool_name': 'calculate_compound_interest'}

```

> **引用注释（为什么返回 `tool_reference` 而不是完整 JSON？）**
> 配合 Beta Header `advanced-tool-use-2025-11-20` 使用时，Anthropic 服务端会把 `tool_result` 里的 `{"type": "tool_reference", "tool_name": "..."}` 自动展开成对应工具的完整 Schema 供模型使用。这样做的好处是：
>
> 1. 对话历史里只保留一条极短的引用记录，不污染消息记录；
>
> 2. 只要该 `tool_reference` 还在对话历史中，后续轮次该工具会保持可用，无需重复搜索。
>
> 3. **兼容性提示**：`tool_reference` 与 `defer_loading` 属于 Anthropic 原生 API 特性；部分第三方兼容网关或 Amazon Bedrock Converse API 并不原生支持。

## 7. 模拟工具执行（Mock Tool Execution）

为了完整跑通演示，原文构造了一个模拟工具执行器（真实业务中这里会调用实际 API 或微服务）：

```
def mock_tool_execution(tool_name: str, tool_input: dict[str, Any]) -> str:
    """
    Generate realistic mock responses for tool executions.

    Args:
        tool_name: Name of the tool being executed
        tool_input: Input parameters for the tool

    Returns:
        Mock response string appropriate for the tool
    """
    # Weather tools
    if tool_name == "get_weather":
        location = tool_input.get("location", "Unknown")
        unit = tool_input.get("unit", "fahrenheit")
        temp = random.randint(15, 30) if unit == "celsius" else random.randint(60, 85)
        conditions = random.choice(["sunny", "partly cloudy", "cloudy", "rainy"])
        return json.dumps(
            {
                "location": location,
                "temperature": temp,
                "unit": unit,
                "conditions": conditions,
                "humidity": random.randint(40, 80),
                "wind_speed": random.randint(5, 20),
            }
        )

    elif tool_name == "get_forecast":
        location = tool_input.get("location", "Unknown")
        days = int(tool_input.get("days", 5))
        forecast = []
        for i in range(days):
            date = (datetime.now() + timedelta(days=i)).strftime("%Y-%m-%d")
            forecast.append(
                {
                    "date": date,
                    "high": random.randint(20, 30),
                    "low": random.randint(10, 20),
                    "conditions": random.choice(["sunny", "cloudy", "rainy", "partly cloudy"]),
                }
            )
        return json.dumps({"location": location, "forecast": forecast})

    elif tool_name == "get_timezone":
        location = tool_input.get("location", "Unknown")
        return json.dumps(
            {
                "location": location,
                "timezone": "UTC+9",
                "current_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "utc_offset": "+09:00",
            }
        )

    elif tool_name == "get_air_quality":
        location = tool_input.get("location", "Unknown")
        aqi = random.randint(20, 150)
        categories = {
            (0, 50): "Good",
            (51, 100): "Moderate",
            (101, 150): "Unhealthy for Sensitive Groups",
        }
        category = next(cat for (low, high), cat in categories.items() if low <= aqi <= high)
        return json.dumps(
            {
                "location": location,
                "aqi": aqi,
                "category": category,
                "pollutants": {
                    "pm25": random.randint(5, 50),
                    "pm10": random.randint(10, 100),
                    "o3": random.randint(20, 80),
                },
            }
        )

    # Finance tools
    elif tool_name == "get_stock_price":
        ticker = tool_input.get("ticker", "UNKNOWN")
        return json.dumps(
            {
                "ticker": ticker,
                "price": round(random.uniform(100, 500), 2),
                "change": round(random.uniform(-5, 5), 2),
                "change_percent": round(random.uniform(-2, 2), 2),
                "volume": random.randint(1000000, 10000000),
                "market_cap": f"${random.randint(100, 1000)}B",
            }
        )

    elif tool_name == "convert_currency":
        amount = tool_input.get("amount", 0)
        from_currency = tool_input.get("from_currency", "USD")
        to_currency = tool_input.get("to_currency", "EUR")
        # Mock exchange rate
        rate = random.uniform(0.8, 1.2)
        converted = round(amount * rate, 2)
        return json.dumps(
            {
                "original_amount": amount,
                "from_currency": from_currency,
                "to_currency": to_currency,
                "exchange_rate": round(rate, 4),
                "converted_amount": converted,
            }
        )

    elif tool_name == "calculate_compound_interest":
        principal = tool_input.get("principal", 0)
        rate = tool_input.get("rate", 0)
        years = tool_input.get("years", 0)
        frequency = tool_input.get("frequency", "monthly")

        # Calculate compound interest
        n_map = {"daily": 365, "monthly": 12, "quarterly": 4, "annually": 1}
        n = n_map.get(frequency, 12)
        final_amount = principal * (1 + rate / 100 / n) ** (n * years)
        interest_earned = final_amount - principal

        return json.dumps(
            {
                "principal": principal,
                "rate": rate,
                "years": years,
                "compounding_frequency": frequency,
                "final_amount": round(final_amount, 2),
                "interest_earned": round(interest_earned, 2),
            }
        )

    elif tool_name == "get_market_news":
        query = tool_input.get("query", "")
        limit = tool_input.get("limit", 5)
        news = []
        for i in range(min(limit, 5)):
            news.append(
                {
                    "title": f"{query} - News Article {i + 1}",
                    "source": random.choice(
                        [
                            "Bloomberg",
                            "Reuters",
                            "Financial Times",
                            "Wall Street Journal",
                        ]
                    ),
                    "published": (datetime.now() - timedelta(hours=random.randint(1, 24))).strftime(
                        "%Y-%m-%d %H:%M"
                    ),
                    "summary": f"Latest developments regarding {query}...",
                }
            )
        return json.dumps({"query": query, "articles": news, "count": len(news)})

    # Default fallback
    else:
        return json.dumps(
            {
                "status": "executed",
                "tool": tool_name,
                "message": f"Tool {tool_name} executed successfully with input: {json.dumps(tool_input)}",
            }
        )


print("✓ Mock tool execution function created")

```

**原始输出**：

```
✓ Mock tool execution function created

```

## 8. 实现完整对话循环（Implement Conversation Loop）

现在把所有环节串联起来。理想中的对话流程如下：

1. Claude 初始阶段只能看到 `tool_search` 工具；

2. 当 Claude 调用 `tool_search` 时，客户端执行语义检索并返回匹配的 `tool_reference`；

3. Claude 随即能够使用刚发现的工具；

4. 当 Claude 调用已发现的工具时，客户端执行它并返回结果；

5. 循环持续直到 Claude 给出最终回答。

```
sequenceDiagram
    actor User as 用户
    participant App as 客户端应用<br/>(Vector Search)
    participant API as Claude API<br/>(advanced-tool-use-2025-11-20)

    User->>App: "What's the weather like in Tokyo?"
    App->>API: Turn 1: messages + tool_search + deferred TOOL_LIBRARY
    API-->>App: stop_reason: tool_use -> tool_search(query="weather")
    App->>App: 余弦相似度检索 Top-K 工具
    App->>API: Turn 2: tool_result [tool_reference: get_weather, ...]
    Note over API: 服务端展开 tool_reference<br/>对应的完整 Schema
    API-->>App: stop_reason: tool_use -> get_weather(location="Tokyo")
    App->>App: 执行 get_weather (Mock/真实API)
    App->>API: Turn 3: tool_result (天气 JSON 数据)
    API-->>App: stop_reason: end_turn (最终回复)
    App-->>User: 输出东京天气结果

```

> **图例解读（图 3 · 启用 `defer_loading: True` 后的完整三轮交互时序）**
>
> * 这是 Tool Search 模式的**标准三轮时序**：`Turn 1` 搜工具 → `Turn 2` 调目标工具 → `Turn 3` 总结回复。
>
> * 注意，**与常规直接调用相比会多出 1 次工具发现往返（Turn 1 → Turn 2）**。这是用“多 1 次轻量 RTT”换取“砍掉 90%+ 上下文工具定义 Token”。

```
def run_tool_search_conversation(user_message: str, max_turns: int = 5) -> None:
    """
    Run a conversation with Claude using the tool search pattern.

    Args:
        user_message: The initial user message
        max_turns: Maximum number of conversation turns
    """
    print(f"\n{'=' * 80}")
    print(f"USER: {user_message}")
    print(f"{'=' * 80}\n")

    # Initialize conversation with only tool_search available
    messages = [{"role": "user", "content": user_message}]

    for turn in range(max_turns):
        print(f"\n--- Turn {turn + 1} ---")

        # Call Claude with current message history
        response = claude_client.messages.create(
            model=MODEL,
            max_tokens=1024,
            tools=TOOL_LIBRARY + [TOOL_SEARCH_DEFINITION],
            messages=messages,
            # IMPORTANT: This beta header enables tool definitions in tool results
            extra_headers={"anthropic-beta": "advanced-tool-use-2025-11-20"},
        )

        # Add assistant's response to messages
        messages.append({"role": "assistant", "content": response.content})

        # Check if we're done
        if response.stop_reason == "end_turn":
            print("\n✓ Conversation complete\n")
            # Print final response
            for block in response.content:
                if block.type == "text":
                    print(f"ASSISTANT: {block.text}")
            break

        # Handle tool uses
        if response.stop_reason == "tool_use":
            tool_results = []

            for block in response.content:
                if block.type == "text":
                    print(f"\nASSISTANT: {block.text}")

                elif block.type == "tool_use":
                    tool_name = block.name
                    tool_input = block.input
                    tool_use_id = block.id

                    print(f"\n🔧 Tool invocation: {tool_name}")
                    print(f"   Input: {json.dumps(tool_input, indent=2)}")

                    if tool_name == "tool_search":
                        # Handle tool search
                        query = tool_input["query"]
                        top_k = tool_input.get("top_k", 5)

                        # Get tool references
                        tool_references = handle_tool_search(query, top_k)

                        # Create tool result with tool_reference content blocks
                        tool_results.append(
                            {
                                "type": "tool_result",
                                "tool_use_id": tool_use_id,
                                "content": tool_references,
                            }
                        )
                    else:
                        # Execute the discovered tool with mock data
                        mock_result = mock_tool_execution(tool_name, tool_input)

                        # Print a preview of the result
                        if len(mock_result) > 150:
                            print(f"   ✅ Mock result: {mock_result[:150]}...")
                        else:
                            print(f"   ✅ Mock result: {mock_result}")

                        tool_results.append(
                            {
                                "type": "tool_result",
                                "tool_use_id": tool_use_id,
                                "content": mock_result,
                            }
                        )

            # Add tool results to messages
            if tool_results:
                messages.append({"role": "user", "content": tool_results})
        else:
            print(f"\nUnexpected stop reason: {response.stop_reason}")
            break

    print(f"\n{'=' * 80}\n")


print("✓ Conversation loop implemented")

```

**原始输出**：

```
✓ Conversation loop implemented

```

> **⚠️ 关键工程排坑注释（原 Notebook 隐藏 Bug：`defer_loading` 缺失！）**
>
> 仔细看上面第 23 行：
>
> ```
> tools=TOOL_LIBRARY + [TOOL_SEARCH_DEFINITION]
> 
> ```
>
> 原文虽然注释写了“初始只让 `tool_search` 可用”，却**忘记给 `TOOL_LIBRARY` 里的每个工具加上 `"defer_loading": True`**！
> 导致的结果就是：Claude 在 Turn 1 直接看到了全部 8 个工具的完整定义，**根本没有触发 `tool_search`**（这一点在下一节的原始输出里一目了然）。
>
> 自己复现时，务必把 `tools` 参数改成：
>
> ```
> deferred_tools = [{**tool, "defer_loading": True} for tool in TOOL_LIBRARY]
> tools = deferred_tools + [TOOL_SEARCH_DEFINITION]
> 
> ```
>
> 同时记住一个硬性约束：**不能把所有工具都设成 `defer_loading: True`**，至少要保留一个常规可见工具（此处就是 `TOOL_SEARCH_DEFINITION`），否则 API 会报错拒绝请求。

## 9. 示例运行与输出解读

### 示例 1：天气查询

原文预期 Claude 会：1) 调用 `tool_search` 查找天气工具；2) 在结果中收到天气工具定义；3) 调用发现的天气工具。

```
run_tool_search_conversation("What's the weather like in Tokyo?")

```

**原始输出**：

```
================================================================================
USER: What's the weather like in Tokyo?
================================================================================


--- Turn 1 ---

🔧 Tool invocation: get_weather
   Input: {
  "location": "Tokyo"
}
   ✅ Mock result: {"location": "Tokyo", "temperature": 75, "unit": "fahrenheit", "conditions": "partly cloudy", "humidity": 61, "wind_speed": 9}

--- Turn 2 ---

✓ Conversation complete

ASSISTANT: The weather in Tokyo is currently:
- **Temperature:** 75°F (about 24°C)
- **Conditions:** Partly cloudy
- **Humidity:** 61%
- **Wind Speed:** 9 mph

It's a pleasant day with comfortable temperatures and some cloud cover!

================================================================================

```

### 示例 2：金融查询

```
run_tool_search_conversation(
    "If I invest $10,000 at 5% annual interest for 10 years with monthly compounding, how much will I have?"
)

```

**原始输出**：

```
================================================================================
USER: If I invest $10,000 at 5% annual interest for 10 years with monthly compounding, how much will I have?
================================================================================


--- Turn 1 ---

🔧 Tool invocation: calculate_compound_interest
   Input: {
  "principal": 10000,
  "rate": 5,
  "years": 10,
  "frequency": "monthly"
}
   ✅ Mock result: {"principal": 10000, "rate": 5, "years": 10, "compounding_frequency": "monthly", "final_amount": 16470.09, "interest_earned": 6470.09}

--- Turn 2 ---

✓ Conversation complete

ASSISTANT: If you invest $10,000 at 5% annual interest for 10 years with monthly compounding, you will have:

**Final Amount: $16,470.09**

This means you'll earn **$6,470.09** in interest over the 10-year period.

The monthly compounding means that interest is calculated and added to your principal every month, which allows your investment to grow faster than with annual compounding due to the effect of earning "interest on interest" more frequently.

================================================================================

```

> **引用注释（复盘两个示例的真实输出）**
> 两个示例都在 **Turn 1** 直接调用了 `get_weather` 和 `calculate_compound_interest`，跳过了 `tool_search`，并在 Turn 2 结束对话——这正是上文提到的“忘记设置 `defer_loading: True`”造成的。
> 真正加上 `"defer_loading": True` 后，运行输出应该是 **3 个 Turn**：
>
> * `Turn 1`: 调用 `tool_search`（输出 `🔍 Tool search: ...` 和相似度列表），返回 `tool_reference`；
>
> * `Turn 2`: 调用 `get_weather` 或 `calculate_compound_interest`；
>
> * `Turn 3`: 输出最终自然语言答案。
>
> **验证小技巧**：在写自动化测试时，只检查最终答案对不对是看不出 Tool Search 是否真正生效的！应该像评估协议一样检查 `Turn 1` 的 `tool_use.name == "tool_search"`，或者通过 API 返回的 `usage.input_tokens` 确认首轮工具定义 Token 确实降下来了。

## 10. 结论、适用场景与下一步演进

在这篇 Cookbook 中，我们实现了一套客户端侧的工具搜索系统，让 Claude 能够高效配合大型工具库工作，主要涵盖三个要点：

* **语义工具发现（Semantic tool discovery）**：用向量嵌入将自然语言查询匹配到相关工具，使 Claude 无需提前浏览所有工具定义就能找到所需能力；

* **动态工具加载（Dynamic tool loading）**：借助 Claude 的 Tool Search 特性，在工具结果中返回工具引用（`tool_reference`），让模型在对话中途按需发现并立即调用新工具；

* **上下文优化（Context optimization）**：将初始上下文从数千 Token（原文写为“19+ 个工具定义”）压缩到单个 `tool_search` 定义，降低 **90%+** 的上下文占用。

> **引用注释（数字细节核对）**：原文结论处写到了 `(19+ tool definitions)`，但前文实际代码库中只保留了 8 个工具——大概率是作者精简示例后忘记同步修改结论里的数字。

### 什么时候适合在项目里引入 Tool Search？

* 你有 **>20 个专用工具**，上下文占用已经开始让人肉疼；

* 你的工具库会**随时间持续增长**，人工筛选和维护越来越不现实；

* 你需要接入**包含数百个端点的领域 API**（数据库操作、内部微服务、第三方集成）；

* **成本与延迟优化**是应用的核心优先级。

### 下一步演进方向

1. **持久化向量缓存**：把工具向量缓存到磁盘，避免每次会话启动都重新编码，缩短冷启动时间；

2. **提升检索质量**：尝试更大的向量模型（如 `all-mpnet-base-v2`），或者做**混合检索（Hybrid Search）**——结合向量语义匹配与关键词匹配（BM25）；

3. **大规模压测**：用几百到几千个工具实测该模式在生产规模下的召回率与延迟；

4. **引入工具元数据排序**：在重排得分中加入使用频率、调用成本或可靠性指标；

5. **高频工具缓存**：对高频使用的工具定义做常驻/缓存，减少重复检索带来的额外往返。

### 延伸阅读

* [Claude Tool Use Guide](https://www.google.com/search?q=https%3A%2F%2Fdocs.anthropic.com%2Fen%2Fdocs%2Fbuild-with-claude%2Ftool-use) — Claude 工具调用完整指南

* [SentenceTransformers Documentation](https://www.google.com/search?q=https%3A%2F%2Fwww.sbert.net%2F) — 向量模型与语义搜索文档

* [Tool Search Tool Documentation](https://www.google.com/search?q=https%3A%2F%2Fdocs.anthropic.com%2Fen%2Fdocs%2Fbuild-with-claude%2Ftool-use%23tool-search) — Anthropic 官方 Tool Search 文档

### 给 Agent 开发实践的补充备忘

* **和“高频工具常驻”搭配使用**：实际做业务 Agent（比如飞书机器人或内部工具台）时，不需要把所有工具都延迟加载——通常保留 **3–5 个最高频的核心工具**常驻（不加 `defer_loading`），其余长尾 API 和 MCP 工具全部设为 `defer_loading: True`，这样既省 Token 又避免高频操作多走一轮检索。

* **注意模型多语言匹配**：如果工具描述里有中文业务术语，务必把 `all-MiniLM-L6-v2` 换成多语言 Embedding 模型，或者统一要求 `tool_search` 的 `query` 参数用英文描述。