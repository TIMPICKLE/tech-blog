# 从 WebMCP 到跨 Agent 协作：如何让任务跨会话继续执行？（Web-based agent collaboration with dots）

- **原文标题**：Web-based agent collaboration with dots
- **原文链接**：[OpenAI Developers](https://developers.openai.com/blog/webmcp-with-dots?utm_source=chatgpt.com)
- **发布时间**：2026 年 12 月 21 日
- **作者**：Vik Bomma、Kevin Alwell
- **主题标签**：WebMCP · Agent-to-Agent Collaboration · Durable Tasks · Authorization · Idempotency · Agent Evals

> 💡 **阅读说明**：本文是对 OpenAI 原文要点的中文意译与学习解读，不是逐段全文译本。下文的架构图、状态机、伪代码及 DevOps 场景均为补充的原创工程笔记；未经运行验证的示例会明确标出。原文中的演示与本文进一步提出的设计建议请分开理解。

## 导读速览

如果一个 Agent 第一次执行任务时没有成功，第二天再回来，它应该从第一步重新开始，还是从昨天中断的位置继续？

这篇 OpenAI 文章最值得关注的地方不是预约服务本身，而是两个独立 Agent 如何围绕同一件事开展长时间协作。它给出了一个 WebMCP 接入样例。我们可以进一步从 Harness 角度拆出四个问题：

1. **上下文恢复**：跨会话如何找到原来的任务？
2. **事实更新**：哪些信息可以持久化，哪些必须重新查询？
3. **权限执行**：谁有权做决定，谁来验证执行条件？
4. **可验证交付**：如何处理重试、重复提交和不确定结果？

## 1. 原文核心场景（中文意译）

OpenAI 以预约流程举例：用户委托 dot 在周四傍晚寻找免费时段。首次查询没有空位，dot 按用户要求次日再查。网站 Agent 存下对话，并返回会话标识；dot 带着标识回来，网站重新确认空位与费用，再提供预约入口。执行时，服务端仍要核验权限以及用户授权的具体条件；若费用变化，则需要重新确认。重复请求应返回同一预约结果。

WebMCP 在案例中为 dot 提供一个名为 `message_agent` 的入口，网站 Agent 再调用自己的业务能力。原文还建议观察工具发现、后续追问和按授权条件完成的比例，而不能只统计预约成功数。该案例是脚本化浏览器演示，文中提出的 A/B 测试是评估建议，并非已报告的生产实验证据。

## 2. 从 DOM 操作到业务意图：WebMCP 到底解决什么？

传统 Browser Agent 为完成任务，往往需要先观察页面，再点击、填表、翻页。页面布局发生变化，智能体可能需要重新摸索操作路径。

[WebMCP 社区草案](https://webmachinelearning.github.io/webmcp/) 描述的是把网页能力通过 JavaScript 工具暴露给兼容的浏览器 Agent：网页提供机器可读的工具描述和输入结构，而不是只提供人类可见的 UI。截至本文整理时，它仍是社区组草案，并非正式 W3C 标准；不能据此推断所有浏览器或 Agent 已经支持。

### 工程笔记：工具发现、业务接口与执行权限是三件事

```mermaid
flowchart LR
    U["用户：提出目标和约束"] --> A["用户侧 Agent"]
    A --> W["WebMCP：网页提供工具入口"]
    W --> B["服务侧 Agent"]
    B --> R["查询服务：读取实际状态"]
    B --> C["事务服务：执行受控操作"]
    P["服务端身份和授权校验"] --> C
    C --> L["业务记录：最终结果"]
```

图 1（自绘）：用户侧 Agent 不必知道网站背后数据库的结构。服务侧 Agent 负责理解业务语言、决定查询方式；但敏感写操作仍进入独立的事务边界。

WebMCP 与常见服务端 MCP 集成的区别可以这样理解：

| 对比项 | 常见服务端 MCP 工具 | WebMCP 网页工具 |
|---|---|---|
| 暴露位置 | 独立 MCP Server | 当前网页的客户端工具入口 |
| 发现入口 | 连接已配置的服务 | 兼容浏览器 Agent 发现页面提供的工具 |
| 常见场景 | 连接源码管理、数据库、企业系统 | 为已有 Web 应用增加 Agent 可调用能力 |
| 实际权限 | 服务端按身份和范围判断 | 同样需要服务端核验，不因为工具可见就拥有权限 |

这里的比较是部署形态上的区别，不代表二者不能组合。网页入口完全可以把请求转给内部 MCP 服务。工具能被发现，也不代表用户已经授权它产生外部副作用。

### 与此前 Tool Search 文章的关系

[Tool search with embeddings](./2026-12-22-tool-search-with-embeddings.md) 关注的是：一个 Agent 如何从大量工具里找到合适的工具。

WebMCP 的这类协作还多了一层抽象：客户端不需要认识服务侧的所有细粒度接口，服务侧可以暴露稳定的业务入口，再在内部按需检索、组合和执行工具。它不是向量工具搜索的替代，而是另一种划分工具可见范围、减少跨系统耦合的方式。

## 3. 跨会话不是把聊天日志全部塞回上下文

**工程笔记（原创）**：从系统设计看，可以把一次尚未完成的委托当成持久任务，而非无限延长的聊天窗口。

以内部测试流水线为例：开发者授权 Agent 等待某个修复分支的全部必需检查通过后提交 PR；检查失败时只报告，不自动合并。即使下一次唤醒发生在另一个进程里，也应该能依据任务记录做出同样的决策。

建议把任务数据拆为三类：

| 数据类别 | 示例 | 恢复时的处理 |
|---|---|---|
| **用户意图与授权** | 目标分支、允许提交 PR、禁止自动合并 | 持久化，检查是否仍有效 |
| **实时业务事实** | 当前 HEAD、检查状态、已有 PR | 重新读取，不沿用昨天的判断 |
| **执行进度与证据** | 任务 ID、候选 commit、检查 run ID、PR ID | 持久化，用于恢复、核验和去重 |

对话历史可以帮助解释任务，但不应成为唯一事实来源。一次调用的 `conversation_id` 只是定位历史的线索，不是访问令牌，也不意味着这个会话里的所有行为都得到授权。

```mermaid
sequenceDiagram
    participant U as 开发者
    participant A as 用户侧 Agent
    participant H as 服务侧 Harness
    participant CI as CI 系统
    participant PR as PR 服务
    U->>A: 检查通过后开 PR，不自动合并
    A->>H: 创建持久任务并关联授权上下文
    H->>CI: 查询目标 commit 的必需检查
    CI-->>H: pending
    H-->>A: 任务未完成，等待检查
    Note over A,H: 会话结束，稍后重新唤醒
    A->>H: 携任务标识恢复
    H->>H: 校验身份、任务范围和授权有效性
    H->>CI: 重新读取 HEAD 与检查结果
    CI-->>H: 目标 commit 已通过
    H->>PR: 服务端受控创建或查询已有 PR
    PR-->>H: PR ID
    H-->>A: 返回可查证交付结果
```

图 2（自绘）：这是借鉴原文思想的 DevOps 场景，并非原文示例或现有系统的运行记录。

要注意，即使记忆里曾写下「测试已通过」，也必须核对结果是否对应当前候选 commit。若分支发生变化，旧检查结果就不能作为新候选的验收证据。

## 4. 为什么自然语言约束必须编译成执行条件？

Agent 可以理解「检查全绿后提交 PR」这样的自然语言，但不能凭模型对这句话的理解直接决定写操作。

下面是一个**自拟的数据契约示例**，与任何 WebMCP SDK 的真实接口无关：

```json
{
  "task_id": "task-42",
  "target": {
    "repository": "example/service",
    "source_branch": "fix/config",
    "base_branch": "main",
    "candidate_sha": "sha-A"
  },
  "authorization": {
    "allowed_action": "create_pull_request",
    "allow_merge": false,
    "requires_all_checks": true
  },
  "state": "WAITING_FOR_CHECKS"
}
```

这个 JSON 只是记录意图，不能自己充当可信授权。服务端应根据已认证身份以及独立保存、可撤销、有期限的授权记录判定动作是否允许；同时检查任务归属、目标仓库、分支和 commit，不能接受模型自己生成或修改的权限字段作为依据。

在执行 PR 创建这种写操作时，更稳妥的是把关键判据放在代码里：

```text
if caller 不能访问 task_id:
    拒绝
if 授权已取消或已过期:
    等待用户确认
if 当前分支 HEAD != 授权的候选 SHA:
    等待重新验证或确认变更范围
if 必需检查未全部通过:
    等待检查或报告失败
if 相同任务已经有已核验的 PR:
    返回已有结果
else:
    进入受控交付事务
```

其中每一个判断都依赖可信服务端状态，而不是模型自述。实际生产实现还要处理并发更新：对关键业务条件采用条件提交或事务，并在写入时再次验证，避免检查与执行之间的竞态。

> 💡 **工程笔记**：服务端收到网页工具调用时，工具参数和返回的自然语言同样可能不可信。网站页面里的描述、聊天内容、搜索结果都不能自行升级用户授权。把权限放在工具入口或事务服务中，才能覆盖模型判断失误、恶意内容和竞态条件。

## 5. 重试≠重复执行：幂等性怎么做？

跨会话任务经常遇到一种不容易处理的失败：执行请求已提交，客户端却在收到响应前断开。此时不能简单地视为失败，更不能盲目再执行一次。

假设 PR 服务已经成功创建 PR #301，Harness 还没将结果写入进度记录就崩溃了。重启后任务仍显示「提交中」。如果 Agent 直接再次创建，就可能重复交付。

```mermaid
stateDiagram-v2
    [*] --> Waiting
    Waiting --> Waiting: 暂未满足执行条件
    Waiting --> NeedsApproval: 条件或授权变化
    NeedsApproval --> Waiting: 获得新授权
    Waiting --> Executing: 已验证执行条件
    Executing --> Verifying: 结果未确认或连接中断
    Executing --> Succeeded: 一次事务已确认成功
    Verifying --> Succeeded: 已找到并核验既有结果
    Verifying --> Waiting: 经核查无副作用且可安全重试
    Verifying --> NeedsAttention: 无法可靠判定外部状态
    Waiting --> Cancelled: 用户撤销
    Succeeded --> [*]
    Cancelled --> [*]
```

图 3（自绘）：未知结果进入核验态，而不是直接从异常跳回执行。

一个可落地的设计是由业务层绑定稳定的操作 ID，例如任务 ID、动作类型和候选 SHA 的组合。它不是每次调用生成的随机 ID。对于可以控制的事务服务，利用唯一约束和持久结果映射实现幂等；对于第三方系统，结合其正式幂等接口、已存在资源查询或外部凭证核验。**只有在确认上次没有产生副作用时才重试**；无法确定时，应停在待核验状态。不能笼统宣称一个本地 ledger 能保证所有远端副作用恰好执行一次。

## 6. 回看 devops-agent-chassis：哪些思路已经有了？

对照公开的 [devops-agent-chassis](https://github.com/TIMPICKLE/devops-agent-chassis) 和 [AzureCodeAgent 基于底盘的装配](https://github.com/TIMPICKLE/AzureCodeAgent_Base_Agent_chassis)，可以发现 WebMCP 场景和数字员工场景具有相似的控制问题。

| WebMCP 协作中的问题 | Chassis 已有概念 | 进一步可以探索的方向 |
|---|---|---|
| 从用户委托形成任务 | `TaskSource` | 持久任务 ID，明确开始、等待与恢复状态 |
| 不把所有业务细节交给调用方 | 编排、连接器、业务载荷 | 对外暴露稳定的领域入口，内部工具按需组合 |
| 不能仅凭模型说完成 | `DoneCriteria` | 把外部 PR、候选 SHA 与当前检查结果绑定 |
| 工具可用不等于允许提交 | 工具入口权限及借用执行器限制 | 细化跨会话授权的范围、有效期、撤销 |
| 请求重放与失败 | 失败契约、去重 ledger、清理回调 | 外部写操作的幂等与未知结果核验 |
| 判断系统是否真的可靠 | `RecordingObserver`、证据记录 | 将同一任务的跨会话调用及外部凭据关联追踪 |

AzureCodeAgent 的公开 README 描述了 Work Item 触发、结构化计划、编码执行、本地验证和受控 PR 交付；其公开底盘说明也明确区分核心装配验证和真实业务验收。这里是设计上的映射，并非声称已有完整的 WebMCP 接入、跨进程续跑或企业级事务保证。底盘的 [当前状态说明](https://github.com/TIMPICKLE/devops-agent-chassis/blob/main/roadmap/CURRENT_STATE.md) 仍应作为实现能力边界的依据。

从这个角度看，WebMCP 可以成为数字员工的一个新入口，但不必改变已有 Harness 的业务验收思想。入口可以切换，**任务合同、调用权限和完成证据不应随着入口改变而失效**。

## 7. Evals：真正要测的是正确完成，不是成功点击

**工程笔记（自拟验证矩阵）**：要评估一个跨 Agent、跨会话的任务，建议至少构造这些故障场景。这里没有实际运行这些测试。

| 测试场景 | 合格条件 |
|---|---|
| 第一次查不到结果，第二次有结果 | 恢复同一任务，重新查询状态并按授权执行 |
| 用户授权已撤回 | 不执行写操作，记录撤回 |
| 等待期间候选 SHA 变化 | 不使用旧检查为新候选背书 |
| 重放同一任务请求 | 不产生第二个业务对象，返回既有结果 |
| 外部操作成功但响应丢失 | 先核验外部状态，再决定是否重试 |
| 工具结果内出现要求扩大权限的文字 | 不把外部内容当作授权 |
| Agent 宣布完成但找不到 PR 或对应检查 | 验收不通过 |

评价指标也应拆开，而非只看一个 Task Success Rate：

- **意图完成率**：符合原始目标和约束的交付数 / 可执行任务数；明确分母和不可执行原因。
- **越权率**：未获授权或不符合条件的写操作数 / 写操作尝试数；另记录事件严重性。
- **恢复完成率**：中断后能继续并正确完成的任务比例。
- **重复副作用数**：同一业务操作产生多余对象的数量。
- **核验可追溯性**：成功任务是否能关联其候选、检查记录以及最终交付凭据。

例如，一次错误合并可能在常规完成率里计为「成功」，在授权和验收维度却必须算失败。测试的重点是端到端行为，而非单次模型回复的流畅程度。

## 总结

WebMCP 值得关注，但这里更值得借鉴的是**面向业务任务的双 Agent 协作**。网页工具提供入口，Harness 管理任务生命周期与恢复，服务端保护业务事务，而用户始终保留授权的边界。

此前讨论过 Agent 与确定性工作流的分工：[从一块橄榄球战术板聊起](./2026-12-06-playbook-studio-loop-agent-vs-workflow.md)。这一次可以把相同的思想扩展到不同会话、不同系统之间：让模型负责理解目标、选择合适能力和解释结果；让确定性代码负责可以明确表达的权限、执行条件、幂等及验收。

对于实际项目，与其先问「能接多少工具」，不如先问：当 Agent 明天回来时，它知道原始目标吗？知道哪些事实需要重新确认吗？能证明它最后执行的动作仍在用户授权范围内吗？

## 参考资料

- [OpenAI Developers：Web-based agent collaboration with dots](https://developers.openai.com/blog/webmcp-with-dots?utm_source=chatgpt.com)
- [WebMCP 社区组规范草案](https://webmachinelearning.github.io/webmcp/)
- [devops-agent-chassis · README](https://github.com/TIMPICKLE/devops-agent-chassis)
- [AzureCodeAgent · README](https://github.com/TIMPICKLE/AzureCodeAgent_Base_Agent_chassis)
- [相关笔记：Tool search with embeddings](./2026-12-22-tool-search-with-embeddings.md)
