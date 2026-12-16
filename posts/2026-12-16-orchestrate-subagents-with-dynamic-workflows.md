# 用动态工作流规模化编排 Subagent（Orchestrate subagents at scale with dynamic workflows）

* **原文标题**：Orchestrate subagents at scale with dynamic workflows

* **原文链接**：[https://platform.claude.com/cookbook/claude-agent-sdk-08-dynamic-workflows](https://www.google.com/search?q=https%3A%2F%2Fplatform.claude.com%2Fcookbook%2Fclaude-agent-sdk-08-dynamic-workflows)

* **发布时间**：2026 年 7 月 22 日

* **作者与团队**：Preston Tuggle (`@preston-tuggle`)、Jimmy Chan (`@jimmyechan-ant`) · Anthropic Claude Cookbook

* **主题标签**：Claude Agent SDK · Dynamic Workflows · Multi-Agent · 译文+解读

> 💡 **阅读说明**：本文为原文的中文学习笔记版译文。在不改变原意的前提下，补充了架构流程图例与「工程笔记」注释，帮助读者快速理解“脚本编排 + 并发 Subagent + 对抗式复核”的设计思路与成本权衡。

## 导读速览

* **核心场景**：对照 4 份原始业务文档，对一份包含 10 条数据声明的投资者简报草稿做逐条事实核查（Fact-Checking）。

* **核心模式**：**Fan-out（扇出并发） + Adversarial Verification（对抗式复核 / 质疑者模式）**。

* **主要收益**：每条声明都在干净独立的上下文中核查，复核步骤由代码强制执行、不会因为上下文压力被模型跳过；生成的编排脚本还可以直接保存复用。

* **主要代价**：Token 消耗明显高于单 Agent（完整跑完本示例约花费 \$0.60–$4，视是否触发重试而定）。

## 1. 引言：为什么需要动态工作流？

核查一份投资者简报草稿，本质上要做三件事：检查大量彼此独立的声明、对每一条做出扎实判断，并确保“二次复核”真的被执行了。当条目数量变多时，这三件事加在一起，很容易超出单个上下文窗口（context window）能够稳妥承载的上限。

动态工作流（Dynamic Workflows）正是 Claude Code 为这类任务设计的能力——适用于需要协调的 Agent 数量超出单轮对话承载范围的场景。它不再由主 Agent 逐轮手动调度，而是让 Claude 先为当前任务写好一段 **JavaScript 编排脚本**，再交给 `Workflow` 工具在后台运行时执行：

* 脚本可以并行（parallel）或分阶段（in stages）拉起多个 subagent；

* 中间结果保存在脚本变量里，而不挤占主对话的上下文；

* 过滤、循环、二次校验等衔接逻辑全部用普通 JavaScript 代码实现，既精确又零 Token 成本。

由于 Claude Agent SDK 底层驱动的就是 Claude Code 运行时，我们可以直接从 Python 代码发起并监控整个工作流。

### 运行机制与约束速览

每个被拉起的 subagent 都是一个完整的 Claude Code Agent：

* **干净上下文**：启动时上下文为空，只能看到脚本传给它的那段 prompt；

* **工作区与权限**：在当前会话的工作目录下运行，继承你在配置中指定的工具白名单（`allowed_tools`）；

* **按阶段路由模型**：默认使用会话模型，但脚本可以为不同阶段指定不同模型——例如机械提取用便宜模型，复杂判断用最强模型。你既可以在 prompt 中引导这一点，也可以通过环境变量 `CLAUDE_CODE_SUBAGENT_MODEL` 统一覆盖；

* **并发与规模上限**：运行时最多同时并发 **16 个 Agent**（CPU 核心较少的机器上会更少），单次运行总量上限为 **1,000 个 Agent**。超出并发上限的任务会自动排队，等空位释放后继续执行。

> **工程笔记：什么时候值得花这个 Token 成本？**
>
> 动态工作流把“执行计划”从模型的上下文窗口搬进了代码里，因此每个条目都能获得一致的处理，验证逻辑靠代码结构强制落地，单次运行能调度几十到几百个 Agent，而且脚本本身可读、可改、可存、可复跑。
>
> 它的代价是 Token 用量显著上升。经验法则：只有当**任务超出单上下文容量**、**验证必须由结构强制保证**，或者**这套编排流程本身值得沉淀复用**时，才需要上动态工作流。

### 本篇学习目标

读完这篇笔记，你将能够：

1. 判断一个任务该用**单 Agent**、**普通 Subagents**，还是**动态工作流**；

2. 通过 Python Agent SDK 触发动态工作流，并流式追踪后台执行进度；

3. 看懂 Claude 自动生成的编排脚本，识别其中的核心原语与设计模式（扇出并发、对抗式复核）。

> **说明**：文中示例的公司名称（OrbitCart）、财务指标和客户数据均为虚构，仅用于演示。同样的任务形态（多条目 + 真实判断 + 强制复核）也广泛存在于文档审计、内容迁移、研究综述和工单分诊等场景。

## 2. 前置条件与环境配置

### 知识与工具准备

* **前置知识**：熟悉 Python 基础（含 `async` / `await`），了解 Claude Agent SDK 的基本用法（`query()` 与 `ClaudeAgentOptions`）。

* **环境要求**：

  * Python 3.11 及以上版本；

  * 在 `.env` 文件中配置 `ANTHROPIC_API_KEY`；

  * `claude-agent-sdk >= 0.2.90`（动态工作流依赖 Claude Code CLI `v2.1.154+`，SDK `0.2.90` 及以上版本已内置兼容的 CLI，无需单独安装）。

* **平台支持**：所有付费方案、Anthropic API，以及 Amazon Bedrock、Google Cloud Agent Platform 和 Microsoft Foundry 均支持动态工作流。

* **成本提示**：由于会拉起多个 subagent，端到端运行本示例通常消耗约 **\$2 到 $4** 的 API 费用（如果某阶段失败并触发重试，费用会更高；文末实测单次顺利完成约 \$0.60）。工作流结束时会自动打印本次开销。

### 安装与版本校验

```
# 安装或升级依赖（如果此前在同一个 Jupyter kernel 中导入过旧版 SDK，升级后请重启 kernel）
# pip install -U "claude-agent-sdk>=0.2.90" python-dotenv

import re
import shutil
import time
from pathlib import Path
from dotenv import load_dotenv
from IPython.display import Markdown, display

import claude_agent_sdk
from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    TaskNotificationMessage,
    TaskProgressMessage,
    TextBlock,
    ToolResultBlock,
    ToolUseBlock,
    UserMessage,
    query,
)

load_dotenv()

MODEL = "claude-sonnet-5-5"

# 校验 SDK 版本 >= 0.2.90，确保内置的 Claude Code CLI 支持动态工作流
version_match = re.match(r"(\d+)\.(\d+)\.(\d+)", claude_agent_sdk.__version__)
sdk_version = tuple(int(g) for g in version_match.groups()) if version_match else (0, 0, 0)
assert sdk_version >= (0, 2, 90), (
    f"claude-agent-sdk {claude_agent_sdk.__version__} is too old for dynamic workflows - "
    "re-run the install cell, then restart the kernel"
)

print(f"claude-agent-sdk {claude_agent_sdk.__version__}")
# 示例输出：claude-agent-sdk 0.2.168

```

## 3. 搭建实验工作区：OrbitCart 案例

为了验证工作流是否真的能抓出隐藏错误，教程虚构了一家线上骑行装备商店 **OrbitCart**，并在本地磁盘创建了一个工作区 `orbitcart_data/`：

* `investor_update.md`：一份待审的 Q2 投资者简报草稿，包含 **10 条事实声明**；

* `sources/`：4 份作为“事实基准（ground truth）”的原始材料，包括月度销售 CSV、客户调研结果、平台可用性报告和媒体报道摘录。

### 预先埋设的“标准答案”

草稿里刻意混入了三类情况，方便跑完后对照验收：

| 声明编号 | 草稿中的说法 | 原始材料中的真实情况（标准答案） | 判定类别 | 
| ----- | ----- | ----- | ----- | 
| 第 1 条 | Q2 营收 480 万美元，环比 Q1 增长 42% | 销售 CSV 显示 Q2 营收为 461 万美元，较 Q1（360 万）增长 28% | **矛盾（Contradicted）** | 
| 第 4 条 | 净推荐值（NPS）达到 71 | 客户调研报告显示 NPS 为 62（Q1 为 58） | **矛盾（Contradicted）** | 
| 第 5 条 | 整个季度保持 99.99% 可用性 | 可用性报告显示季度均值为 99.71%（5 月发生过近 6 小时故障） | **矛盾（Contradicted）** | 
| 第 6 条 | TechPedal 称其为“北美增长最快的骑行零售商” | 原文写的是“增长最快的线上骑行零售商**之一**（one of the fastest-growing）” | **矛盾（Contradicted）** | 
| 第 7、8 条 | 6 月闪购创单日历史新高；客服解决时长降至 4 小时内 | 4 份原始文档均未提及这两项数据 | **无法验证（Unverifiable）** | 
| 第 2、3、9、10 条 | 订单超 38,000 单；活跃客户 12,400；新增 3 个品类；5 月故障零数据丢失 | 均有至少一份原始文档支持 | **有据支持（Supported）** | 

> **工程笔记：第 6 条是检验“精细度”的试金石**
>
> 把原文的“增长最快的零售商**之一**”偷换成“**最**快的零售商”，是商业文稿里最常见的措辞夸大。单个匆忙的 Agent 在读完一堆文档后，很容易滑过去；而让一个只专注这一条的 Verifier 核对、再由 Skeptic 反向挑刺，这种细微差别就很难漏网。

### 生成测试数据的脚本

```
WORKSPACE = Path("orbitcart_data").resolve()
SOURCES = WORKSPACE / "sources"
SOURCES.mkdir(parents=True, exist_ok=True)

# 1. 待核查的投资者简报草稿（含 10 条声明）
(WORKSPACE / "investor_update.md").write_text("""\
# OrbitCart - Q2 2026 Investor Update (DRAFT)

*Prepared by the founding team. Not yet reviewed.*

Dear investors,

Q2 was OrbitCart's strongest quarter yet. Highlights:

1. **Revenue:** Q2 revenue reached **$4.8M, up 42% from Q1**.
2. **Order volume:** We processed **over 38,000 orders** in the quarter.
3. **Customers:** Our active customer base grew to **12,400**.
4. **Customer love:** We earned a **Net Promoter Score of 71**.
5. **Reliability:** The platform maintained **99.99% uptime** across the quarter.
6. **Press:** TechPedal called us **"the fastest-growing cycling retailer in North America."**
7. **Growth:** Our June flash sale was **the biggest single sales day in company history**.
8. **Support:** Customer support resolution time improved to **under 4 hours**.
9. **Catalog:** We launched **3 new product categories** this quarter.
10. **Trust:** **Zero customer data was lost** during the brief May service interruption.

We look forward to discussing these results at the board meeting.

- The OrbitCart team
""")

# 2. 原始材料：月度销售数据
(SOURCES / "monthly_sales.csv").write_text("""\
month,revenue_usd,orders,new_customers
2026-01,1150000,9800,1020
2026-02,1180000,10100,990
2026-03,1270000,9900,1100
2026-04,1480000,12800,1410
2026-05,1520000,12400,1380
2026-06,1610000,13200,1640
""")

# 3. 原始材料：Q2 客户调研结果
(SOURCES / "customer_survey.txt").write_text("""\
OrbitCart Customer Survey - Q2 2026 Results
Survey window: June 10-17, 2026 | Responses: 2,140

Net Promoter Score (NPS): 62 (Q1: 58)
Active customers at end of Q2: 12,400
Support satisfaction (CSAT): 4.4 / 5

Selected verbatim feedback:
- "Ordering was painless and the bike arrived two days early." (Pro customer, Denver)
- "Great selection, but I wish there were more filter options." (Free customer, Toronto)
- "The team plan made it easy to outfit our whole shop." (Team customer, Portland)
""")

# 4. 原始材料：平台可用性报告
(SOURCES / "uptime_report.txt").write_text("""\
OrbitCart Platform Reliability Report - Q2 2026

April 2026: 99.97% uptime, no incidents
May 2026: 99.18% uptime
  - May 14: checkout degraded for 5h 58m during a database failover.
    No customer data was lost. Root cause: connection pool exhaustion.
June 2026: 99.98% uptime, no incidents

Quarter average: 99.71%
""")

# 5. 原始材料：媒体报道摘录
(SOURCES / "press_coverage.md").write_text("""\
# Press mentions - Q2 2026

## TechPedal, May 3, 2026
"OrbitCart has quietly become one of the fastest-growing online cycling retailers
in North America, on the strength of a no-friction checkout and a generous
returns window."

## Gear & Grease Weekly, June 21, 2026
"The Portland-based startup recently expanded into bike maintenance tools, indoor
training equipment, and cycling apparel - three categories that traditional bike
shops have struggled to move online."
""")

print(f"Workspace: {WORKSPACE.name}/")
print(f"Investor update claims: 10 | Source documents: {len(list(SOURCES.iterdir()))}")

```

## 4. 三种编排方式对比：单 Agent vs. Subagents vs. 动态工作流

在 Agent SDK 中，处理多步骤任务原本有两种方式，动态工作流补齐了第三种。三者的根本区别只在于一个问题：**究竟由谁持有执行计划（Who holds the plan）？**

| 对比维度 | 单 Agent（Single agent） | 普通 Subagents | 动态工作流（Dynamic workflow） | 
| ----- | ----- | ----- | ----- | 
| **本质形态** | 单个 Agent 按步推进 | 主 Agent 动态派发给若干 Worker | 运行时执行的一段编排脚本 | 
| **谁决定下一步** | Claude，逐轮决策 | Claude，逐轮决策 | **脚本代码** | 
| **中间结果存放在哪** | Claude 的上下文窗口 | 主 Agent 的上下文窗口 | **脚本变量** | 
| **可复用的资产** | Prompt | Worker 定义 | **整套编排逻辑本身** | 
| **适用规模** | 单个上下文窗口内 | 每轮少量委派任务 | 单次运行数十至数百个 Agent | 
| **中断后行为** | 从当前轮次重新开始 | 从当前轮次重新开始 | **同一会话内可断点续跑** | 

```
flowchart LR
    subgraph S1["普通 Subagents（主 Agent 持有计划）"]
        L1["Lead Agent"] -->|"逐轮委派"| W1["Worker A / B / C"]
        W1 -->|"结果全部回流"| L1
        L1 -.->|"上下文膨胀风险"| C1["上下文窗口"]
    end

    subgraph S2["动态工作流（脚本持有计划）"]
        L2["Lead Agent"] -->|"生成 JS 编排脚本"| RT["Workflow 运行时"]
        RT -->|"并行/分阶段拉起"| W2["几十~数百个干净 Subagent"]
        W2 -->|"结构化返回值"| VAR["JS 脚本变量（过滤/循环/复核）"]
        VAR -->|"仅返回最终报告"| L2
    end

```

在普通 Subagents 模式下，主 Agent 既是调度者又是汇总者。派发 4 个任务很轻松，但派发 400 个任务时，所有结果回流都会迅速撑爆主上下文；而且没有任何机制能强制主 Agent 真的完成每一条的核查，一旦中断也只能重头再来。动态工作流则把控制流和中间状态都移到了代码层，换来了确定性与规模扩展能力。

## 5. 剖析动态工作流的触发与运行机制

从 Agent SDK 触发动态工作流只需要做两件事：

1. **放行工具**：在 `allowed_tools` 中加入 `"Workflow"`（SDK 会自动批准白名单里的工具调用）；

2. **明确表达意图**：在 prompt 中用自然语言直接提出要求，例如 `"use a workflow to..."`。Claude 会将此视为显式信号，选择“先写编排脚本再执行”，而不是逐轮手动干活。（交互式 CLI 里还有关键词触发和 `/effort ultracode` 模式；在 SDK 中，直接用大白话说清楚即可。）

当 Claude 调用 `Workflow` 工具时，它会提交一份为当前任务编写的完整 JavaScript 编排脚本，运行时在后台执行该脚本，同时你的 `query()` 事件流保持在线，持续推送进度事件。

### 首次运行前需要知道的 4 个细节

1. **多轮 `ResultMessage`**：工作流的“启动”算一轮，“执行完成并汇总”算另一轮，因此 `query()` 流会产出多个 `ResultMessage`，最后一个才携带最终结果。

2. **脚本会被持久化落盘**：运行时会把生成的 JS 脚本写入 `~/.claude/projects/` 下对应的会话目录，并在工具返回文本里附带路径，方便事后读取、审查和复用。

3. **结论通过返回值回传，而非乱写报告文件**：工作流里的 subagent 通过**返回值**把发现交回给脚本变量（如果某个 Agent 试图往磁盘写 `SUMMARY.md` 这类报告文件，运行时会提示它直接返回内容）。真正的工作产出（如转换后的文档、代码、数据文件）则照常写盘。

4. **失败自动缓存续跑与沙箱边界**：

   * 如果某个阶段中途失败（例如某 Agent 结构化输出重试耗尽），日志里会出现 `[Failed]`，Claude 通常会自动重跑工作流；已完成的 Agent 会直接命中缓存，因此重跑主要只重做失败阶段（但总费用会相应增加）。

   * 编排脚本本身**不能直接访问文件系统或 Shell**，只有它拉起的 subagent 才拥有工作区读写权限。

   * 同一会话内中断可续跑；开启新会话则会从头开始。

### 辅助工具函数：流式日志、脚本展示与参数配置

由于工作流会发出 `TaskProgressMessage` 和 `TaskNotificationMessage` 事件，这里编写了三个轻量辅助函数：`run_agent()`、`show_script()` 和 `workflow_options()`。

````
# Workflow 工具返回文本中会包含脚本路径和任务 ID；这里用正则提取，仅作演示便利，非稳定 API
SCRIPT_PATH_RE = re.compile(r"Script file: (.+?\.js)")
TASK_ID_RE = re.compile(r"Task ID: (\S+)")

async def run_agent(prompt: str, options: ClaudeAgentOptions) -> dict:
    """通过 Agent SDK 流式运行查询并打印精简日志。
    返回包含最终结果文本、总花费以及（若触发了工作流）生成的编排脚本路径的字典。
    """
    info = {"result": None, "cost_usd": None, "script_path": None}
    last_tool_count = 0  # 节流控制：避免进度日志刷屏
    started = time.monotonic()

    async for msg in query(prompt=prompt, options=options):
        if isinstance(msg, AssistantMessage):
            for block in msg.content:
                if isinstance(block, TextBlock):
                    if narration := block.text.strip():
                        print(f"\nClaude: {narration.splitlines()[0]}")
                elif isinstance(block, ToolUseBlock):
                    if block.name == "Workflow":
                        script = block.input.get("script", "")
                        n_lines = len(script.splitlines())
                        print(f"\n[Workflow tool] Claude wrote a {n_lines}-line orchestration script")
                    else:
                        print(f" -> {block.name}")

        elif isinstance(msg, UserMessage):
            blocks = msg.content if isinstance(msg.content, list) else []
            for block in blocks:
                if not isinstance(block, ToolResultBlock):
                    continue
                text = block.content if isinstance(block.content, str) else str(block.content)
                if match := SCRIPT_PATH_RE.search(text):
                    info["script_path"] = match.group(1)
                    task = TASK_ID_RE.search(text)
                    task_id = task.group(1) if task else "?"
                    print(f"[Launched] Workflow running in the background (task {task_id})")

        elif isinstance(msg, TaskProgressMessage):
            # 进度每几秒推送一次；每新增约 8 次工具调用打印一行摘要
            tools = msg.usage.get("tool_uses", 0)
            if tools - last_tool_count >= 8:
                last_tool_count = tools
                tokens = msg.usage.get("total_tokens", 0)
                seconds = msg.usage.get("duration_ms", 0) / 1000
                print(f" ... {tools:>3} agent tool calls | {tokens:>9,} tokens | {seconds:>4.0f}s")

        elif isinstance(msg, TaskNotificationMessage):
            print(f"[{msg.status.capitalize()}] {msg.summary}")

        elif isinstance(msg, ResultMessage):
            # 后台工作流会产生多轮 ResultMessage，保留最后一轮作为最终结果
            info["result"] = msg.result
            info["cost_usd"] = msg.total_cost_usd

    cost = f" | ${info['cost_usd']:.2f}" if info["cost_usd"] is not None else ""
    minutes = (time.monotonic() - started) / 60
    print(f"\n=== Run complete in {minutes:.1f} min{cost} ===")
    return info

def show_script(info: dict) -> None:
    """展示本次运行中 Claude 自动生成的 JS 编排脚本。"""
    path = info.get("script_path")
    if not path or not Path(path).exists():
        print("No workflow script was generated in this run.")
        return
    display(Markdown(f"```javascript\n{Path(path).read_text()}\n```"))

def workflow_options() -> ClaudeAgentOptions:
    """构建面向 OrbitCart 工作区、启用了 Workflow 工具的配置。"""
    return ClaudeAgentOptions(
        cwd=str(WORKSPACE),
        model=MODEL,
        allowed_tools=["Read", "Write", "Edit", "Glob", "Grep", "Workflow"],
        permission_mode="acceptEdits",
        max_turns=40,
        setting_sources=[],  # 保持示例自包含，不加载本地用户/项目的 Claude Code 配置文件
    )

````

## 6. 实战：四阶段“扇出 + 对抗式复核”事实核查

业务背景是：法务团队要求 `investor_update.md` 里的每一条声明都必须能追溯到原始文档，否则不予签发。

如果交给单个 Agent 顺着查完 10 条声明，所有原始文档会不断堆进同一个上下文里，通常查到第 7 条时注意力就开始下降；而且在 prompt 里写“请仔细复核”只是一句软约束，上下文一紧很容易被跳过。

因此，我们用工作流把验证过程固化为四个结构化阶段：

```
flowchart TB
    A["Phase 1: EXTRACT<br/>1 个 Agent 读取草稿，提取 10 条结构化声明"] --> B
    B["Phase 2: VERIFY (parallel 扇出)<br/>10 个 Verifier 并发运行，各自在干净上下文中核对 sources/"] --> C{"JS 代码过滤<br/>零 Token 成本"}
    C -->|"confirmed (待确认)"| D["Phase 3: SKEPTIC (对抗复核)<br/>每条确认项配 1 个 Skeptic 尝试推翻原结论"]
    C -->|"contradicted / unverifiable"| E
    D -->|"维持 confirmed 或翻转为 contradicted"| E["Phase 4: REPORT<br/>1 个 Agent 汇总表格与待修复清单，返回最终报告"]

```

> **工程笔记：写工作流 Prompt 的心法**
>
> 注意观察下面这段 `FACT_CHECK_PROMPT`——它花了很大篇幅描述**工作的结构（Harness）**，而不仅仅是业务目标本身。使用动态工作流时，你在 prompt 里描述的骨架越清晰，Claude 生成的编排脚本就越贴合你的预期。

```
FACT_CHECK_PROMPT = """\
Use a workflow to fact-check the draft investor update at investor_update.md against
the source documents in sources/.

Structure the workflow exactly like this:

1. EXTRACT: one agent reads investor_update.md and extracts its ten numbered
   highlights as structured output (claim number, claim text). Keep the draft's own
   numbering 1-10 and treat each numbered highlight as exactly one claim, even when it
   bundles two figures.

2. VERIFY: one agent per claim, running in parallel. Each verifier reads the source
   documents in sources/ and returns a verdict as structured output:
   - "confirmed" if a source directly supports the claim (quote the supporting line)
   - "contradicted" if a source conflicts with it (quote the conflicting line and
     state the correct figure)
   - "unverifiable" if no source covers it
   Verifiers must quote the exact lines they relied on. Pay attention to subtle
   differences between what a source says and what the draft claims it says.

3. SKEPTIC: for every "confirmed" verdict, one skeptic agent re-reads the cited
   source and tries to refute the confirmation. If the skeptic finds the citation
   does not actually support the claim, the verdict changes to "contradicted".

4. REPORT: one final agent compiles a markdown fact-check report: a table of every
   claim with its verdict and evidence, then a summary of what must be fixed before
   the update can be sent. Return this report as the workflow result.

The working directory is already set to the folder containing these files. Refer to
every file by relative path (e.g. investor_update.md, sources/monthly_sales.csv) in
the script and in agent prompts; do not embed absolute paths.
"""

factcheck_info = await run_agent(FACT_CHECK_PROMPT, workflow_options())

```

### 运行日志解读

```
 -> Skill
[Workflow tool] Claude wrote a 79-line orchestration script
[Launched] Workflow running in the background (task wl0y94urk)
Claude: The fact-check workflow is running in the background (run ID `wf_1f07705a-65b`). It has four stages:
 ...   9 agent tool calls |    38,330 tokens |   12s
 ...  17 agent tool calls |    65,728 tokens |   19s
 ...  25 agent tool calls |    93,097 tokens |   27s
 ...  33 agent tool calls |   132,471 tokens |   35s
 ...  41 agent tool calls |   171,435 tokens |   43s
 ...  50 agent tool calls |   198,723 tokens |   52s
[Completed] Dynamic workflow "Extract, verify, skeptic-check, and report on claims in investor_update.md" completed
Claude: The workflow finished. Of the ten claims, four are contradicted, two are unverifiable, and four are confirmed (some with wording caveats). The skeptic upheld all four confirmations, so none were flipped to contradicted.

=== Run complete in 1.3 min | $0.60 ===

```

总共耗时 **1.3 分钟**、花费 **\$0.60**，10 条声明中精准识别出 4 条矛盾、2 条无法验证、4 条确认通过。

### 为什么 Skeptic 有时会比“标准答案”更严格？

在实际运行中，如果你的工作流对第 3、9、10 条也给出了质疑或标红，不必意外，这恰恰说明对抗式复核起作用了：

* **第 3 条（活跃客户增长至 12,400）**：调研报告确认了 12,400 这个数字，但没有任何材料给出 Q1 的基线，无法严格证明“增长（grew）”；

* **第 9 条（本季度上线 3 个新品类）**：媒体报道说的是“近期扩展（recently expanded）”，并没有写明一定发生在 Q2；

* **第 10 条（短暂的 5 月中断未丢失数据）**：确实零数据丢失，但 Skeptic 可能会挑刺——把将近 6 小时的结账降级称为“短暂（brief）”中断，在投资者沟通里是否恰当？

> **工程笔记：误报与漏报的不对称代价**
>
> 在法务/财务合规场景里，**偏严的误报**最多多花人工 1 分钟复核，而**偏松的漏报**代价则是损害公司在投资人面前的公信力。

## 7. 如何阅读与复用工作流编排脚本

运行结束后，可以调用 `show_script(factcheck_info)` 查看 Claude 写出的 79 行 JavaScript 编排脚本。每份动态工作流脚本都由同一套核心原语（Primitives）组合而成：

| 编排原语 | 作用说明 | 
| ----- | ----- | 
| `export const meta = {name, description, phases}` | 声明工作流名称、描述和阶段列表，进度界面按阶段对 Agent 分组展示 | 
| `agent(prompt, options)` | 拉起一个干净上下文的 subagent（只看得到传入的 prompt）。`options` 可设置 `label`、`phase`、用于结构化输出的 JSON `schema` 以及 `model` | 
| `parallel([...])` | 并发执行一批 Agent，并等待全部完成（类似并发编程里的 **Barrier 屏障**）后再进入下一步 | 
| `pipeline(items, stage1, stage2, ...)` | 让每个条目独立流过多个阶段（条目 A 已进入阶段 2 时，条目 B 仍可在阶段 1 执行，无需全局对齐等待） | 
| `phase("...")` | 标记后续拉起的 Agent 归属于哪个阶段 | 
| **原语之间的普通 JS 代码** | 过滤、去重、合并、循环等逻辑——完全确定、瞬间完成且**零 Token 成本**（例如只把 `confirmed` 的结果路由给 Skeptic） | 
| `return {...}` | 脚本的返回值会作为工作流结果回传给主会话 | 

这套设计带来了三个非常实用的工程特性：

1. **计划由代码强制执行**：Skeptic 一定会在 Verifier 之后运行，因为控制流就写在代码里，不指望模型靠记忆遵守指令。

2. **主会话上下文保持清爽**：所有中间判定和原文引证都留在脚本变量里，只有最终汇总报告进入主会话。

3. **脚本成为团队资产**：既然它是磁盘上的真实文件，你就可以审查、微调它，保存到项目的 `.claude/workflows/` 目录并提交到 Git，以后团队里的任何人或 Agent 都可以按名称直接复用同一套编排流程。

## 8. 决策指南与成本控制习惯

动态工作流位于复杂度曲线的顶端，绝大多数日常任务依然适合用更轻量的方案。选型时可以参考下表：

| 选用方案 | 适用条件 | 
| ----- | ----- | 
| **单 Agent** | 任务放得进单个上下文窗口，且不需要独立复核。**大多数任务属于这一类。** | 
| **普通 Subagents** | 需要少量专职角色（如研究员 + 审稿人），且主 Agent 需要根据中间结果动态调整计划。 | 
| **动态工作流** | 任务超出单上下文容量（多条目、多信源）、包含绝不能跳过的强制验证步骤，或流程本身需要反复复用。 | 

### 三个值得养成的成本控制习惯

1. **在 Prompt 中明确结构与模型分层**：你描述的骨架就是运行时执行的骨架——包括哪些环节需要复核、哪些机械环节可以路由给更便宜的模型。

2. **关注单次运行的实测花费**：全量复核的成本远高于不做复核，这个成本旋钮完全掌握在你的 Prompt 设计里。

3. **对数据规模保持清醒**：示例里只有 10 条声明和 4 份文档，所以 1 分钟多就跑完了；同样的脚本无缝支持几百条数据——脚本本身不在乎规模，但你的 Token 预算在乎。

### 清理实验工作区

```
# 如果还想查看生成的测试文件，可以先跳过这步
shutil.rmtree(WORKSPACE, ignore_errors=True)
print("Workspace removed.")

```

## 9. 总结与延伸阅读

* **何时选用**：超上下文规模、需结构化强制验证、需沉淀复用编排逻辑。

* **如何接入**：在 `allowed_tools` 放行 `Workflow`，在 prompt 中自然语言要求使用工作流，通过 `query()` 监听进度与结果事件。

* **核心原语**：`meta`、`agent()`、`parallel()`、`pipeline()`、`phase()` 搭配零成本的普通 JS 逻辑；除了本例的“扇出 + 对抗复核”，同样可以组合出流水线、锦标赛排名（tournament）和分诊队列（triage queue）。

* **沉淀复用**：将脚本存入项目的 `.claude/workflows/` 目录并纳入版本控制。

* **延伸方向**：

  * 将这套“提取 → 并行核查 → 对抗质疑 → 汇总报告”模板套用到自己的营销文案、合规报告或技术文档审计中；

  * 在 Claude Code CLI 中通过 `/workflows` 交互式观察运行并一键保存工作流；

  * 结合 Anthropic 工程博客 *How we built our multi-agent research system* 与 *Building Effective Agents*，进一步理解多 Agent 系统的收益边界与成本权衡。