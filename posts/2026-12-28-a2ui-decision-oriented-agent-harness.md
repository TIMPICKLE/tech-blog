# 从 A2UI 到 Agent Harness：把可枚举的决策从自由生成中剥离出来

- **原文**：[Using decision models with A2UI](https://developers.googleblog.com/en/using-decision-models-with-a2ui/)
- **原文作者**：Greg Spencer、Vishal Motwani（Google）
- **原文发布时间**：2026 年 12 月 21 日
- **主题标签**：A2UI · Decision Model · Agent Harness · Generative UI · Workflow · Evals

> 💡 **阅读说明**：本文不是 A2UI 的逐段译文，而是从 Google 的技术文章出发，讨论一个更通用的 Harness 设计原则。文中的架构图、企业协作示例和路由实验为原创工程笔记；官方方案、官方测试数据与本文提出的扩展设计分开标注。

## 导读：不是每个问题都值得让 LLM 做一次开放式生成

做 Agent 的时候，很容易习惯这样一种开发方式：给模型一大段工具说明、组件定义和业务规则，让它自己决定接下来该干什么，再把想法写成一段结构化 JSON。

这种方式很灵活。但如果我们仔细观察每一步，会发现有些决定并不需要模型自由发挥。

比如用户说：「帮我安排明天下午三点的项目会议。」

- 需要理解的部分：这是一个会议请求，而不是要求解释什么是会议。
- 可以做选择题的部分：应该展示会议卡片、日历还是普通文字？
- 已经有明确规则的部分：日期格式、时间区、必填字段与组件布局。
- 不能由模型决定的部分：是否有权邀请他人、是否真正创建日程、用户是否已经确认。

这四件事如果全部由同一个 LLM 在一段输出里完成，既不容易单独评测，也不容易定位错误。

Google 在 A2UI 的新实践中把其中一部分决策拿了出来。对 Harness 工程来说，这比 UI 本身更值得关注：

**把可枚举的决策从自由生成中剥离出来；把已有明确规则的决策进一步交给代码。**

---

## 1. A2UI 首先解决的是 Agent 如何把结果「呈现」给用户

[A2UI（Agent-to-UI）](https://a2ui.org/) 是一套开放协议。Agent 可以描述想呈现的界面，而客户端使用自己已注册的组件完成渲染。它不要求 Agent 每次写一段新的网页前端代码。

同样一个查询订单的请求，Agent 可以返回文本，也可以返回订单卡片，里面有状态、预计送达时间和查询按钮。

这里需要区分三个层次：

| 概念 | 作用 |
|---|---|
| **A2UI 协议** | 约定 Agent 如何把界面组件、数据和交互描述交给客户端 |
| **A2UI Express** | 一种适合 LLM 生成界面描述的紧凑表达方式，SDK 将其解析为 A2UI 消息 |
| **Decision Model 策略** | 改变界面描述的生成过程，把部分选择交给专门的决策接口 |

A2UI 并不负责一个任务应该怎样执行，也不是 MCP 或 A2A 的替代品。它关注的是人与 Agent 之间怎样进行结构化的界面交互，而 MCP/A2A 可以分别服务于工具接入和 Agent 间协作。

### 工程笔记：组件目录已经定义好的情况下，为什么还要生成布局？

假设一个企业助手有五种常用卡片：审批、任务进度、报告摘要、异常告警、查询表单。

LLM 若直接生成整个组件树，每次都要重新读取相关组件说明，安排布局、决定可选字段，并生成结构。Google 在原文中指出：在其测试的结构化界面里，在读取完整组件目录的方案中，单次生成约消耗 5,500 个输入 token（具体消耗依目录和请求而变化）。

其实大部分情况下，系统只需要回答几个问题：用户需要卡片吗？选择哪个模板？应该填入哪些业务字段？

```mermaid
flowchart TB
    subgraph Before["原有路径：自由生成界面描述"]
        direction LR
        U1["自然语言请求"] --> L1["LLM：读组件目录、选组件、排布局、写数据"]
        L1 --> P1["SDK 解析界面描述"] --> R1["客户端渲染"]
    end
    subgraph After["拆分后的路径：结构化决策 + 可复用模板"]
        direction LR
        U2["自然语言请求"] --> D2["决策模型：选呈现方式"]
        U2 --> L2["LLM 或提取器：提供内容"]
        D2 --> H2["Harness：判断阈值、选择模板、校验绑定"]
        L2 --> H2
        H2 --> R2["客户端渲染"]
    end
```

图 1（自绘、概念图）：上图的两条输入线表示职责分离，不代表 SDK 必定并发调用两个模型。常见路径可以只用决策/提取模型，也可以在路由前后调用 LLM；详见后文。

## 2. Decision Model 是怎样一种模型？

可以把自由生成和决策接口的区别理解为「作文」与「选择题」。

自由生成的问题是：

> 根据用户请求，生成一个交互界面。

决策接口的问题则可以拆成：

- 是否需要结构化界面？（是／否）
- 哪个模板合适？（审批／任务进度／报告／都不符合）
- 某个可选组件是否出现？（是／否）
- 哪个数据字段应该绑定到指定位置？（从候选字段中选）

A2UI 的实验性 SDK 使用带类型的问题批次（DecisionBatch），支持布尔选择、候选选项与评分，返回对应的概率。多个可独立判断的问题可以一起发给决策服务，后续依赖前一结果的问题则可以继续发起下一批。

以下是**自拟的数据示意**，不是 SDK 的请求或返回格式；概率也是人工构造的：

```json
{
  "context": "帮我安排明天下午三点的项目会议",
  "questions": [
    { "id": "needs_ui", "type": "boolean" },
    {
      "id": "template",
      "type": "choice",
      "options": ["meeting_card", "calendar", "none"]
    }
  ],
  "illustrative_answers": {
    "needs_ui": { "value": true, "probability": 0.98 },
    "template": { "value": "meeting_card", "probability": 0.96 }
  }
}
```

决策模型的关键特征是**输出空间有限、可以对每个问题单独检查和评测**，不是它必然比 LLM 小，也不是它绝不会出错。底层可以是专用分类/评分模型或满足相同接口的其他推理服务。结构化输出保证格式和候选范围，也不能保证语义正确。

> 💡 **注释：** 概率不是事实，更不是业务授权。0.96 代表模型对当前选项的信心（需要校准），不代表真实正确率一定是 96%，也不能用来批准一次敏感操作。阈值应由真实业务标注样本校准，模型换了也要重新验证。

## 3. 官方 A2UI 方案如何拆分五个隐含决策？

Google 的文章把原本隐藏在一次界面生成里的决定拆为五类。官方[技术指南](https://a2ui.org/guides/decision-models/)进一步给出了相应的可组合策略。下面是机制概览（中文转述）：

| 决策 | 对应模块 | 价值 |
|---|---|---|
| 是否需要界面 | DecisionCascadeRouter | 纯文字请求可以不加载组件目录 |
| 选择需要的组件 | DecisionCascadeRouter | 缩小生成上下文 |
| 选择页面布局 | DecisionFormat / 预注册模板 | 重用稳定布局，不必重写组件树 |
| 决定可选组件 | GatedTemplateEvaluator | 只展示有意义的附加内容 |
| 选择数据绑定 | ToolPointerBinder | 绑定到现有数据路径，减少模型重抄字段 |

实际使用中，LLM 仍可负责界面语义内容、标签与动作描述。组合路由策略与 DecisionFormat 时，常见模板路径只要求 LLM 产出简洁的内容块，而模板和绑定由后续策略合成；若用服务端宏，也可以仅提供参数，比如订单 ID，再由后端读取数据。不是所有路径都能省略 LLM。

```mermaid
flowchart TD
    U["用户请求"] --> Q["路由器：是否需要 UI、模板是否匹配"]
    Q -->|纯文字| T["常规文本回答"]
    Q -->|已知模板路径| D["LLM 生成内容块（部分场景用提取器）"]
    D --> M["DecisionFormat：选择模板、可选项和数据绑定"]
    M -->|足够可信且绑定有效| V["标准 A2UI 消息"]
    Q -->|不匹配或不确定| E["Express：保留必要的组件目录"]
    M -->|不确定| E
    E --> V
    V --> R["客户端组件渲染"]
```

图 2（自绘、简化的组合策略）：不是 SDK 的所有分支的完整实现。亦可以回退到纯文字。官方默认的模板匹配阈值是 0.7，但不同模型和实际请求分布需要重新校准。

原文中有个很直观的会议卡片演示：用户还没打完一句话，系统就能先展示会议模板，随着输入新增参与人、日期和视频会议要求，卡片逐渐填入信息。这是因为选择、提取和渲染分工明确，在该演示的已知模板场景下无需通用 LLM 逐个生成界面组件。

还有两种很有意思的使用方式：

- 已有文本 Agent 不用重写主提示词：在完成回答后，用 ProseSurfaceUpgrader 判断能否提取有意义的记录，并附上卡片。内容不足就保留文字。
- 用语义判断检查表单：比如会议议程是否和发布评审相关。这是柔性校验。日期格式合法、任务归属正确等硬规则仍应由代码检查。

截至本文整理时，相关的 a2ui-agent-experimental 是实验性 Python 扩展，部分策略仅接受 v1.0 组件目录；TypeScript、Dart 的 Agent SDK 尚不支持这一实验接口。因此不应该把演示直接等同为所有客户端都已经有现成实现。

---

## 4. 从生成式 UI 往外看：Harness 可以采用三层决策模型

**工程笔记（原创）**：我觉得这里真正可迁移的原则，是先按「不确定性来源」分解决策，再选择最合适的实现机制。而不是把所有调用 LLM 的地方机械地换成另一个模型。

| 层次 | 判断依据 | 合理实现 | 例子 |
|---|---|---|---|
| L0：规则层 | 已有明确事实、条件与规则 | if/else、状态机、schema、数据库约束 | 任务已取消，不再显示可提交操作 |
| L1：语义选择层 | 候选已知，但自然语言含义不确定 | 分类器、排序器、Decision Model | 判断用户要看报告还是进度 |
| L2：开放探索层 | 候选或解决方案无法穷举 | 通用 LLM、受控 Agent Loop | 分析未知线上异常，找到可能的排查路径 |

```mermaid
flowchart TD
    S["任务输入 + 可信业务状态"] --> A{"有明确业务规则能判断吗？"}
    A -->|有| C["L0：确定性规则"]
    A -->|没有| B{"候选范围是否已知且足够覆盖？"}
    B -->|是| D["L1：语义分类或排序"]
    D --> F{"分数通过校准阈值且候选有效？"}
    F -->|是| V["统一校验"]
    F -->|否| L["L2：开放式理解、探索或澄清"]
    B -->|否| L
    C --> V
    L --> V
    V -->|通过| O["返回结果或进入受控执行"]
    V -->|不通过| H["补充信息、回退或安全停止"]
```

图 3（自绘）：这是一种可以移植到 Harness 的选择顺序。权限检查、客观验收、执行事务属于横跨所有层的硬边界，不因为进入 L2 自由探索就失效。

比如 Tool Search 的场景，如果程序已经明确知道应调用哪个工具，直接调用合规工具；如果有多个语义相近的候选，用排序或决策模型缩小选择；如果候选都无法满足目标，让 LLM 重新规划、寻找新的能力。这里的低分回退是探索机会，不是扩大工具权限的理由。

这与之前的[编排器模式](./2026-12-16-orchestrator-pattern-plan-big-execute-small.md)有相通之处，但关注点不同：编排器模式强调模型之间的任务分工与成本；这里进一步讨论哪些决策根本不需要开放生成，甚至不需要任何模型。

## 5. 举一个完整例子：多 Agent 协作中的数据权限申请

以下为**自拟企业场景**，不对应真实生产系统或任何具体人员。

统计 Agent 接到需求，需要读取某个报告接口，但缺少访问权限。协作系统的任务服务返回了明确的状态和申请单标识。对于这种状态，最好直接由规则选择审批卡片，根本不用询问模型。

卡片看起来大致是这样：

```text
┌──────────────────────────────┐
│  数据访问申请                 │
│  任务：生成周报  T-42          │
│  资源：report_api             │
│  范围：read_only              │
│  状态：等待审批                │
│                              │
│  [查看申请]  [审批入口]        │
└──────────────────────────────┘
```

如果用户另一轮用自然语言问「这个员工现在干到哪了」，但系统不知道用户想看哪类展示，这时可以把有限的展示方式交给语义决策：任务进度、报告摘要、纯文字。已知任务状态和真实数据仍由任务服务提供，而非让模型凭聊天内容编造。

```mermaid
sequenceDiagram
    participant A as 统计 Agent
    participant H as Harness
    participant D as 任务服务
    participant U as 用户端卡片
    participant P as 资源授权服务
    A->>H: 缺少数据读取能力
    H->>D: 创建或查询权限申请
    D-->>H: 申请 ID、资源、范围、等待状态
    H->>U: 用固定模板呈现申请
    U->>P: 审批者提交决定
    P->>P: 核验身份、权限、范围、申请当前状态
    P-->>H: 返回可核验的授权结果或拒绝
    H->>P: 在实际访问时再次核验授权
    alt 授权仍有效
        H-->>A: 恢复任务，允许受限的数据访问
    else 未授权、撤销或条件不符
        H-->>A: 等待或停止
    end
```

图 4（自绘）：卡片展示的是申请，而不是权限本身。审批动作不能由决策模型执行，授权结果也必须由资源服务确认。从「按钮被点击」直接跳到「Agent 已拥有权限」，是另一个层次的错误。

与上一篇 [WebMCP 跨 Agent 协作](./2026-12-24-webmcp-agent-collaboration-with-dots.md) 连起来看：任务可以跨会话持久化，展示模板可以更换，但任务身份、授权范围和最终业务证据不能由界面或模型自行修改。这使 UI 层能够迭代，而不会把任务执行规则重新写进一份提示词里。

## 6. 一个最小可运行的 Harness 路由实验

为了不只停留在架构图，下面写一个不调用任何模型和外部服务的 JavaScript 示例。模型结果由测试夹具提供；我们验证的是**路由规则**，不是模型的真实判断能力。

```js
function choosePresentation(task, candidates, decision, threshold = 0.8) {
  // 业务事实来自可信任务服务，而不是模型的 JSON。
  if (task.state === "cancelled") return { kind: "text" };
  if (task.state === "waiting_permission") {
    if (!task.requestId || !task.resource || !task.scope) {
      return { kind: "clarify" };
    }
    // 已知业务状态直接映射，不浪费一次模型调用。
    return { kind: "template", id: "permission_request" };
  }

  // 只有无法通过固定规则处理的展示意图才采用语义决策。
  if (!decision || !candidates.includes(decision.id) ||
      !Number.isFinite(decision.score) ||
      decision.score < threshold || decision.score > 1) {
    return { kind: "fallback" };
  }
  if (decision.id === "none") return { kind: "text" };
  return { kind: "template", id: decision.id };
}
```

给定同样的规则层，我们可以替换不同 Decision Model 而不改变业务任务状态。以下八个小测试可直接与上面函数放在同一 JS 文件执行：

```js
const opts = ["progress", "report_summary", "none"];
const pending = {
  state: "waiting_permission",
  requestId: "r42",
  resource: "report_api",
  scope: "read_only"
};
const running = { state: "running" };
const cases = [
  ["已知待审批状态", pending, null, {kind:"template",id:"permission_request"}],
  ["缺少必要信息", {...pending, scope:""}, null, {kind:"clarify"}],
  ["合法的语义选择", running, {id:"progress",score:0.91}, {kind:"template",id:"progress"}],
  ["低置信度", running, {id:"progress",score:0.52}, {kind:"fallback"}],
  ["未注册模板", running, {id:"approve_all",score:0.99}, {kind:"fallback"}],
  ["无合适模板", running, {id:"none",score:0.95}, {kind:"text"}],
  ["已取消任务", {state:"cancelled"}, {id:"progress",score:1}, {kind:"text"}],
  ["非法分数", running, {id:"progress",score:1.5}, {kind:"fallback"}]
];
for (const [name, task, decision, expected] of cases) {
  const actual = choosePresentation(task, opts, decision);
  if (JSON.stringify(actual) !== JSON.stringify(expected)) {
    throw new Error(name + ": " + JSON.stringify(actual));
  }
}
console.log(cases.length + ' cases passed');
```

本例已在 JavaScript 运行时执行，八个测试均通过。结果只证明这八个构造输入的展示路由符合预期，不代表线上分类准确率或授权可靠性。具体说明：

- 已知的等待审批状态不需要分类模型；缺少申请数据时要求补全，不能生成虚假的可审批卡片。
- 低置信度、无效分数、未注册的模板均回退，而不是让模型自己发明新组件。
- 没有合适模板时可以回到文字；已取消的任务不能重新展示过期操作。
- 函数只返回展示方案，不调用业务工具，也不产生授权。

真实系统还需要字段类型、数据来源和可见范围的校验；需要权限变更时，必须由业务服务根据最新状态控制。候选列表本身也应该由 Harness 按场景和用户范围生成。本例刻意省略网络、模板渲染和权限事务，以便读者专注理解决策边界。

---

## 7. 回到 Playbook Studio 和 DevOps Agent Chassis

前阵子在 [Playbook Studio](https://github.com/TIMPICKLE/playbook-studio-web) 的识图复盘中，我讨论过[什么时候用 Loop Agent，什么时候写固定流程](./2026-12-06-playbook-studio-loop-agent-vs-workflow.md)。当时把「看懂图片」留给多模态模型，把几何旋转、坐标换算与数据校验交给代码。

A2UI 的案例可以看作这条思路在交互层的延伸：让 Agent 提供语义，让已有组件完成编排和渲染。如果设计师定义好了战术导入预览、错误提示、动画操作的常用模板，展示结果不必无约束地生成。但是否适合某种模板仍可能需要模型判断，且图像识别结果也不一定准确。不能将固定渲染误认为整个识图链路已经确定性。

在公开的 [devops-agent-chassis](https://github.com/TIMPICKLE/devops-agent-chassis) 中，已有一些可以对照的概念：

| 现有概念 | 可借鉴的扩展思路 |
|---|---|
| 编排层负责阶段、分支与路由 | 当分支已充分确定时走规则；对语义不明确的有限分支考虑可替换的决策接口 |
| TaskSource 定义任务入口 | 让任务状态和约束成为路由输入，而不是只读聊天 |
| 知识按生命周期事件和阶段注入 | 只把有关候选与决策证据交给当前判断 |
| RecordingObserver / 运行证据 | 增加候选集合、命中模板、置信度、回退路径的独立记录 |
| DoneCriteria 判定实际完成 | 拒绝把「选了某个模板」「模型报告完成」当成任务验收 |

这些是**设计映射和可探索方向**，并不是该底盘已经集成 A2UI 或 Decision Model 的声明。现有代码的能力应以仓库公开说明为准。

## 8. 不要只看 token 减少，如何验证它真的值得？

Google [原文](https://developers.googleblog.com/en/using-decision-models-with-a2ui/) 报告了两组作者测试数据：

| 测试 | 作者报告 | 可以得出的结论 |
|---|---|---|
| 16 个结构化界面 | DecisionFormat 与 Express 的通过率相同（均为 93.8%），前者输入 token 约为后者的 1/12 | 在该小规模结构化界面集合中，模板路径减少了模型读取的内容，并维持了报告的通过率 |
| Typeahead 中 30 个批次，每批约 5 道问题 | Jev 中位 113 ms，Gemini Decision 2 中位 317 ms | 展示专用批量决策的延迟，不能当作完整 Agent 回答的端到端速度 |

这些不是大规模线上流量实验，文章没有证明复杂任务一律可以减少 12 倍费用。输入 token、实际调用成本和端到端延迟是不同指标：决策批次、提取、模板维护和回退都有成本。特别是低模板覆盖的场景，额外分类步骤反而可能消耗更多时间。

工程上，我更建议做一个有明确对照的验证。先固定一份包含常见请求、长尾请求、多义请求和错误字段的测试集，然后以同一输入、同一业务工具和验收标准对比：

- A：原有 LLM 直接生成界面。
- B：规则优先、决策模型选模板、低信心回退。
- C：规则优先、同一通用 LLM 直接选择固定候选，作为简洁的对照，判断收益究竟来自任务拆分还是专用模型。

| 评测项 | 怎么测 |
|---|---|
| 路由正确率与覆盖率 | 对有标注的请求统计正确模板占比，并单列已知模板/无匹配场景 |
| 字段绑定正确率 | 校验字段是否来自对应的可信数据，尤其是 ID、日期、金额、权限范围 |
| 回退率与误接纳率 | 记录模型不确定时的回退；另外测量高置信度却选错的比例 |
| 端到端体验 | 报告首个可用界面和最终完成时间的 P50/P95、完整任务成功率 |
| 成本 | 合计所有模型与重试/回退调用；记录组件目录及模板维护成本 |
| 业务约束 | 错误或过期卡片以及重复请求都不能在业务服务中触发未授权操作 |

> 💡 **注释：** 这张表是原创的建议验证矩阵，尚未开展真实模型或线上 A/B 测试。若某类模板反复回退，首先分析用户意图与组件目录是否覆盖了真实需求，再考虑增加模板。对于分类准确率很高但业务风险不能容忍的场景，应该强化独立校验，而不是简单调高置信度阈值。

## 总结

A2UI 提醒我们：Agent 的接口不是只能在「全部写死」与「全部让模型决定」之间二选一。

模型要发挥理解和探索能力，但在候选已经可枚举时，没必要让它重新发明一个答案；在事实与规则都已经明确时，更没必要额外调用模型。与此同时，真正的业务权限和完成标准要独立于任何模型判断。

衡量一个 Harness 的好坏，不仅要看它支撑了多复杂的自主任务，还应该看它是否能以合适的方式处理大量不需要开放探索的普通决策。

以后设计一个 Agent 功能，可以先问三个问题：

1. 这个决定是否能直接由可信事实和明确规则得出？
2. 如果不能，它是否仍有一个可以约束、校准和测试的候选空间？
3. 只有前两种方式不够时，是否真的需要让 LLM 进行开放式生成或探索？

**把自由留给真正需要创造与探索的地方，把结构还给本来就有结构的地方。**

## 参考资料

- [Google Developers：Using decision models with A2UI](https://developers.googleblog.com/en/using-decision-models-with-a2ui/)
- [A2UI 官方文档：How to Use Decision Models with A2UI](https://a2ui.org/guides/decision-models/)
- [A2UI 官网与协议文档](https://a2ui.org/)
- [相关笔记：从一块橄榄球战术板聊起](./2026-12-06-playbook-studio-loop-agent-vs-workflow.md)
- [相关笔记：编排器模式](./2026-12-16-orchestrator-pattern-plan-big-execute-small.md)
- [相关笔记：基于向量嵌入的工具搜索](./2026-12-22-tool-search-with-embeddings.md)
- [相关笔记：WebMCP 跨 Agent 协作](./2026-12-24-webmcp-agent-collaboration-with-dots.md)
- [devops-agent-chassis · README](https://github.com/TIMPICKLE/devops-agent-chassis)
