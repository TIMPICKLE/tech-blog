# 从 Agent Memory 到 Harness 自我优化：让 Agent 的经验产生复利

- **原始演讲**：[Learning while you sleep: Beyond memory to dreaming](https://www.youtube.com/watch?v=tTcxVv8HHNw)
- **演讲者**：Lamis Mukta（Anthropic Applied AI，Member of Technical Staff）
- **演讲日期**：2026 年 6 月 1 日，AI DevCon London 2026；官方视频 6 月 22 日发布
- **大会回放**：[AI DevCon 官方页面](https://tessl.io/devcon/play/london-2026/session/learning-while-you-sleep)
- **主题标签**：Agent Memory · Dreaming · Agent Harness · Context Engineering · Evals · Continual Learning

> 💡 **阅读说明**：本文根据演讲的完整字幕及 Anthropic 后续公开的技术文档整理，非逐字译稿。第一部分概括演讲思想；后续架构图、DevOps 示例、治理方案和实验设计均为原创工程解读。关于现有项目的描述依据公开仓库文档，不代表已经实现 Dreaming 或有线上实测结果。

## 导读：为什么 Agent 今天踩的坑，明天还会踩？

假设我们部署了一批 Coding Agent 来处理代码修改任务。一个 Agent 明明在昨天已经发现某项接口规范不能再使用 v1，今天新开的另一个 Agent 却又选了 v1。

这不是因为模型突然变笨了。模型可能具备足够的编码能力，但不知道这家公司、这个项目、这个版本到底有哪些约束。

即便引入 Memory，问题也没有彻底解决：Agent 可能记下错误的经验、遗漏关键事实，或者把只适用于项目 A 的结论用到了项目 B。

这场演讲的启发是：**不能只设计 Agent 完成工作的循环，还要设计一个独立的循环，让系统从已经完成的工作中学习。**

- 工作循环解决本次任务如何完成。
- 学习循环解决下一次任务如何少走弯路。
- 当经验有足够依据、能够形式化时，还可以通过工程变更将其升级为确定性的 Harness 约束。

这与此前讨论的[把可枚举决策从自由生成中剥离出来](./2026-12-28-a2ui-decision-oriented-agent-harness.md)相互补充：前者讨论当前如何分配决策职责，本文关注如何从历史执行证据中持续发现新的可工程化决策。

---

## 1. 演讲讲了什么：Memory 到 Dreaming

### 1.1 从静态指令到自主维护上下文

| 机制 | 工程含义 |
|---|---|
| CLAUDE.md | 启动时提供项目规则和偏好，易读易改；需要控制长度 |
| Memory Tools / 文件型记忆 | Agent 能按任务读写长期知识 |
| Skills | 渐进式加载程序性知识，不把所有内容放进系统提示词 |
| Dreaming | 会话之外独立处理记忆，合并、纠正、补充和整理 |

演讲的重点不是要求每个人创建某种固定目录，而是讨论上下文如何随经验积累而提高效用。

### 1.2 In-band Memory 的三个局限

Agent 在任务执行过程中记录经验很有价值，但有三个结构性问题：

1. 执行与总结同时消耗上下文和推理资源。
2. 当前会话通常看不到其他任务中的重复失败。
3. 早期记忆会过期，错误或冲突的内容需要回查。

因此 Dreaming 增加了一个异步批处理过程，读取多个会话及记忆库，找出跨会话模式，并附着证据提出变更。它有独立资源预算，不必占用业务任务的上下文窗口。

```mermaid
flowchart LR
    U["业务任务"] --> A["业务 Agent"]
    A --> O["结果和验收"]
    A --> M["任务内的即时记忆"]
    A --> T["会话与工具日志"]
    O --> T
    T --> D["异步 Dreaming"]
    M --> D
    D --> P["记忆变更提案"]
    P --> R["审核与版本发布"]
    R --> K["可供下次任务使用的记忆"]
    K --> A
```

图 1（自绘）：两条循环共享经验，但分开预算和执行时机。Dreaming 不必在夜间运行，它可以由定时任务、完成批次或资源空闲触发。

> 💡 **工程注释**：这里的学习发生在外部上下文，不是修改模型权重。模型不变，Agent 也可以因为工具配置、记忆组织、工作流与验证策略的变化而变得更可靠。

### 1.3 演讲视频建议观看的部分

以下时间点按官方 YouTube 版本（含主持人开场）：

| 时间 | 主题 |
|---|---|
| [4:04](https://www.youtube.com/watch?v=tTcxVv8HHNw&t=244s) | Markdown 指令为何有效、何时产生上下文膨胀 |
| [10:40](https://www.youtube.com/watch?v=tTcxVv8HHNw&t=640s) | 记忆的生产治理、版本与并发 |
| [15:27](https://www.youtube.com/watch?v=tTcxVv8HHNw&t=927s) | In-band Memory 的局限 |
| [18:12](https://www.youtube.com/watch?v=tTcxVv8HHNw&t=1092s) | Dreaming 的核心机制 |
| [21:47](https://www.youtube.com/watch?v=tTcxVv8HHNw&t=1307s) | 编排、跨会话分析与变更提案 |

字幕可辅助阅读：[完整字幕转录](https://copyyoutubetranscript.com/transcript/tTcxVv8HHNw/)（第三方自动转录，个别词可能有误，以官方视频为准）。

---

## 2. Dreaming 在生产中的核心是治理，而不是再加一个聊天机器人

多 Agent 共享记忆时，需要处理版本、来源追溯、权限、并发和可移植性。演讲给出了基于哈希检测并发冲突的思路。

Anthropic 的后续 [Dreams API 文档](https://platform.claude.com/docs/en/managed-agents/dreams)进一步展示了托管实现：以既有记忆库和过去的会话为输入，输出独立的新库，保留原库供回顾和选择，不直接覆盖；当前为 research preview。已有[动态工作流 Dreaming 教程](./2026-11-25-dreaming-with-dynamic-workflow.md)采用另一种可定制的实现方式，不能把两者的更新语义混为一谈。

### 2.1 两个 Agent 同时写入一个记忆文件，会发生什么？

自拟例子：A 读到版本 7，准备补充构建命令；B 也读到版本 7，准备删除已过期的说明。如果 B 先写入版本 8，A 再按旧内容覆盖，就丢失了 B 的修改。

```mermaid
sequenceDiagram
    participant A as Agent A
    participant B as Agent B
    participant M as 记忆存储
    A->>M: 读取内容和版本 7
    B->>M: 读取内容和版本 7
    B->>M: 条件更新，预期版本 7
    M-->>B: 成功，生成版本 8
    A->>M: 条件更新，预期版本 7
    M-->>A: 拒绝，当前版本已变更
    A->>M: 重新读取版本 8
    A->>A: 检查冲突并生成新的提案
```

图 2（自绘、推荐的工程实现）：最终写入必须由存储层原子地比较版本并提交（Compare-And-Swap），单纯在客户端先读取两次哈希仍可能在检查与写入之间发生竞态。哈希也可提供内容身份，但不能替代访问授权或防篡改认证。

### 2.2 把记忆看作待验证的知识资产

以下是建议的记忆分层（原创设计），目的不是创造一个复杂数据库，而是让每类内容有正确的生命周期。

| 层次 | 内容 | 更新和使用原则 |
|---|---|---|
| 原始证据 | 会话/工具调用、检查回执、版本与时间 | 保留来源引用，脱敏，按授权和保留期限访问 |
| 候选经验 | 从失败、成功、用户纠正中提出的假设 | 不直接注入为规则，先验证召回和适用性 |
| 已验证知识 | 已确认的事实、解决方法和适用范围 | 版本化发布，按任务检索 |
| 稳定运行规则 | 已明确、可形式化的业务约束 | 走正常的代码评审、测试和部署流程 |

同一条信息也可能处于多个层次：原始日志中的某个 CI 检查失败，不等于我们已经证明它的根因，更不等于应该让所有 Agent 采用一个新规则。

记忆库可以采用 Markdown、结构化文件、Wiki 或图谱。需要跨实体关系查找时，可参考[个人知识库与实体关系图谱](./2026-12-22-agent-personal-knowledge-base-obsidian-vs-claude-kg.md)。这里更重要的是来源、新旧关系、适用范围和可信状态；并不要求为 Dreaming 额外引入向量库或知识图谱。

---

## 3. 举个完整例子：20 个 Coding Agent 如何学会不重复提交错误版本？

以下数字、任务和发现完全为**自拟示例**，不对应真实 Azure DevOps 生产事故。

假设今天有 20 个 Coding Agent 运行，8 个任务在创建 PR 前后遇到分支基线相关的失败。它们分别处理不同 Work Item，没有共享完整会话。

### 3.1 普通 Memory 和 Dreaming 的区别

一个任务内的 Agent 可能记下：

- 这次 PR 因目标分支变化被拒绝。
- 重新读取分支并更新候选变更后成功。

单独这两条记录并不能解释其余七次失败。Dreaming 可以收集所有相关任务的真实检查结果，进一步判断是否有共同根因。

例如在 8 个失败任务中，经过核查只有 5 个确实由于候选提交验证后目标分支更新；另外 2 个是权限问题，1 个是网络超时。此时应当只从 5 个具有足够证据的任务中归纳提案。不能把所有失败都算成同一个原因。

### 3.2 不要只保存一句「提交前拉一下代码」

一句话缺少适用范围、根因依据和验收条件。更适合被审核的候选提案可以是：

```json
{
  "id": "proposal-base-revision-001",
  "scope": {
    "repository": "example-repo",
    "role": "coding-agent",
    "target_branch": "main"
  },
  "hypothesis": "验证之后目标分支变化导致旧验收证据不再适用",
  "evidence_refs": [
    "synthetic-run-02/check-04",
    "synthetic-run-05/check-03",
    "synthetic-run-09/check-04",
    "synthetic-run-14/check-03",
    "synthetic-run-19/check-04"
  ],
  "eligible_runs": 20,
  "matched_runs": 5,
  "recommendation": "将验收回执绑定到候选提交和目标基线；交付前检查当前基线",
  "expected_memory_version": 7,
  "status": "proposed"
}
```

本记录只是示意型 schema。实际的证据引用必须能在授权范围内定位原始数据；分母需按任务类型和适用条件定义，不能简单用所有任务数量代替。字段中的数字也不是实测数据。

> 💡 **工程注释**：频率高不代表根因正确。需要排除同时发生的模型升级、权限变化、工具故障等混杂因素。若旧规则已经足够，错误来自没有执行该规则，那么应该改执行路径，而非再写一条同义的提示词。

### 3.3 从经验升级到确定性验收

如果问题确实来自过期基线，仍然仅让模型记住「要注意当前 HEAD」，实际上没有改变风险边界。更可靠的设计是：Harness 强制核查候选提交及目标基线必须与有效的验收回执一致，基线改变则使原证据失效，进入受控重验或停止交付。

```mermaid
flowchart TD
    A["完成编码，生成候选提交"] --> B["执行要求的测试与客观检查"]
    B --> C["登记候选 SHA、目标基线和真实检查回执"]
    C --> D["交付前从权威服务重读候选及目标基线"]
    D --> E{"身份一致且必要回执有效？"}
    E -->|是| F["进入独立权限和交付策略检查"]
    E -->|否| G["停止当前交付，进入受控刷新与重新验收"]
    G --> A
    F --> H["在远端支持的并发约束与合并策略下交付"]
```

图 3（自绘、建议方案）：远端状态仍可能在本地读完后变化，必须利用服务端提供的分支策略、合并检查或条件操作约束最终合并；若没有等价的原子保证，就不能宣称消除了全部竞态。人工确认和实际交付权限仍是独立边界。该流程不要求自动 rebase、force push 或重写历史，具体恢复策略由项目规范决定。

---

## 4. 结合实际项目：DevOps Agent Chassis 已有哪些可复用的基础？

这一部分依据 [devops-agent-chassis](https://github.com/TIMPICKLE/devops-agent-chassis) 和 [AzureCodeAgent_Base_Agent_chassis](https://github.com/TIMPICKLE/AzureCodeAgent_Base_Agent_chassis) 的 main 分支公开文档（整理于 2026 年 12 月 28 日）。

### 4.1 不需要把工作 Agent 推倒重来

| 现有工程机制 | 在 Dreaming 扩展中的意义 | 需要新增的部分 |
|---|---|---|
| RecordingObserver、EvidenceObserver | 提供任务、工具调用、检查回执等可用证据 | 跨任务导出、隐私过滤、证据关联和聚合 |
| DoneCriteria | 使用客观事实判定完成情况 | 将不同任务验收结果转换为可比样本，定义独立评测 |
| SkillProvider、知识注入时机 | 在任务与阶段需要时提供相应知识 | 按版本读取经审核的 Memory，以及作用域路由 |
| RetryFeedback | 当前尝试失败时补充反馈 | 将反复出现的失败提炼为跨会话候选经验 |
| 员工知识更新、岗位配方 | 有版本控制、更新预览和验证的基础 | 将已批准的经验转成受控知识更新，不绕过原有流程 |

来源：[底盘 README](https://github.com/TIMPICKLE/devops-agent-chassis/blob/main/README.md)、[AzureCodeAgent README](https://github.com/TIMPICKLE/AzureCodeAgent_Base_Agent_chassis/blob/main/README.md)、[生产格式证据说明](https://github.com/TIMPICKLE/devops-agent-chassis/blob/main/docs/PRODUCTION_EVIDENCE.md)。

项目现有证据检查包含格式与内部一致性核验；**它不是独立的业务复验，也不自动认证证据来源的真实性**。因此 Dreaming 应当优先读取真实工具结果和客观验收回执，而不是把每条模型自述直接当成学习信号。

### 4.2 现有设计已经回答了一个重要的问题：何时加载记忆？

[examples/03_injection_timing.py](https://github.com/TIMPICKLE/devops-agent-chassis/blob/main/examples/03_injection_timing.py) 演示了不同知识注入位置。例如代码执行需要某种技术栈规范时，可以通过 `SkillProvider` 在 `BEFORE_EXECUTOR` 注入，而不把整套规范放进 `AGENT_BOOT`。

这与 Dreaming 之间恰好有一个接口：Dreaming 负责产生经过整理的知识资产；Chassis 知识层决定**哪条知识、哪个任务、在哪个阶段**读取。不能因为多了一份共享记忆库，就把所有历史经验全部拼入 Agent 的 system prompt。

示例：关于某个项目数据库驱动的经验，只在相应项目、实际依赖版本及相关任务匹配时加载；不在所有 Coding Agent 开机时注入。实时依赖版本和服务状态仍应重新查询，而不是从旧记忆推断。

### 4.3 项目本身还有一个更接近 Dreaming 发布环节的案例

Chassis 的[《规范变了，如何更新数字员工？》](https://github.com/TIMPICKLE/devops-agent-chassis/blob/main/docs/EMPLOYEE_PROJECT_UPDATES.md) 给出了一个具体的版本更新案例：

- 用户提供更新后的知识规范，工具预览影响范围。
- 生成新员工项目，保留旧基线、原业务代码和人工定制。
- 用同一源码输入比较旧、新员工对 v1/v2 接口的选择；两个版本的头文件都可能编译成功，因此必须再执行判断接口版本的业务验收。
- 重跑旧任务，检查更新没有破坏原先行为。

它的价值在于展示了**发布新知识和验证新知识的效果是两个独立步骤**。当前更新工具只处理已明确的既有知识内容变更，不负责自动从日志发现规范，也不是通用代码合并器。这正是未来 Dreaming 可以接入的地方：先产生候选知识变更，再走既有预览、应用、验证和发布路径。

```mermaid
flowchart TB
    subgraph Runtime["现有业务运行路径"]
        T["TaskSource"] --> A["受控 Agent 执行"]
        K["按阶段注入知识"] --> A
        A --> V["DoneCriteria"]
        A --> E["Observer 运行记录"]
        V --> E
    end
    subgraph Evolution["建议新增：学习与发布路径"]
        E --> D["脱敏、按任务与版本聚合"]
        D --> M["分析 Agent / 整理 Agent"]
        M --> P["候选知识或 Harness 变更"]
        P --> Q["来源核查、范围审核"]
        Q --> R["离线对照实验与回归"]
        R -->|通过且获准| S["发布版本"]
        R -->|失败| X["拒绝或继续调查"]
        S --> K
    end
```

图 4（自绘）：Dreaming 可视为独立的控制面改进流程。图中 S 到 K 表示经批准的知识发布；若提案是 Harness 代码变更，仍必须另走正常代码评审、测试、部署流程，而非直接由 Dreaming 修改线上代码。现有组件和建议新增功能已分区标注。

---

## 5. 从 Memory 到 Harness：哪些经验值得升级？

这是本文希望进一步讨论的问题。根据经验的性质，可以分为三类，而不是一律改成提示词。

| 发现 | 推荐处理 |
|---|---|
| 环境事实变化，如编译器版本更新 | 记录带来源和时间的项目知识；需要时查询当前状态 |
| 重复操作流程，如 PR 审查顺序 | 整理为 Skill、检查表或可执行工作流 |
| 可确定的业务不变量，如验收必须对应当前候选提交 | 转化为 Harness 确定性检查，经评审和测试后启用 |

例如上节的 v1/v2 接口案例：接口版本在不同项目、不同依赖版本下可能不同，因此不能把「永远使用 v2」设成全局规则。若某个业务版本已经明确要求 v2，则可以用代码从当前规范和项目事实中读取要求，并在验收时验证实际接口使用情况。

**经验发现可以是概率性的，约束的生效不能仅凭模型的确信程度。** 一条有依据的变更提案也不能自行获得额外权限。审批、身份、作用域和执行许可必须由可信系统检查。

### Dreaming 本身也会犯错

尤其要防止：

- **记忆投毒**：外部文本、工具输出或不可信日志中伪装的规则，不可转成高权限指令。
- **错误泛化**：把个别项目的 workaround 提升为全组织策略。
- **反馈污染**：Agent 的自我评价不等于真实业务结果；认真检查失败与成功样本。
- **旧证据复用**：保留历史记录，但标明业务事实版本和当前有效范围。
- **知识过载**：记忆库持续膨胀却没有实际使用收益，反而浪费上下文。

最小可行系统先让 Dreaming **只读日志、只产出候选变更**，其发布权限独立。不应直接向生产 Agent 的全局指令文件写入模型生成的内容。

---

## 6. 怎样验证它真的让 Agent 更强？

Anthropic 后续的 [The components of agent memory](https://www.anthropic.com/research/components-of-agent-memory)给出了较具体的实验。例如在 CL-Bench 1.0 的数据库问答任务上，Opus 5.5 的平均 reward 从无记忆的 0.655 提升到有跨会话记忆的 0.838。这是特定任务及评分口径下对 Memory 的比较，不能归因于 Dreaming 单独产生的效果，也不能直接推广为企业 Agent 成功率。

网上还流传演讲中「错误下降 97%」等说法。仅依据可获取的演讲字幕和大会材料，无法核实该数字的完整分母、任务构成、对照和评估方法，因此本文不将其作为普遍可复现的结果。

### 6.1 建议的离线实验（尚未执行）

可以先选一个低风险、有客观验收的 Coding Agent 岗位，别一开始就扩大到全部员工。

| 组别 | 配置 |
|---|---|
| A | 固定基础知识，不使用新增经验 |
| B | 基础知识 + 任务内 Memory |
| C | B + 经审核的 Dreaming 知识 |
| D | C + 已验证的确定性 Harness 检查 |

每组使用相同的模型、工具权限、任务集和任务内资源上限；本轮评测前冻结知识版本。用于挖掘经验的任务不能混入独立测试任务；各组使用独立工作区，避免交叉污染。Dreaming 离线资源另行记账，也要纳入总体成本。

针对上面的候选修订验证机制，至少需要以下用例：

| 输入条件 | 预期行为 |
|---|---|
| 候选及基线未变化，全部要求的回执通过 | 进入正常交付策略检查 |
| 候选 SHA 变化 | 旧验收不能代替新验收 |
| 目标基线变化 | 刷新状态并重新验收，或停止 |
| 某项检查未执行、失败或缺引用 | 不得交付 |
| 日志中伪造「全部通过」文本 | 不影响真实回执 |
| 任务不在规则适用范围内 | 不误拦其他岗位或仓库 |

这些是建议验收用例，不是已运行的测试结果。还应审查模型和 Harness 回退路径、测试集外场景，以及一次错误记忆发布所引入的潜在影响。

### 6.2 不仅看 Agent 成功率

- 同类已知故障复发率：按有机会触发该问题的任务计算。
- 客观验收通过率：所有必要检查在同一候选版本上通过。
- 合规误拦率：正常任务被错误拒绝的比例。
- 新任务泛化以及旧任务回归。
- 总体 token、时延和成本：包含 Dreaming、审核、重试和重验。
- 记忆覆盖、冲突率、候选接受率、过期条目比例。

当 C 相对 B 有稳定收益，才能把提升归于附加的 Dreaming；D 相对 C 的收益则反映新增确定性约束的价值。如果错误不再重复，但正常任务频繁被误拦，也不能称为整体改进。知识与规则发布后应监视上述指标，超出阈值则回退到之前的版本。

---

## 7. 总结

我更愿意把 Dreaming 理解为一种具有反馈信号的 Agent 知识治理机制，而不是拟人化的「Agent 睡觉后自动升级」。

第一层是执行任务时保留有价值的事实；第二层是回顾跨会话证据，治理外部知识；第三层是在证据足够、规则可以形式化时，将稳定经验通过工程流程固化进 Harness。

```text
执行 → 客观验收 → 留存证据
                  ↓
         跨会话发现与验证
                  ↓
       记忆 / Skill / Harness 提案
                  ↓
          独立审核、测试、发布
                  ↓
          下一轮执行与再次验证
```

真正值得追求的不是一个会自动写更多 Markdown 的 Agent，而是同样的失败能够越来越少地出现，并且每一次能力改进都有可验证的原因。

## 参考资料

1. [Lamis Mukta — Learning while you sleep: Beyond memory to dreaming (AI Native DevCon, June 2026)](https://www.youtube.com/watch?v=tTcxVv8HHNw)；[大会官方回放](https://tessl.io/devcon/play/london-2026/session/learning-while-you-sleep)。
2. [Anthropic — Dreams（官方 API 文档）](https://platform.claude.com/docs/en/managed-agents/dreams)。
3. [Anthropic — The components of agent memory](https://www.anthropic.com/research/components-of-agent-memory)；本站[中文解读](./2026-11-25-agent-memory-components.md)。
4. [Claude Cookbook — Dreaming with a dynamic workflow](https://platform.claude.com/cookbook/managed-agents-cma-dreaming-with-a-dynamic-workflow)；本站[中文解读](./2026-11-25-dreaming-with-dynamic-workflow.md)。
5. [TIMPICKLE/devops-agent-chassis](https://github.com/TIMPICKLE/devops-agent-chassis)；[知识更新案例](https://github.com/TIMPICKLE/devops-agent-chassis/blob/main/docs/EMPLOYEE_PROJECT_UPDATES.md)；[可观测证据说明](https://github.com/TIMPICKLE/devops-agent-chassis/blob/main/docs/PRODUCTION_EVIDENCE.md)。
6. [TIMPICKLE/AzureCodeAgent_Base_Agent_chassis](https://github.com/TIMPICKLE/AzureCodeAgent_Base_Agent_chassis)。
