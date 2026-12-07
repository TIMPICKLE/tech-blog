# 从一块橄榄球战术板聊起：什么时候用 Loop Agent，什么时候老老实实写流程？

![从手绘战术草图穿过确定性编译棱镜变为精准矢量战术蓝图](../assets/2026-12-06-neuro-symbolic-cover.jpg)

最近在做 AI 应用的人，大多会碰到一个纠结：一个新功能到底该做成 **Loop Agent**（给模型一套工具，让它自己在循环里想办法解决），还是用 **LangGraph 这类编排方式**（把步骤和状态先画清楚，再让模型填里面的空）？

前阵子我们在做一个美式橄榄球战术编辑器 [**Playbook Studio**](https://github.com/TIMPICKLE/playbook-studio-web) 时，正好踩进了这个问题里。做完之后回头看，同一个代码仓库里竟然同时跑着两套不太一样的 AI 架构。

这篇文章不聊太虚的概念，就顺着这个真实项目的改动过程，聊聊我们为什么在不同功能上做了不同的取舍，再把这件事放到业内几种常见的设计思路里对照一下，看看哪些做法换到别的业务里也能用得上。

---

## 一、从项目说起：同一个仓库里的两种做法

Playbook Studio 的核心是一块可以画战术、也能播动画的球场。每套战术里有 5 人或 11 人的站位坐标、跑动路线、预动（Motion）时间、阻挡目标和防守区域。因为要播动画，数据格式要求挺细的，比如路线起点和球员脚下的距离误差不能超过 `0.01`，不然校验通不过。

在这个项目里，我们先后做了两类 AI 功能：

### 1. 原先的文字改图助手：用了 LangGraph 的受控循环
教练可以直接打字，比如“把左侧 X 的路线改成 12 码 Post，再加一套 4–3 防守”。这类需求说法很多，每次要改的对象也不固定。

所以这部分我们用了 **LangGraph 的 `StateGraph`**（在 [assistant-harness.js](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/assistant-harness.js#L125) 和云端对位分析 [matchup-agent.mjs](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/server/matchup-agent.mjs#L164) 里），给模型配了 19 个工具。模型可以在循环里自己决定先查球员、再改路线、再出预览；我们在外层只加了几个保底规则——比如连续三轮没查到新信息就停下来，所有改动都得先预览、教练点确认才真正保存。

### 2. 新增的“传图生成战术”：没走原来的工具循环
后来来了个很实际的需求：教练手里有各种现成的图片，想直接上传、拖进来或者 `Ctrl+V` 粘贴，转成可编辑的战术页。而且图片来源挺杂的：
- Madden 游戏或数字软件导出的 2D 战术图；
- 教练在白板上随手画的草图（经常拍歪，或者是横着画的）；
- PDF 战术册，一页里面常常排着 2 到 9 张小图，需要全部认出来；
- 电视转播或者比赛实拍截图。这里有个很具体的要求：**如果实拍图上本来就没画战术线，只能还原球员站位，不能让 AI 顺手帮人猜几条路线出来。**

刚开始最自然的想法，就是把图片直接喂给原来的助手，让它自己调用 `player_add`、`route_add` 这些工具一点点画出来。但顺着流程一算，发现有几个挺实际的问题：

| 遇到的问题 | 如果直接走 Tool Loop 会怎么样 |
|---|---|
| **步数太多** | 一套 11 对 11 的战术有二十多个人加十几条线，逐个调工具要三十多步，既超过了原有单次 20 步的修改限制，来回多轮也慢、费额度。 |
| **一页多图会糊** | 一页 6 张小图的 PDF 直接缩成一张传给模型，每张小图太小，文字和路线折点都看不清。 |
| **图片数据太占地方** | 图片转成 Base64 动辄几百 KB，放进聊天上下文很快就会触发 `120KB` 的历史压缩，也会逼近后端数据库单行 `1MB` 的上限。 |
| **坐标稍微偏一点就报错** | 视觉模型估出来的坐标难免差几个像素，比如前锋挤在一起、线头没接上人，直接进编辑器会被校验拦下来。 |
| **靠提示词管不住脑补** | 就算提示词里反复写“没画线就别猜”，模型偶尔还是会按常见套路多画几条路线。对教练来说，凭空多出来的路线很容易误导人。 |

想明白这几点以后，我们决定识图这块不走原来的工具循环，甚至没引入 LangGraph，而是直接用原生 JS 写了一条四步走的固定流水线。

---

## 二、识图是怎么落地的：模型负责“看懂”，代码负责“算准”

整套识图逻辑拆在三个文件里：[vision-media.js](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/vision-media.js) 处理本地图片和 PDF，[vision-agent.js](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/vision-agent.js) 管流程和重试，[vision-compiler.js](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/vision-compiler.js) 负责把模型输出整理成合法战术。

```mermaid
flowchart TD
    IN["用户上传或粘贴: 图片 / PDF"] --> MEDIA["本地处理 vision-media.js"]
    MEDIA -->|"传 PDF 时再按需加载 PDF.js"| SRC["内存保留 2400px 原图画布"]
    SRC -->|"先发 1024px 整页缩略图"| SCOUT["步骤 1 · 整页定位: 找出全部小图框和类型"]
    SCOUT -->|"按从上到下、从左到右排好顺序"| CROP["步骤 2 · 从 2400px 原图逐张裁剪 <= 1400px"]

    CROP -->|"2D 战术图"| SP1["2D 图提示词"]
    CROP -->|"手绘白板"| SP2["白板提示词"]
    CROP -->|"转播实拍"| SP3["转播实拍提示词"]

    SP1 -->|"输出统一 JSON"| COMP["步骤 3 · 几何整理与校验 vision-compiler.js"]
    SP2 -->|"输出统一 JSON"| COMP
    SP3 -->|"输出统一 JSON"| COMP

    COMP -. "格式或校验出错 -> 带上报错重试 1 次" .-> REPAIR["单张重试"]
    REPAIR -. "重新校验" .-> COMP

    COMP -->|"通过 validatePlay"| UI["步骤 4 · 逐张预览 + 原图对比 + 一次撤销入库"]
```

回头看，这套做法之所以跑得比较稳，主要是把四件事拆分开了：

### 1. 先粗看整页，再本地切大图
一页有好几张小图时，我们不在服务器端硬扛，也不把低清图直接拿去抠细节。浏览器本地先把图片或 PDF 页面以 `2400px` 画在内存画布上，第一步只发一张 `1024px` 的整页图让模型标出所有小图的位置框（`bbox`）；拿到框之后，前端直接从 `2400px` 原画布把每张小图清晰地切出来，再并发去提取。省了不少 Token，小图也能看清。

### 2. 让模型说“人话坐标”，别让它自己做几何题
大模型很会认“这是四分卫、那张图进攻朝右”，但不擅长做精确的数学旋转或者透视换算。所以我们换了一种分工：
- **图是横着画的**：不让模型自己在脑子里旋转 90 度，而是让它照实报原图坐标，再补一个字段 `orientation: "right"`。旋转和开球线对齐统一交给代码里的 [`normalizeOrientationPoint`](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/vision-compiler.js#L44-L80) 来算。
- **转播画面是斜着拍的**：照抄屏幕像素肯定近大远小。我们让模型盯着草皮上的 5 码线和标线，像解说员那样报“在开球线后 5 码、偏右 6 码”，再由 [`broadcastYardsToBoard`](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/vision-compiler.js#L82-L89) 按固定比例尺换算成标准俯视图。

### 3. 底线规则写在代码里，不只靠提示词叮嘱
在 [`compileVisionPlay`](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/vision-compiler.js#L212-L276) 里有一段很直白的拦截代码：

```js
// 第二步看高清子图时的判断，可以覆盖第一步粗看时的猜测
const effectiveTelestrator = typeof raw.hasTelestratorRoutes === 'boolean'
  ? raw.hasTelestratorRoutes
  : hasTelestratorRoutes === true;

// 如果是普通转播实拍且没有画线，不管模型有没有多写路线，代码直接清空
const rawRoutes = (effectiveSourceType === 'broadcast_photo' && !effectiveTelestrator)
  ? []
  : (Array.isArray(raw.routes) ? raw.routes.slice(0, 100) : []);
```

这样一来，提示词负责尽量让模型理解规则，代码负责兜底——就算模型偶尔没听话多吐了几条路线，落地前也会被清空，同时在备注里提醒一句“画面没有转播画线，仅保留站位”。

### 4. 自动修小毛病，错了就局部重来一次
[`antiOverlapPlayers`](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/vision-compiler.js#L113-L148) 会把挤在一起的球员稍微推开一点，再把每条路线的起点自动贴回球员脚下（或者预动终点），保证数据一定能过编辑器的 `validatePlay()`。

如果一页 6 张图里某一张返回的 JSON 坏了，[`extractVisionDiagrams`](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/vision-agent.js#L461-L501) 会把具体报错信息带回去让模型重写一次；就算这次还是失败，也只跳过这一张，不耽误另外 5 张正常预览和导入。最后球场上还留了个**对比原图**的滑杆，教练自己拉一下对比原图和重建图，满意再点应用。

这种“大模型输出语义 JSON + 确定性代码做数学整理和校验”的组合，学术和工程上一般叫 **Neuro-Symbolic（神经 + 符号混合）**。名字听起来有点大，说白了就是：**让模型做它擅长的“看和理解”，让代码做它擅长的“算和把关”。**

---

## 三、往外看一步：这背后其实是几种设计观念的取舍

做完这套识图功能后，把仓库里新旧两套代码摆在一起看，其实正好对应了这几年大家一直在争论的一个话题：**Loop Agent（纯自主循环）** 和 **编排式流程（比如 LangGraph）** 到底该怎么选？

### 先理清一个误解：差别不在“用不用框架”，而在“谁决定下一步”

很多人一提到编排就想到 LangGraph，一提到自主就想到 Loop Agent。其实这两件事不能直接画等号：
- **LangGraph 本身只是一个图运行框架**。你完全可以用它画一个“模型 ↔ 工具”的双节点循环，跑出来的就是 Loop Agent（我们原来的 [`assistant-harness.js`](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/assistant-harness.js#L125) 其实就是这么用的）；
- 反过来，我们的识图管线 [`vision-agent.js`](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/vision-agent.js) **一行框架都没引**，全靠普通 JS 函数就写出了清晰的多阶段编排，反而更轻、没增加任何首屏加载体积。

LangChain 的创始人 Harrison Chase 在 ***What is a "cognitive architecture"?***[^1] 里讲过一个很清楚的说法：与其纠结框架名字，不如看你的系统在 **「自主度阶梯」** 上站在哪一级——从单次调用、固定链条、条件路由、带限制的状态机，一路到完全放开的自主智能体，核心区别就是**“下一步干什么”到底听代码的，还是听模型的**。

Anthropic 在 ***Building effective agents***[^2] 里也做了类似的划分：
- **Workflow（工作流）**：模型和工具按照**事先写好的代码路径**走，图的是稳定和可预期；
- **Agent（智能体）**：模型在循环里**自己决定流程和工具调用**，图的是能应对事先想不到的复杂情况。

OpenAI 的 ***A Practical Guide to Building AI Agents***[^3] 里的建议也很实在：如果一个问题用确定的流程就能解决好，就先别急着上复杂的自主 Agent（*"Otherwise, a deterministic solution may suffice"*）。

把这几种做法和我们项目里的真实模块对上号，大概是下面这样一条光谱：

```mermaid
flowchart LR
    subgraph L1["1. 固定流程 + 代码校验"]
        direction TB
        A1["控制权: 主要在代码手里"]
        A2["做法: 固定步骤 + JSON 输出 + 局部重试"]
        A3["本项目: vision-agent.js + vision-compiler.js"]
        A4["特点: 快、省钱、规则好守住"]
    end

    subgraph L2["2. 带护栏的状态图"]
        direction TB
        B1["控制权: 代码定范围，模型在里面选工具"]
        B2["做法: StateGraph + 有限循环 + 止损条件"]
        B3["本项目: assistant-harness.js / matchup-agent.mjs"]
        B4["特点: 能听懂各种改法，又不会乱改数据"]
    end

    subgraph L3["3. 纯自主 Loop Agent"]
        direction TB
        C1["控制权: 主要在模型手里"]
        C2["做法: 开放循环，自己规划、试错、调整"]
        C3["常见例子: 自主编程 Agent、深度调研 Agent"]
        C4["特点: 灵活度最高，但耗时和不确定性也更大"]
    end

    L1 -->|"步骤越来越难提前写死 -> 慢慢放权"| L2
    L2 -->|"需要开放探索 -> 继续放权"| L3
```

---

### 这两种思路背后的两股大观念

再往深里看，大家之所以会在这个问题上意见不一，其实是因为各自站在不同的经验背景里：

1. **偏爱 Loop Agent 的一派，常提到 Rich Sutton 的《苦涩的教训》（*The Bitter Lesson*）[^4]**
   Sutton 回顾 70 年 AI 历史，得出一个挺让人扎心的结论：人类花很大力气往系统里手写各种精巧规则，短期看确实管用，但长期总会被更通用的方法加上更强的算力超过。
   后来 **Shunyu Yao 等人（ICLR 2023）** 提出的 ***ReAct***[^5] 把这种思路带进了大模型：让模型在“思考 → 调工具 → 看结果”的简单循环里自己解决问题。现在很多好用的编程 Agent 都故意把外面的代码写得很薄，就是因为模型更新太快了——今天你费劲拆成七八步的流程，过半年新模型可能一步就做完了，太厚的外壳反而容易变成包袱。

2. **偏爱编排和校验的一派，更认同「复合 AI 系统」和「LLM-Modulo」**
   **UC Berkeley BAIR（Matei Zaharia 等人，2024）** 在 ***The Shift from Models to Compound AI Systems***[^6] 里指出，实际产品里想把效果做稳，靠的往往不是单个大模型闷头硬干，而是把模型、检索、代码工具和校验环节搭成一个整体。
   **Subbarao Kambhampati 等人（ICML 2024）** 的论文 ***LLMs Can't Plan, But Can Help Planning in LLM-Modulo Frameworks***[^7] 说得更直白：大模型很像人类的直觉反应，非常擅长给候选方案，但天生很难保证每一步都严密不出错。比较稳的办法是 **LLM-Modulo**：让模型负责出方案，再交给外部靠谱的验证器去检查，不通过就把具体原因退回去让它改。

---

### 做完项目后，我自己的一个折中想法

实际写完 Playbook Studio 的这两套代码后，我觉得这两派其实并不打架，只是管的事情不一样——关键是把 **“需要理解的部分”** 和 **“不能出错的规矩”** 分开看：

- **理解层尽量薄，顺着模型升级走**
  我们没有自己写传统图像处理代码（比如边缘检测、直线拟合）去认白板上的手绘线条。因为“看懂杂乱图片”本来就是多模态模型最擅长的事，而且以后模型越来越聪明，我们几乎不用改代码，识别效果就会自然跟着变好。
- **规则层尽量硬，不把底线赌在模型身上**
  坐标怎么旋转、码线怎么换算、动画引擎要求的 `0.01` 起点误差、实拍图没画线就不能猜路线——这些都是**数学和业务本身定死的事实**，不会因为换了更强的模型就变成可选项。用几十行确定的代码把它们拦住，省心得多，也更对用户负责。

---

## 四、平时选型时，问自己三个简单问题就行

以后做别的 AI 功能，也不用急着先挑框架，按顺序问自己三个问题，基本就能定下来：

1. **这个任务的步骤，我能不能提前画出一张清楚的流程图？**
   如果能画出来（比如识图、解析 PDF、整理票据），直接写**固定步骤 + 结构化输出 + 代码校验**就行，跑得快、好排查、也最省钱。
2. **步骤没法提前写死，但操作范围和风险边界清不清楚？**
   如果用户说法五花八门，但能做的动作就那么十几个，而且改错了麻烦（比如改战术、改业务表单），就用**带护栏的状态图**（像 LangGraph 这样），让模型在框里自己选工具，外层留好止损和人工确认。
3. **这是一个完全开放、边做边看才知道下一步该干嘛的任务吗？**
   如果是（比如给个模糊需求去修一个陌生项目的 Bug，或者做开放式资料调研），那就放心用 **Loop Agent**，把精力花在把工具接口写清楚、报错信息给明白上[^2]。

---

## 五、这套思路换到别的行业怎么用？

Playbook Studio 只是一个橄榄球工具，但里面的这套流程——**先粗看切分 → 让模型输出语义 JSON → 用领域代码做计算和校验 → 出错局部重试 → 给人对照原图确认**——换一个“领域代码层”，其实在很多场景都能直接套用：

| 业务场景 | 原始输入 | 模型负责看懂什么（输出 JSON） | 代码负责算什么、拦什么 |
|---|---|---|---|
| **1. 前端设计稿转页面** | 白板草图 / 网页截图 | 划分页面区块，识别导航、表单、卡片和大致排版关系 | 映射成团队的设计规范和标准栅格，不让模型手写零散的像素值 |
| **2. 户型图重建** | 中介户型图 / 手绘平面图 | 认出各个房间、墙体连接关系、门窗位置和标注尺寸 | 拉直墙体、让多边形闭合、把门窗贴回墙上，按尺寸重算面积 |
| **3. 多张发票批量报销** | 一页多张票据扫描件 / PDF | 先框出每张发票，再识别抬头、明细、税率和金额 | **绝不让模型心算**，代码重新累加明细和税额，对不上就直接标错或重试 |
| **4. 会议白板流程图** | 架构草图 / 业务流程图 | 认出每个方框的文字、连线的起点终点和箭头方向 | 自动做整齐布线、避免线条交叉，没画箭头的线不随便猜方向 |
| **5. 货架巡检 / 现场实拍** | 倾斜拍摄的货架或产线照片 | 分层切片，识别商品种类和相对位置 | 换算成标准陈列图，统计缺货率；被挡住看不清的地方老实标“未知”，不瞎猜数量 |

---

## 最后的一点感受

做完这次改造，我最大的体会是：**好的 AI 工程，往往不是“全部交给模型”或者“完全不信模型”，而是把每件事放回最合适的位置。**

大模型给了软件很强的理解和观察能力，但传统软件工程里的校验、几何计算、状态管理和撤销机制并没有过时。把模型当成一个很好用、但偶尔会手抖的搭档，该放手时放手，该用尺子量的时候老老实实拿尺子——这样做出来的东西，用起来才踏实。

---

## 参考资料与项目代码

### 参考文章与论文
[^1]: Harrison Chase (LangChain), [*What is a "cognitive architecture"?*](https://www.langchain.com/blog/what-is-a-cognitive-architecture), July 2024.
[^2]: Erik Schluntz & Barry Zhang (Anthropic), [*Building effective agents*](https://www.anthropic.com/research/building-effective-agents), December 2024.
[^3]: OpenAI, [*A Practical Guide to Building AI Agents*](https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/), 2025 / updated January 2026.
[^4]: Rich Sutton, [*The Bitter Lesson*](http://www.incompleteideas.net/IncIdeas/BitterLesson.html), March 2019.
[^5]: Shunyu Yao et al., [*ReAct: Synergizing Reasoning and Acting in Language Models*](https://arxiv.org/abs/2210.03629), ICLR 2023.
[^6]: Matei Zaharia, Omar Khattab et al. (UC Berkeley BAIR), [*The Shift from Models to Compound AI Systems*](https://bair.berkeley.edu/blog/2024/02/18/compound-ai-systems/), February 2024.
[^7]: Subbarao Kambhampati et al., [*Position: LLMs Can't Plan, But Can Help Planning in LLM-Modulo Frameworks*](https://arxiv.org/abs/2402.01817), ICML 2024.

### Playbook Studio 对应代码
- **固定流水线 + 几何校验（识图建战术）**：[vision-agent.js](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/vision-agent.js)、[vision-compiler.js](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/vision-compiler.js)、[vision-media.js](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/vision-media.js)、[api.mjs](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/server/api.mjs#L218-L274)
- **LangGraph 受控状态图（文字助手与对位分析）**：[assistant-harness.js](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/assistant-harness.js#L125)、[matchup-agent.mjs](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/server/matchup-agent.mjs#L164)
- **多协议图片适配与能力拦截**：[model-protocol.js](https://github.com/TIMPICKLE/playbook-studio-web/blob/main/web/model-protocol.js)
