# 用动态工作流构建知识 Wiki（Knowledge wiki with a dynamic workflow）

- **项目仓库**：[https://github.com/anthropics/claude-quickstarts/tree/main/managed-agents/knowledge-wiki](https://github.com/anthropics/claude-quickstarts/tree/main/managed-agents/knowledge-wiki)
- **所属项目**：`anthropics/claude-quickstarts` · `managed-agents/knowledge-wiki`
- **适用人群**：需要让智能体在“变化较慢的文档语料库”上反复回答复杂问题的开发者

> 💡 <strong>阅读说明（给入门 Agent 开发工程师）</strong>
>
> <em>本文是 Anthropic 官方 Quickstart 项目 managed-agents/knowledge-wiki 的完整中文翻译、项目结构拆解与工程注释（含项目原图）。正文中所有引用块 + 斜体（带有 💡【工程师解读】 标记）均为补充的架构解析与实战类比，帮助你理解如何把“大规模文档库”蒸馏成低成本、可溯源的 Agent 知识库。</em>

---

## 项目简介与核心架构

<em>一个面向智能体检索（agentic retrieval）的知识 Wiki——完整保留出处来源，也如实保留文档间的冲突。面向需要让智能体在变化较慢的文档集合上反复答题的开发者。作为一份实战教程：你可以先在内置的真实案例上从头到尾跑一遍，然后再指向你自己的文档语料库。</em>

![架构图](../assets/2026-11-25-knowledge-wiki-with-dynamic-workflow/fig-01.png)

*架构图：先通过动态工作流将文档语料一次性蒸馏构建为知识 Wiki，随后业务智能体以只读方式挂载 Wiki 并回答问题。*

这个 Quickstart 项目将整个文档语料库**一次性**读入并蒸馏为一个知识 Wiki——即存放在 <strong>Claude Managed Agents 记忆存储（memory store）</strong> 中的纯 Markdown 文件集合——随后所有问题都直接基于该 Wiki 作答。每一条事实都带有<strong>出处溯源（provenance）</strong>，不同文档之间的矛盾会被<strong>原样保留为冲突（conflicts）</strong>，而被新数据取代的旧数字也会被<strong>明确标注为已过时（superseded）</strong>。

当智能体直接去搜索原始文档时，每一个问题都要从零开始翻找，而且跨越多个文档的关联事实根本不存在于任何单一文档段落中。而有了知识 Wiki 之后：

- **小模型也能打出大模型的准度**：一个轻量模型（Claude Haiku 5.5）基于 Wiki 作答，其得分与一个大模型（Claude Sonnet 5.5）直接搜索原始文档相比**相差不到 1 个百分点**，但**单次问答成本仅约 1/15**！
- **比小模型自己搜原文更准**：相比轻量模型自己直接搜索原始文档，借助 Wiki 的得分高出约 **3 个百分点**。
- **明确的 ROI 回本点**：在基准测试中，一次性构建整套 Wiki 的平均成本约 <strong>$19</strong>（本 Notebook 记录的实际运行成本约 <strong>$16</strong>）；按基准数据计算，相比用大模型直接搜原文，大约回答 **240 个问题**就能收回建库成本。Notebook 会在你自己的运行中实时测算这些成本。

整个构建过程只需**一次 Managed Agents 会话**，运行<strong>一个由单条消息描述的动态工作流（dynamic workflow）</strong>即可完成。

这种架构模式适用于任何**变化较慢、但会被智能体高频反复查询**的语料库：企业并购尽职调查（M&A due diligence，即本项目的实战案例）、法律证据开示（legal discovery）、以及基于产品文档的技术支持等。

<strong>只想先阅读不想运行？</strong> Notebook 中的每一个代码单元格都保留了真实录制的运行输出，你可以直接从头到尾把它当作一份完整的实战案例来读，无需跑任何代码。

> 💡 <strong>【工程师解读 · 算清这笔账：为什么“预计算 Wiki”比“每次查 RAG”更划算？】</strong>
>
> <em>这是 Agent 系统架构里非常经典的 “离线预计算（Write-time Compute）换在线低成本（Read-time Efficiency）” 权衡：</em>

---

## 语料库说明（The corpus）

本项目的实战案例是一起真实的、已完成的私有化收购交易（take-private deal），使用从 **SEC EDGAR** 实时抓取的公开监管披露文件（仓库本身不包含这些文件，需通过脚本拉取）。此外，项目附带了两份明确标记为“合成（synthetic）”的小文件，用于模拟企业内部资料；其中一份给出了与公司官方财报口径不同的 EBITDA 估算值，方便你直观观察 Wiki 是如何将两个口径区分开并如实保留冲突的。

如果你想用**自己的文档**来构建 Wiki，只需将环境变量 `COOKBOOK_DOCS` 指向一个存放带出处标记的 `.txt` 文件的文件夹即可；辅助函数 `kw.normalize_any` 支持将 PDF、Word、Excel、PowerPoint 和邮件转换为纯文本。

> ⚠️ **安全提醒**：来自交易对手或外部的 Office 文件属于<strong>不可信输入（untrusted input）</strong>。请务必在隔离容器或可接受畸形文件风险的机器上执行格式转换，或者先用你信任的工具把它们转成纯文本。

---

## 仓库目录结构与核心文件（What's inside）

整个 `managed-agents/knowledge-wiki` 目录包含 **3 个子目录**（`assets/`、`example_data/`、`prompts/`）和 **16 个文件**（含 `.gitignore`、`CLAUDE.md`、`skill.md` 等），核心组件如下：

| 文件 / 目录 | 说明 |
|---|---|
| `distill_documents_into_knowledge_wiki.ipynb` | 核心教程 Notebook：从头到尾顺序执行即可完成全流程 |
| `prompts/` | 存放核心提示词：整合方法（`analyzer_system.md`、`organizer_system.md`，末尾均留有由 Notebook 动态填充的指令区块）、主控智能体提示词（`lead_system.md`，定义常驻规则与汇报格式），以及作为对照组的基线分析师提示词（`baseline_system.md`） |
| `utilities.py` | 辅助工具集：文件上传、会话导出、动态工作流跟踪与中止、平台执行记录核验、记忆库备份与导出、以及成本计费核算 |
| `build_manifest.py` | 查询 SEC EDGAR 并生成不同规模档位的文档清单（默认档位 `manifest_core.json` 为仓库内置的固定清单） |
| `fetch_data_room.py` | 按指定档位下载 SEC 披露文件，并将其转换为带出处时间戳的纯文本 |
| `fetch_real_deck.py` | 下载一份真实的董事会演示文稿（来自 13E-3 附件中的扫描版幻灯片）并保存为 PDF |
| `make_analyst_docx.py` | 生成标记为合成数据的 Word 版分析师备忘录 |
| `example_data/` | 内置的合成辅助文件（分析师备忘录、供应商 CSV 表格） |
| `manifest_quickstart.json` / `manifest_mini.json` / `manifest_core.json` / `manifest_standard.json` / `manifest_full.json` | 5 个不同规模档位的 SEC 文档清单 |
| `requirements.txt` | Notebook 和辅助脚本所需的 Python 依赖清单 |
| `CLAUDE.md` / `skill.md` | 供 Claude Code 快速理解项目并引导环境搭建的上下文与技能文件 |

---

## 工作原理（How it works）

整个流程分为两大阶段：

1. <strong>构建知识 Wiki（Build the wiki）</strong>：一次动态工作流运行会按以下流水线自动推进：

   - <strong>提取（Extractor）</strong>：将文档分批交给提取智能体，初步抽取出实体、事实、出处与待查缺口；
   - <strong>补缺（Resolver）</strong>：解析智能体专门攻克提取阶段标记出来的核心信息缺口（top gaps）；
   - <strong>整合（Consolidation）</strong>：由<strong>分析智能体（analyzers）</strong>对照原始文档核验已归档的内容，最后由<strong>整理智能体（organizer）</strong>对整个 Wiki 进行全局清理与索引完善。

1. <strong>基于 Wiki 提问（Ask it）</strong>：你的业务智能体以<strong>只读（read-only）</strong>权限挂载构建好的 Wiki，每个问题启动一次独立会话，并要求对引用的每一条事实都标明出处。

此外，Notebook 还会对照平台底层的线程记录来核验实际跑了哪些任务，实测“使用 Wiki”与“直接搜原文”的单题成本对比，并指引你结合 *Dreaming with a dynamic workflow* Cookbook，持续用业务智能体的新对话日志来保持 Wiki 的时效性。

> 💡 <strong>【工程师解读 · 对比上一篇 Cookbook，这里多了哪两个关键角色？】</strong>
>
> <em>对比《Dreaming with a dynamic workflow》（只有 Analyzer -> Organizer 两阶段），本项目的建库流水线升级成了 4 阶段流水线：Extractor（批量初提） -> Resolver（定向补缺） -> Analyzer（对照原文核验） -> Organizer（全局去重与建索引）</em>
>
> <em>为什么多了 Resolver（补缺者）？因为在真实文档库（如尽调数据室）里，第一遍分批扫文档时，Agent 经常会发现“A 合同里提到了一个附表 B，但我这批文件里没见到”或者“两个数字对不上”。专门设一个 Resolver 阶段去定向追查这些被标红的 Gap，能极大提升复杂多文档知识库的完整度！</em>

---

## 访问权限与环境要求（Access）

整个项目运行在 <strong>Claude Managed Agents（beta）</strong> 之上——它提供了记忆存储（memory stores）、智能体、会话和动态工作流能力，且对 API 组织账号默认开启（SDK 会自动携带 beta 请求头）。如果调用 `client.beta.agents.create` 返回权限错误，请联系你的组织管理员。

环境要求：Python 3.11+，以及官方 `anthropic` Python SDK 2.0+（`requirements.txt` 会自动安装）。

---

## 快速上手（Quickstart）

最快的方式是直接让 Claude Code 带着你完成环境配置：

```bash
cd managed-agents/knowledge-wiki
claude "walk me through setting up the knowledge-wiki quickstart"
```

或者按以下步骤手动运行：

```bash
pip install -r requirements.txt

export EDGAR_USER_AGENT="your-name your-email"  # SEC EDGAR 接口要求提供联系人标识

python3 fetch_data_room.py --tier=core   # 拉取 8 份披露文件、共 2.8 MB 文本：对应录制运行（或改用 --tier=quickstart）
python3 fetch_real_deck.py               # 可选：下载真实董事会扫描版 PPT（6 页，约 1 MB）用于测试 normalize 步骤
python3 make_analyst_docx.py             # 可选：重新生成仓库自带的 example_data/analyst_note.docx
# 全部 5 份 manifest 清单均已随仓库附带。build_manifest.py 仅用于从 EDGAR 刷新清单
# （会重写 quickstart、mini、standard 和 full，绝不改动 core）；如需运行请在 fetch 之前执行。

jupyter lab distill_documents_into_knowledge_wiki.ipynb
```

**认证方式**：遵循 Anthropic 标准凭据链——初始化客户端时无需传入凭据参数，它会自动按优先级读取环境变量或当前目录 `.env` 中的 `ANTHROPIC_API_KEY`、`ant auth login`（`ant` CLI 2.0+）配置，或 Workload Identity Federation。

**运行记录目录**：所有运行记录默认保存在系统临时目录下的私有文件夹中（Linux 下为 `/tmp/knowledge_wiki-<uid>/runs/`，仅当前用户可读，系统重启后通常会被清理）。如需长期保留，请设置环境变量 `COOKBOOK_RECORDS_DIR`。

---

## 成本、规模档位与已知工程权衡（Cost and tier expectations）

- **默认 core 档位实测**：包含 8 份披露文件、共 2.8 MB 文本，构建耗时 **23 分钟**，挂牌价总成本约 <strong>$16</strong>。
- **默认模型组合**：负责阅读文档的智能体均使用 **Claude Haiku 5.5**；主控智能体（lead agent）以及用于对比的“直接搜原文”基线分析师使用 **Claude Sonnet 5.5**。
- **预算保护**：只有 `core` 档位保留了录制输出。若切换到其他档位或你自己的文档目录，Notebook 会在真正构建前先打印挂牌价预估，若超出预算则自动停止。实际费用会随所选模型、语料规模和最新定价波动。

### 五种可选语料档位

| 档位 | 文档规模说明 |
|---|---|
| `quickstart` | 围绕该并购交易的 8 份简短披露文件（最快体验） |
| `mini` | 26 份披露文件，总文本量少于 `core` |
| `core`（默认） | 8 份核心披露文件（2.8 MB 文本），Notebook 录制版本 |
| `standard` | 37 份披露文件 |
| `full` | 交易窗口期内的全部 42 份文件（不含 `core` 中的 FY2022 年报） |

> 切换不同档位前，请先清空 `data_room/docs` 目录：构建流程会读取该目录下的全部文件，如果拉取脚本检测到旧档位文件存在则会中止。

### 两个重要的架构边界与工程权衡

- <strong>单文件体积上限（File size）</strong>：Memory Store 中单个文件的体积上限为 **100 KB**。在更大规模的语料库上，主公司的实体页（entity page）和风险预警页（`escalations.md`）会很快触及 100 KB 上限，此时必须将它们拆分为多个相互链接的子文件。
- <strong>共享页面的并发写覆盖权衡（Shared pages）</strong>：在本项目中，多个智能体会直接往共享实体页写入内容，因此偶尔会发生互相覆盖——在最繁忙的实体页上，**大约有 5% 的写入行会丢失内容**。官方明确表示**接受这一权衡**，因为把来自不同文档的数字汇总到同一张共享页上，才能让智能体一眼发现并标记彼此之间的口径冲突（disagreements）。

> 💡 <strong>【工程师解读 · 这就是高级工程思维：没有完美方案，只有“有意识的权衡”！】</strong>
>
> <em>还记得第一篇研究博客里的 Harvey LAB 合同实验吗？那里为了 100% 保留每份合同条款，把“多 Agent 写共享表（仅保留 72%）”改成了“一合同独立一页（100%）”。而在这个 Knowledge Wiki 项目里，官方却刻意允许多个 Agent 写同一个公司实体页，哪怕代价是繁忙页面有 ~5% 的并发覆写损失！为什么？</em>
>
> <em>作为一个入门不久的 Agent 开发工程师，学会问自己<strong>“我的业务场景最不能容忍哪种错误（漏细节 vs 漏冲突）？”</strong>，再决定文件拆分粒度，你就已经超越大多数只会套框架的新手了！</em>
