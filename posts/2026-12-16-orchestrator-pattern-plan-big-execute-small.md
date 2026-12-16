# 编排器模式：大模型做规划，小模型做执行（Orchestrator pattern: big models for planning, small models for execution）

- **原文标题**：Orchestrator pattern: big models for planning, small models for execution
- **原文链接**：[https://platform.claude.com/cookbook/managed-agents-cma-plan-big-execute-small](https://platform.claude.com/cookbook/managed-agents-cma-plan-big-execute-small)
- **发布时间**：2026 年 7 月 2 日
- **作者与团队**：Brad Abrams (`@bradabrams`) · Anthropic Claude Cookbook
- **主题标签**：Claude Managed Agents · Orchestrator Pattern · Multi-Agent Economics · 译文+解读

> 💡 **阅读说明**：本文为原文的中文学习笔记版译文。在不改变原意的前提下，补充了双模型分工架构图与「工程笔记」注释，帮助读者快速掌握双模型成本归因、同等严格度对照实验以及会话预算护栏的设计要点。

## 导读速览

- **核心思路**：把“高密度判断”和“高 Token 吞吐的机械阅读”解耦，由前沿模型负责规划与综合，由便宜的 Worker 模型在各自独立线程中并发阅读网页，使 **84%–98%** 的输入 Token 落在低费率模型上。
- **实验设计**：不搞不公平对比——专门设置了一个**同等核查严格度（rigor-matched）**的单前沿模型对照组，直接用服务端返回的真实账单（`usage.list_cost`）和耗时说话。
- **工程亮点**：工具权限隔离（最小爆炸半径）、服务端线程级精确计量（per-thread metering），以及防止无限扇出失控的会话预算上限（`budget` guardrail）。

## 1. 引言：拆解 Agent 任务的成本结构

绝大多数 Agent 任务内部都混杂着两种截然不同的工作：

1. **少量的规划与判断**（需要强推理能力，但 Token 占比小）；
2. **大量的机械阅读与信息搜集**（Token 消耗极大，但不需要最强模型逐字硬啃）。

**联网调研（Web Research）**是最典型的例子：为了对照权威来源核实 20 条事实，模型往往需要读完几十万 Token 的网页正文。如果全由前沿模型按高单价去读这些原始网页，账单里占大头的几乎全是“阅读费”。

**编排器模式（Orchestrator Pattern）**将这两类工作彻底拆分：

- **编排器（Orchestrator，前沿模型）**：只负责拆解问题、派发任务和最终综合汇总，**从不接触任何原始网页**；
- **执行者（Workers，经济模型）**：各自在独立的并行上下文线程（session thread）里检索、抓网页、核实信息，最后只把提炼好的精简结论和出处回报给编排器。

```mermaid
flowchart TB
    U["用户复杂调研问题<br/>(例：核实 10 个国家公园 × 2 项官方数据)"] --> O["Orchestrator 编排器<br/>(前沿模型：claude-fable-5-1)<br/>无网页工具，仅持 multiagent 调度权限"]

    O -->|"create_agent / send_to_agent<br/>简短子任务指令"| W1["Search Worker #1<br/>(经济模型：claude-sonnet-5-5)<br/>独立线程 · 仅 web_search + web_fetch"]
    O -->|"并发委派"| W2["Search Worker #2<br/>(独立上下文，吞吐原始网页)"]
    O -->|"并发委派"| W3["Search Worker #N<br/>(独立上下文，吞吐原始网页)"]

    W1 -->|"send_to_parent<br/>仅回传提炼结论 + 官方 URL"| O
    W2 -->|"精简报告"| O
    W3 -->|"精简报告"| O

    O --> F["综合所有 Worker 报告<br/>输出最终核实答案"]
```

在作者的实测中（采用 `multiagent_20261001` 类型之前的批次运行），双模型团队与单前沿模型对照组阅读的信息量基本相当，但团队中 **84%–98% 的输入 Token 都落在了便宜的 Worker 费率上**。这套经济学逻辑同样适用于文档审阅、日志分析和代码库大规模巡检等“重阅读、轻决策”场景。

### 本篇学习目标

读完这篇笔记，你将掌握：

1. 如何用 `multiagent` 配置块搭建“前沿编排器 + 便宜搜索 Worker”的双模型团队；
2. 如何通过会话事件流实时追踪委派过程（`thread_created`、`thread_message_sent`、`thread_message_received`）；
3. 如何设计**同等严格度**的单前沿模型对照组，用真实账单对比成本与耗时；
4. 如何利用服务端按线程聚合的 `usage.list_cost` 做成本归因，并用会话预算（`budget`）兜底防失控。

## 2. 前置条件与环境初始化

- **前置知识**：Python 基础；了解 Claude Managed Agents 的基本概念（Agent、Environment、Session 以及流式事件循环）。
- **工具要求**：Python 3.11+；具备 Managed Agents Beta 权限的 `ANTHROPIC_API_KEY`。
- **设计聚焦**：本示例刻意只使用**一种 Worker 类型**，目的是把注意力聚焦在**双模型成本结构**上，而非复杂的角色分工。

```python
# pip install -qU "anthropic>=2.0.0" python-dotenv

import os
import time
import anthropic
from dotenv import load_dotenv

load_dotenv()

BETAS = ["managed-agents-2026-04-01"]

# 前沿模型负责规划与综合；经济模型负责网页检索与阅读
# COOKBOOK_COORDINATOR_MODEL 为旧版环境变量名，此处做向后兼容
ORCHESTRATOR_MODEL = os.environ.get("COOKBOOK_ORCHESTRATOR_MODEL") or os.environ.get(
    "COOKBOOK_COORDINATOR_MODEL", "claude-fable-5-1"
)
WORKER_MODEL = os.environ.get("COOKBOOK_WORKER_MODEL", "claude-sonnet-5-5")

client = anthropic.Anthropic()
```

## 3. 组建双模型团队：便宜的阅读者 + 昂贵的思考者

整个团队只需要定义两个 Agent：

1. **Worker（`search-worker`）**：一个普通 Agent，配备经济模型、精简到只剩 `web_search` + `web_fetch` 的工具集，以及专注调研的系统提示词。在文档中它也被称为 subagent，只要被列在编排器的 `subagents.predefined_agents` 中，编排器就可以调用它。每个 Worker 实例都在自己的独立线程里调研单个子问题，抓取到的庞大网页正文永远不会污染其他 Agent 的上下文。
2. **Orchestrator（`search-orchestrator`）**：**自身不配置任何常规工具**，只提供一个 `multiagent` 配置块。配置好这个块后，服务端会自动赋予编排器 `create_agent`、`send_to_agent` 和 `list_agents` 工具，同时自动赋予 Worker `send_to_parent` 工具——这些通讯工具无需手动声明。

### 三个容易忽略的关键配置细节

- **关闭默认开启的 `inline_agents` 和 `workflows`**：`multiagent_20261001` 默认启用两项能力——编排器现场自定义的 `inline_agents`（会跑在昂贵的编排器模型上），以及服务端执行脚本的 `workflows`。如果不把这两项显式设为 `{"type": "disabled"}`，编排器可能会绕开预定义的便宜 Worker，导致本实验想测量的“大小模型分工”失效。
- **安全边界（最小爆炸半径）**：Worker 需要读取不受信任的外部网页，因此工具白名单里关掉 bash 和文件系统，只留搜索和抓网页；而读取汇报的 Orchestrator 干脆不给任何工具。即使网页里藏有提示词注入，影响面也被锁死在最小范围。
- **快照机制与提示词盲区（非常重要）**：
  1. `predefined_agents` 列表在创建或更新 Orchestrator 时会被**拍快照**——如果你事后修改了 Worker 定义，记得同步更新或重建 Orchestrator；
  2. **Orchestrator 看不到 Worker 的 system prompt**。它调用 `create_agent` 时只传名称和任务描述，对 Worker 行为的所有认知都完全来自**它自己的 system prompt**。服务端不会校验两端提示词是否一致，因此开发者必须自行确保两边对 Worker 能力的描述对齐（有多种 Worker 时，更要在编排器 prompt 里逐一点名）。

```python
worker = client.beta.agents.create(
    name="search-worker",
    metadata={"anthropic_cookbook": "claude-cookbooks/cma-plan-big-execute-small"},
    model=WORKER_MODEL,
    # 关闭除 web_search 和 web_fetch 之外的所有工具：
    # 1) 防止小模型跑偏去动 bash 或文件系统；
    # 2) 构建安全边界，限制不可信网页输入的爆炸半径。
    tools=[
        {
            "type": "agent_toolset_20260401",
            "default_config": {"enabled": False},
            "configs": [
                {"name": "web_search", "enabled": True},
                {"name": "web_fetch", "enabled": True},
            ],
        }
    ],
    system=(
        "You are a search worker researching one focused sub-question for "
        "an orchestrator. Use web_search and web_fetch to find the answer. "
        "Be thorough: try multiple query phrasings, follow promising "
        "links, and cross-check facts across sources. Report back with "
        "the specific answer you found and the evidence (URLs, quotes) "
        "that supports it. If you could not find a definitive answer, say "
        "exactly what you did find and what remains uncertain. Always "
        "finish by calling send_to_parent with your report."
    ),
    betas=BETAS,
)

orchestrator = client.beta.agents.create(
    name="search-orchestrator",
    metadata={"anthropic_cookbook": "claude-cookbooks/cma-plan-big-execute-small"},
    model=ORCHESTRATOR_MODEL,
    multiagent={
        "type": "multiagent_20261001",
        "subagents": {
            "type": "enabled",
            # 显式关闭 inline_agents，确保所有委派都落在便宜的预定义 Worker 上
            "inline_agents": {"type": "disabled"},
            "predefined_agents": [{"type": "agent", "id": worker.id}],
        },
        # 显式关闭 workflows，保持本实验的纯双模型委派结构
        "workflows": {"type": "disabled"},
    },
    system=(
        "You are coordinating a team of search workers to answer a hard "
        "web-research question. Your workers have web_search and "
        "web_fetch; you do not. Break the question into focused "
        "sub-questions and delegate each to a worker via create_agent. "
        "Run several workers in parallel on independent sub-questions, "
        "and do not draw any conclusion until every worker has "
        "reported. When a worker reports, decide whether its "
        "findings answer the sub-question or whether to send a follow-up "
        "with send_to_agent. If a worker returns an infrastructure error "
        "(rate limit, timeout) instead of findings, re-assign the same "
        "sub-question to a fresh worker. Once every worker has reported "
        "and you have enough evidence, synthesize the workers' findings "
        "into a single final answer to the original question."
    ),
    betas=BETAS,
)

print(f"worker {worker.id}")
print(f"orchestrator {orchestrator.id}")
```

## 4. 运行调研任务与预算护栏

接下来创建云端运行环境（`environment`）与会话（`session`），发送调研问题并监听事件流。

### 为什么选“覆盖型任务（Coverage Task）”做测试？

这里的测试题要求查询**美国本土面积最大的 10 个国家公园**，并为每个公园核实两项信息（共 20 个事实）：

1. 当前标准私家车入园门票费用；
2. 旺季是否需要分时段入园（timed-entry）或日间预约（day-use reservation）；

且每项事实必须直接核对 `nps.gov` 官方页面，不能抄第三方汇总站。

- **覆盖型任务（Coverage）**最能发挥双模型模式的威力：所有阅读都是硬性必做的，谁都不能凭记忆蒙混过关，差别只在于**按什么费率读**以及**能不能并发读**。
- 相比之下，**探索发现型任务（Discovery）**（如在庞大搜索空间里大海捞针找一个冷门答案，类似 BrowseComp 基准）更依赖前沿模型的搜索直觉，双模型模式的优势差距会有所收窄。

### 用 `budget` 给数据驱动的扇出装上“刹车”

因为拉起多少个 Worker 是由 Orchestrator 根据问题动态决定的，prompt 里并没有写死数量上限。因此创建 Session 时配置了 `budget` 参数，对**全团队所有线程的累计账面成本（list cost）**设置硬上限（这里设为 `$10`，即 `"1000"` 美分）。正常任务远触不到这个上限，但如果遇到异常问题导致编排器不断分裂子任务，会话会在触顶时自动暂停，避免账单失控。

```python
env = client.beta.environments.create(
    name="research-fanout",
    config={"type": "anthropic_cloud", "networking": {"type": "unrestricted"}},
)

session = client.beta.sessions.create(
    agent=orchestrator.id,
    environment_id=env.id,
    # 扇出护栏：限制整个团队跨所有线程的累计 list cost 上限（单位：美分，"1000" = $10.00）
    budget={"type": "limit", "max_list_cost": {"currency": "USD", "amount": "1000"}},
    betas=BETAS,
)

QUESTION = (
    "For each of the ten largest national parks in the contiguous United "
    "States by area, find: the current standard private-vehicle entrance "
    "fee, and whether the park currently requires a timed-entry or "
    "day-use reservation for peak season. Each fact must be verified "
    "against that park's official nps.gov pages (fees page and alerts/"
    "reservations page) - not from third-party summaries. Give park, fee, "
    "reservation requirement, and the nps.gov URLs you used."
)

t_start = time.monotonic()

client.beta.sessions.events.send(
    session.id,
    betas=BETAS,
    events=[{"type": "user.message", "content": [{"type": "text", "text": QUESTION}]}],
)

def text_of(content):
    return "".join(b.text for b in content or [] if b.type == "text")

def clip(s, n=160):
    return s[:n] + ("..." if len(s) > n else "")

final_answer = ""

# 监听会话级主事件流：可实时看到 Worker 创建、派发与回传的精简脉络
with client.beta.sessions.events.stream(session.id, betas=BETAS) as stream:
    for ev in stream:
        match ev.type:
            case "agent.message":
                if text := text_of(ev.content).strip():
                    final_answer = text
                    print(f"[orchestrator] {clip(text, 200)}")
            case "session.thread_created":
                print(f"[spawn] {ev.agent_name} ({ev.session_thread_id})")
            case "agent.thread_message_sent":
                print(f"[delegate -> {ev.to_agent_name}] {clip(text_of(ev.content))}")
            case "agent.thread_message_received":
                print(f"[report <- {ev.from_agent_name}] {clip(text_of(ev.content))}")
            case "session.status_idle":
                break

print(f"\n[team finished in {time.monotonic() - t_start:.0f}s]")
print("=" * 70)
print(final_answer)
```

> **工程笔记：成本优化的真正来源**  
> 运行日志中，每一条 `[delegate ->]` 都只是一句简短指令，每一条 `[report <-]` 都是一段浓缩摘要。背后产生这些摘要的数兆字节搜索结果和原始网页 HTML，从未进入过 Orchestrator 的上下文窗口——**这就是全部成本优化的根源**。

## 5. 建立公平对照组：同等严格度的单前沿模型

如果不拆分团队，成本会是多少？最现实的替代方案是：**直接给单个前沿模型配上同样的 `web_search` 和 `web_fetch` 工具**。

这里有一个决定对比是否公平的微妙陷阱：如果放任单前沿模型自由发挥，它往往很“省事”——每条事实只查一个来源就交差，账单看起来很便宜，但那其实是**降低了核查严格度**的次级产出，而不是“同等质量下更便宜”。

因此，对照组的系统提示词必须对齐团队的核查标准：每条事实至少通过两个独立抓取页面交叉验证（官方权威页 + 佐证来源），遇到冲突必须重抓并显式标出，交卷前必须自查每条声明是否附带双信源链接。

```python
solo = client.beta.agents.create(
    name="solo-researcher",
    metadata={"anthropic_cookbook": "claude-cookbooks/cma-plan-big-execute-small"},
    model=ORCHESTRATOR_MODEL,
    tools=[
        {
            "type": "agent_toolset_20260401",
            "default_config": {"enabled": False},
            "configs": [
                {"name": "web_search", "enabled": True},
                {"name": "web_fetch", "enabled": True},
            ],
        }
    ],
    system=(
        "You research hard web questions with audit-grade rigor. Use "
        "web_search and web_fetch. For EVERY fact you report, verify it "
        "from at least two independent fetches (the authoritative page "
        "plus one corroborating source), and re-fetch when two sources "
        "disagree. Never carry a fact forward on one source or from "
        "memory. In your answer, give each fact with both source URLs, "
        "and explicitly flag any fact where sources conflicted. Before "
        "finishing, audit your own answer: list each claim and check it "
        "has two cited sources."
    ),
    betas=BETAS,
)

t_solo = time.monotonic()
solo_session = client.beta.sessions.create(agent=solo.id, environment_id=env.id, betas=BETAS)

client.beta.sessions.events.send(
    solo_session.id,
    betas=BETAS,
    events=[{"type": "user.message", "content": [{"type": "text", "text": QUESTION}]}],
)

solo_answer = ""
with client.beta.sessions.events.stream(solo_session.id, betas=BETAS) as stream:
    for ev in stream:
        match ev.type:
            case "agent.message":
                if text := text_of(ev.content).strip():
                    solo_answer = text
            case "session.status_idle":
                break

print(f"[solo finished in {time.monotonic() - t_solo:.0f}s]")
print(clip(solo_answer, 300))
```

## 6. 精确计量与成本归因

Managed Agents API 内置了原生成本归因能力：

- 每个线程（thread）都有累计用量 `usage`，且会话（session）和每个线程都直接提供服务端按公开目录价算好的 `usage.list_cost`（单位为美分整数字符串），无需自己维护费率表就能拿到真实总账；
- 列出所有线程后，`parent_thread_id is None` 的是主线程（Orchestrator），其余子线程就是各位 Worker（单模型对照组没有子线程）；
- 如需细化到单次模型请求，可读取各线程独立的事件流（会话级事件流只含主线程的 `span.model_request_end` 事件）。

唯一需要本地费率表估算的是**反事实基准（Counterfactual）**：如果把这套团队跑出来的完全相同的 Token 用量，全部按前沿模型费率计费，会花多少钱？（其中 5 分钟缓存写入按输入单价的 `1.25x` 计费，1 小时缓存写入按 `2x` 计费，缓存读取按各模型专属费率计费。）

```python
# 公开目录价（美元 / 百万 Token），仅用于下方“全前沿模型反事实估算”；
# 实际账单全部直接取自服务端返回的 usage.list_cost。
PRICES = {
    "claude-fable-5-1": {"input": 10.0, "output": 50.0, "cache_read": 0.25},
    "claude-sonnet-5-5": {"input": 2.0, "output": 10.0, "cache_read": 0.20},
}

def total_input(u):
    cache = u.cache_creation  # 无缓存活动的线程该字段为 None
    return (
        u.input_tokens
        + u.cache_read_input_tokens
        + (cache.ephemeral_5m_input_tokens if cache else 0)
        + (cache.ephemeral_1h_input_tokens if cache else 0)
    )

def counterfactual_cost(u, model):
    """将某线程的 Token 用量按另一模型的费率重算，用于评估费率差带来的纯收益。"""
    p = PRICES[model]
    cache = u.cache_creation
    return (
        u.input_tokens * p["input"]
        + (cache.ephemeral_5m_input_tokens if cache else 0) * p["input"] * 1.25
        + (cache.ephemeral_1h_input_tokens if cache else 0) * p["input"] * 2.0
        + u.cache_read_input_tokens * p["cache_read"]
        + u.output_tokens * p["output"]
    ) / 1e6

def dollars(list_cost):
    return float(list_cost.amount) / 100  # amount 为以美分为单位的整数字符串

def report(session_id):
    session_usage = client.beta.sessions.retrieve(session_id, betas=BETAS).usage
    threads = list(client.beta.sessions.threads.list(session_id, betas=BETAS))
    primary = next(t for t in threads if t.parent_thread_id is None)
    workers = [t for t in threads if t.parent_thread_id is not None]
    workers_in = sum(total_input(t.usage) for t in workers)

    print(
        f"  primary thread ({primary.agent.model.id}): "
        f"{total_input(primary.usage):>9,} in / {primary.usage.output_tokens:>6,} out"
        f" -> ${dollars(primary.usage.list_cost):.2f}"
    )
    if workers:
        print(
            f"  {len(workers)} worker(s): {workers_in:>9,} in / "
            f"{sum(t.usage.output_tokens for t in workers):>6,} out"
            f" -> ${sum(dollars(t.usage.list_cost) for t in workers):.2f}"
        )
        print(
            f"  workers' share of input: {workers_in / (workers_in + total_input(primary.usage)):.0%}"
        )

    total = dollars(session_usage.list_cost)
    print(f"  total cost (session usage.list_cost): ${total:.2f}")
    return total, threads

print("split team (fable orchestrator + sonnet workers):")
split_cost, split_threads = report(session.id)

print("\nsolo frontier agent:")
solo_cost, _ = report(solo_session.id)

# 反事实对比：若团队的同等工作量全部按前沿模型费率计费
frontier_team_cost = sum(counterfactual_cost(t.usage, ORCHESTRATOR_MODEL) for t in split_threads)
print(f"\nsolo / split cost ratio on this pair of runs: {solo_cost / split_cost:.1f}x")
print(f"the split team's workload at all-frontier rates: ${frontier_team_cost:.2f}")
```

## 7. 实测结论与四个坦诚的工程提醒

在同等严格度下，两组方案阅读了几乎同等体量的资料，差别体现在计费费率和执行形态上：团队把 20 次查询拆进多个并发 Worker 线程里按低价计费，而单前沿模型则在一个高价上下文里串行硬啃。虽然单次运行的 Token 量和倍率会有波动，但**“84%–98% 输入 Token 转移到便宜模型”的结构性规律是稳定的**。

作者在编写这套教程时，总结了四个非常务实的工程提醒：

| 工程提醒 | 现象与原因 | 应对建议 |
| :--- | :--- | :--- |
| **1. 必须固定核查严格度** | 放任单前沿模型自由发挥时，它只查单信源，看似更便宜，实则质量标准不对等 | 做 AB 成本对比时，务必对对照组施加同等核查要求 |
| **2. 委派存在固定起步成本** | 每个 Worker 线程都有初始化开销，把任务切得过碎反而会让总账单不降反升 | 子任务粒度存在最优区间，不要为了拆而拆 |
| **3. 验证只覆盖你写进标准的部分** | 某次实测中，两组都严格核对了 20 项 `nps.gov` 事实，但**“前 10 大公园名单”本身是凭模型记忆列的**——结果把排第 12 的国王峡谷（Kings Canyon）塞进了第 10 名，漏掉了大烟山（Great Smoky Mountains） | **前提本身也需要核查**：如果任务拆解依赖某个前置清单，多花一次委派让 Worker 先核实前提 |
| **4. 编排器只知道你告诉它的事** | 服务端不会把 Worker 的 system prompt 暴露给 Orchestrator | 确保编排器 prompt 里对 Worker 能力与边界的描述与 Worker 实际设定一致 |

### 什么时候“大小模型拆分”反而划不来？

并非所有任务都适合这套模式，遇到以下三种情况请直接用单模型：

1. **问题太窄、阅读量太小**：没有足够的 Token 价差可以套利，委派开销反而倒贴。
2. **编排器直接凭记忆作答**：如果日志里根本没有 `[spawn]` 行，说明你白白付了一次昂贵的前沿模型往返，却没用上团队。
3. **原始材料本身就需要顶级判断力**：比如微妙的合同条款分析、复杂文学/政策隐喻解读——便宜模型在总结回传时，很可能把真正关键的细节给“概括丢了”。

## 8. 总结与进阶方向

这篇 Cookbook 用最小可行的双模型团队架构，验证了“前沿规划 + 经济执行”的真实成本结构：

- **架构极简**：无工具的前沿 Orchestrator + 仅保留网页工具的经济 Worker，显式关闭 `inline_agents` 与 `workflows` 确保分工落地；
- **过程透明**：通过 `thread_created` / `thread_message_sent` / `thread_message_received` 实时观测委派流；
- **账单可信**：基于服务端 `usage.list_cost` 按线程归因，并用 `budget` 兜底动态扇出成本。

**延伸实践建议**：

- 进阶到多专职角色团队（不同 Worker 绑定不同最小工具集），参考 `CMA_coordinate_specialist_team.ipynb`；
- 将线程级 `usage.list_cost` 接入生产监控，实现按委派维度（而不仅是按会话维度）的精细化成本归因；
- 将同样的模式迁移到你自己的重阅读业务场景（如合规文档批量审阅、海量线上日志分诊）。
