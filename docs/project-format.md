# 工程文件：一支片子的文件夹

OpenVideoHarness 做出来的每支片子是一个文件夹，这个文件夹就是它的工程文件，像 Word 的 docx、剪辑软件的工程文件那样：`bin/vh` 和 agent 读写它，客户端（OVH Studio，或者别的什么程序）打开它。这一篇是它的规范：文件夹里有什么、各种文件怎么读、客户端可以写什么、要数据找哪条命令，以及版本怎么升、怎么保持兼容。

一句话的边界：**客户端只是工程文件和 `bin/vh` 外面的一层壳。** 它要的数据都由文件和 `bin/vh … --json` 给出，终端里的 agent 拿到的是同一份；它自己只写下面"客户端写什么"列出的几类文件，别的改动一律调命令。`tools/` 下的 Python 模块不是接口。

## 文件夹里有什么

| 层 | 例子 | 谁写 | 能不能重建 |
|---|---|---|---|
| 身份 | `.ovh/project.json`：`{"version": 1, "id", "created"}` | `bin/vh new`、`bin/vh projects --assign` | 不能：id 随机、永远不变，搬文件夹也不变，客户端拿它认片子 |
| 项目锁 | `.ovh/packs.lock`，记录所用内容包及 HyperFrames 的版本和安装方式 | `bin/vh new`、`hf-init`、`components add`、`style apply` | 随项目保存，可用 `bin/vh pack verify` 核对。[项目锁](packs.md#项目锁) |
| 人写的文档 | `BRIEF.md`、`STORYBOARD.md`、`SCRIPT.md`、`NOTES.md`、`DECISIONS.md`、`REVIEW.md`、`PACKAGING.md` | 人和 agent | 不能；读法见下面"人写的文档怎么读" |
| 机器记录 | `shots.json`、`edit.json`、`out/review/gate-<n>.json`、`audio/timeline.<lang>.json`、`assets/ledger.json`、`out/versions/versions.json`…… | agent 和 `bin/vh` 的命令 | 大多不能；有 schema 的按 schema 写 |
| 产物 | `out/` 下的渲染、代理、缩略图、检查记录 | `bin/vh` 的命令 | 能（`bin/vh clean` 知道哪些能删） |
| 人的决定 | `.ovh/keeps.json`：人说要保留的部分（`bin/vh versions keep`） | `bin/vh versions keep`，带着人的原话 | 不能；结束的也留着 |
| 日志和历史 | `.ovh/activity.jsonl`、`.ovh/history/` | `bin/vh` | 不能，只追加 |

每一类文件的路径、格式、谁写谁读、何时必须有、版本字段叫什么、schema 在哪、怎么判断过期，只有一份机读的来源：`tools/artifacts.json`。`bin/vh artifacts spec [--json]` 打印它，`bin/vh artifacts list <项目> --json` 拿一支片子对着它查。其中 `made_by` 是 `app` 的几类由客户端写，`bin/vh` 只读。记录的 schema 在 `tools/schemas/*.schema.json`，各带好坏样例（`tools/schemas/fixtures/`）。

## 版本和兼容

- **格式版本**：`tools/artifacts.json` 的 `version`，现在是 1。`bin/vh version --json` 的 `format` 报它。只有删掉一类文件、给它改名、搬它的路径时才加一，同时 Core 给出迁移的办法。
- **每份记录的版本**：版本字段有两种拼法，已有的不改名，新文件一律用 `version`；每种文件用哪个，`bin/vh artifacts spec --json` 的 `version_key` 写着。
- **只加字段**：写的一方加字段不升版本；改了已有字段的意思，这类文件的版本加一。
- **读的一方**：不认识的字段一律放过；见到比自己新的版本，只读不写，并说清是哪个文件。
- **v0.10.0 体验版**：它 import 自己那份 `tools/`，这里改 Python 模块碰不到它；两边共享的是片子的文件夹，体验版的 Studio 用它自己的 v0.10.0 `bin/vh` 读写片子，agent 用这里的 `bin/vh` 读写同一支片子。所以改一类文件的写法之前，先想 v0.10.0 读到它会怎样（读的一方放过不认识的字段，这一条两边都守）。
- **命令的输出**也照这个规矩：`--json` 输出各有一份 schema（`tools/schemas/output/`），只钉必需的字段和类型。`tools/ci.sh` 每次真跑这些命令对着 schema 查，少了字段、改了类型都会红。
- **客户端握手**：客户端启动时跑一次 `bin/vh version --json`（`{"core", "commit", "format", "commands", "interface"}`），Core 比它要的旧，就照实说要更新什么，不要猜。`interface` 是 `tools/commands.json` 的一个整数：每加一条客户端可能用到的命令、子命令、开关或 `--json` 字段，它加一，只加不减（删掉什么、改了意思，是 `format` 或 `commands` 的版本的事）。客户端要几，就要求至少是几；没有这个字段的 Core 比 1 旧。1 是：读一支片子的数据的那几条（`artifacts read`、`status --light`、`--words`、`projects <项目>`、`review --body`、`--stage`、`--words`），加上写这台机器的设置、存删 API Key 的那几条（`settings set`、`settings mirror --no-chrome --json`、`settings keys`、`keys save`、`keys clear`，`settings --json` 的 `exports`）。
- **样例**：`tools/fixtures/review/` 是几支编出来的片子，覆盖下面每一种读法和客户端写回的反馈；Core 改读法时，旧客户端写下的东西也要照样读得懂。

## 人写的文档怎么读

表格按表头的**开头几个字**认列（中英文都行，英文不分大小写），列的顺序随意，多出来的列不管。读不出来时退回原文，不报错。`tools/project_reader.py` 照这些规则读，`bin/vh status`、`bin/vh review` 用的是同一份。

### BRIEF.md

| 位置 | 读什么 | 英文项目 |
|---|---|---|
| 第一行 `# BRIEF：片名` | 片名 | `# BRIEF: title` |
| `## Spec` 的 `- 键: 值` | 全部读出；常用的是 `Effort`、`Review language`（`zh` / `en`，审阅页和客户端用的语言；这一轮的 gate JSON 写了 `lang` 时以它为准，和 `bin/vh review` 同一条规则）、`Output`、`Watch on` | 同左 |
| `## Content` 的 `- 键: 值` | `Concept (one line)`、`Spine (one line)`、`Recurring motif`、`What the viewer should know/feel at the end`；`Specifics` 下面缩进的几条 | 同左 |
| `## Outline`（或 `## 大纲`）里的表 | 每段一行，见下 | `## Outline` |

大纲表的列：

| 列（开头是） | 用途 | 英文 |
|---|---|---|
| `#` | 段号；不写就按顺序编 | `#` |
| `段落` | **段名，按内容或阶段起**（"按下发送""信道编码与调制"） | `Segment` |
| `标签` | 可选的小标签，起承转合、幕之类 | `Tag` |
| `环节` / `阶段` | 可选，这一段讲的环节 | `Stage` |
| `时间` | `0–10 s`、`1:30–1:52`；时间条按它画 | `Time` |
| `小节` | `4–7`；没有"时间"列时，用配乐的节拍表换成秒 | `Bars` |
| `观众` | 观众看完知道 / 感到什么 | `Viewer`、`Takeaway` |
| `关键画面` / `画面` | 关键画面 | `Key visual`、`Visual` |

旧写法的段名"承 · 发出去"会拆成标签"承"和段名"发出去"。

### SCRIPT.md

第一张带 `字幕`（字幕稿）或 `旁白`（旁白稿）列的表。

| 列（开头是） | 用途 | 英文 |
|---|---|---|
| `#` | 条目编号，点评按它记 | `#`、`ID` |
| `段` / `段落` | 属于大纲哪一段：写段名或段号；对不上时按时间归段 | `Segment` |
| `时间` 或 `小节` | 同大纲 | `Time`、`Bars` |
| `术语` | 可选，术语卡上的词（`video-types/02` 的"术语卡"） | `Term` |
| `字幕` / `旁白` | 正文；读速按"这一条占的时间"粗算 | `Caption`、`On-screen`、`Narration`、`VO` |
| `画面` | 画面 | `Visual` |
| `素材` | NOTES 素材清单的编号（`#2 #4`） | `Facts`、`Source` |

### NOTES.md

- `## 素材清单` 里的表：`#`、`素材`、`类别`、`上屏说法`（可选）、`出处`。不再用的素材整格划掉 `~~…~~`（老写法"（关卡 ① 后不用）……"也认），事实核对页把它淡化、不给点评。英文：`## Material`，列 `#`、`Item`、`Kind`、`On screen`、`Source`。
- `## 待核实的事实` 里的 `- [ ]` / `- [x]`。英文：`## To verify`。
- `## 点子` 里的每条；其中写"同题的视频都长什么样：……"（或"常见的样子"）的那一条，立意模块放在素材清单下面。英文：`## Ideas`，`Videos on the same topic look like: …`。

### DECISIONS.md

- 表头以 `决定` 开头的表：`决定`、`谁拍板`、`状态`、`在哪看`（导演模式的账本）。英文：`Decision`、`Who`、`Status`、`Where`。
- `## agent 定的事` 下的每条 `- 日期 话题 · 定了什么 — 理由：… — 翻案：…`，中间可以有 `###` 小标题（分组）。**作废的整行划掉**，后面写原因：`- ~~2026-10-03 style · 夜色画面 — 理由：…~~（关卡 ① 后作废）`，客户端把它当成已经作废的，不再提供"翻案"。英文：`## Decided by the agent`，`— why: … — undo: …`。

### REVIEW.md

每个 `## ` 小节是一轮（"页面"那一行的日期，没有就是小节里第一个 `YYYY-MM-DD`，是这一关的日期，账本用它；`关卡 ②`、`Gate ②`、`gate 2`、`E2` 都认）：`- 原话（说明）："……"` 是人的原话，`- 定了：…`、`- 改了：…`（同一行写 `定了：A　改了：B` 也行）是之后的处理。只有空占位的小节（模板里还没填的关卡 ②③）和模板最后两节参考文字不算历史。标题以"暂停"开头、又没写"恢复"的小节，让这支片子算"暂停"。英文：`- Verbatim: "…"`、`- Decided: …`、`- Changed: …`，`Paused`。

### PACKAGING.md

平台那一行、`## 标题` 的表（`#`、`标题`、`类型`、`里面的数字或事实`、`核实`）、`## 封面` 的表（`#`、`画面`、`封面字`、`原图`、`信息流大小`）、「简介和章节」「署名」小节的 `- 键：值`，和「发布文案」下每个 `### 平台` 的标题、简介、标签（`tools/packcheck.py` 怎么读，这里就怎么读）。占位的 `{…}` 不算。交付模块用它。

### 镜头表：shots.json 或 edit.json

和 `bin/vh storyboard` 同一份（`tools/shot_source.py` 找它）。有剪辑表（`edit.json`，`engines/EDIT.md`）时读它的段，起止是解好的秒，段上的 `transition` 写成文字（`turn 0.8 s`）；剪辑表解不开时，原因写进 warnings。否则读 `shots.json`（格式见 `bin/vh storyboard -h`）：一个列表，或 `{"video", "note", "shots": [...]}`；每镜 `id`、`start`、`end`、`segment`、`label`、`reads`、`caption`、`transition`、`unsure`、`frame`。关键帧取 `frame`，没有就取 `bin/vh storyboard` 写的 `out/check/storyboard/frames/<id>.png`。分镜页播放的视频：`shots.json` 的 `video`，否则最新审阅页的 `animatic`，否则 `out/animatic.mp4`、`out/draft.mp4`。

### out/review/gate-<n>.json

和 `bin/vh review` 是同一份文件，字段见 `playbook/01-pipeline.md` 的"审阅页"（`include` 照样生效）。"这一轮"是 `bin/vh review <项目> <n>`（`bin/vh gate` 也一样）最后做的那一页：它每次把页名写进 `out/review/.current`，客户端也先读它；违反规则、没发出去的那一页照样写出来，但不写进 `.current`，这一轮还是正在外面的那一页；`out/review/.gate-<n>.refused.json` 记着它哪里违反规则，下一次发成功就删，`bin/vh status` 据此不把它算成发给了人。所以关卡 ② 之后回头出一页立意 `1b`、关卡 ③ 之后重定配音出 `E3b`、自己起名的 `final`，都会是"这一轮"。`.current` 没有，或者它指的那一页已经删了，才按流程顺序取最后一页：先按站（1、E0、E1、2、E2、E3、E4、3、E5），同一站再按页（1、1b、1c……，不分大小写）；不合这个写法的页名排在最前，彼此之间看修改时间。复制项目、碰一下旧文件，都不会改变哪一页是"这一轮"。`bin/vh review <项目>` 不写页名时，渲染的也是这一轮；要出新的一页，写上它的名字。页名是 1–24 个字母、数字、`-` 或 `_`，按磁盘上文件本来的写法算（APFS 不分大小写：写 `1D` 找到的是 `gate-1d.json`，这一页就叫 `1d`）；链接到项目外面的 gate 文件不读。客户端另外认几个可选字段（只加不改，老的页照样出得来）：选项的 `frame`（这张卡的那一帧，立意卡用它，卡就并排放大）；`least_sure` 每条的时间，可以写 `t`、`t1`（秒），也可以把 `id` 写成时间（`12.4 s`、`0–5 s`、`1:05–1:12`），写镜头号的取那一镜的起点：有时间的落在标尺上；还有下面三个：

```json
{
  "listen": [{"t": 9.4, "note": "17 个字飞出手机：每个字一个八音盒的音"}],
  "music": {"audio": "audio/film_mix.wav", "beats": "audio/film.beats.json", "roll": "audio/film.roll/overview.png",
            "labels": {"type": "打字", "send": "发送"}},
  "film": "out/review/open-F2.mp4"
}
```

- `listen`："请你听这几处"，`t` 是秒：审阅页和客户端把它标在时间上。
- `music`：听声音时播哪条音轨、读哪份节拍表、乐段在色块上叫什么（`labels` 把乐段的 `name` 换成人看得懂的名字）。不写时，读 `audio/` 里最新的 `*.beats.json`，音轨取同名的 `*_mix.wav`，没有再取 `*.wav`，谱面取同名的 `.roll/overview.png`。节拍表也用来把"小节"换成秒。只有审阅台用它。
- 选项的 `needs_note`：`true` 是"选它就是要改"（关卡 ③ 骨架的 FIX 带着它）：人选了它、却一条意见、一句整体意见都没写，交之前问一句改哪里（"回去写"或"就这样交"）。不带它的选项从来不问，Studio 不从选项的字面去猜。
- `film`：这一页播哪支视频，逐秒点评也对着它；不写就用 `assets` 里第一支视频，再没有用 `animatic`。时长从视频本身读。

路径都相对项目目录；客户端只读项目目录里的文件（不读隐藏文件，不出项目目录）。

## 逐版确认制作方案（interface 10）

常规和精制影片发布关卡 ① 后，只认本人对这一版的明确确认。在 Studio 确认，或本人在对话里确认后用 `bin/vh gate <项目> 1 --confirm <发布时的完整版本号> --said "<原话>"` 记录，有选项时逐题加 `--choice 题号=选项`。只提修改意见就改好再发，不能用「定了」代替确认。 已经发过的旧式页面在重新发布前沿用原规则。快速制作、直接给定立意且未发页、已明确的用户豁免照旧。需要方案模板时用 `bin/vh gate <项目> 1 --init --plan`。发布和读状态都由 Core 负责。客户端以 `bin/vh version --json` 的 `interface >= 10` 判断能力，旧版可继续普通审阅，遇到逐版页应提示更新。

- 先填 BRIEF 的大纲和规格。方案页保留 `plan_review: true`。可用 `references` 字符串数组说明分别借鉴了什么，`cost_note` 说明费用和缺项，`revision_note` 说明本版修改。只有一个提案时用 `decisions: []`。有选项时，每项决定及选项都应有独立的字符串 id。
- `gate` 与 `review` 发布普通关卡 ① 也绑定版本。客户端读到的 `rounds[].data.plan_review` 为真，源文件不用改。核对当前发布的轮次和 `plan_version`，失效时不接受答复。终端回复用发布时得到的 `gate --json` 的 `plan_version`，在提交锁内核对，原话和选择追加在 REVIEW.md，确认摘要写入同一份版本记录。不能拿收到旧回复后重新查询的版本号代替。
- `bin/vh gate <项目> 1 --page` 检查通过才发布。Core 在 `out/review/.plan.json` 记下本轮、各版的大纲、相关规格和校验值。校验值绑定发布随机数、轮次、展开 include 后的方案、所示大纲和规格，以及本片内的选项帧、分镜帧、素材与封面、样片和附件的文件内容。模板附录里的 `BRIEF.md` 链接按上述大纲和规格核对，避免预算和标题被重复计入。外部 HTTP(S) 链接只核对网址，不下载。更改大纲时间、输出规格、画幅或观看场景需重审。改片名、补记预算或选定的立意不影响确认，原页保留发布时的标题和立意。同一轮同样内容重新发布不会清空人的选择。改稿请用 1b、1c 等新轮次，保留旧文件和原图方便回看。
- `bin/vh status <项目> --json` 和 `--light` 的 `review.plan` 无逐版确认时为空，否则带 `round`、`version`（64 位十六进制串，未发布或失效时可为空）和 `state`。状态依次可能是 `draft`（未发布）、`waiting`（等本人）、`revise`（要求修改）、`approved`（确认）或 `stale`（内容或版本失效）。失效原因 `reason` 区分大纲（`outline`）、规格（`spec`）、本地素材（`media`）、页面（`page`）、发布记录（`receipt`）和确认记录不完整（`reply`）。确认记录缺失时先从对应反馈原件恢复本人原话和决定，重复发同一页不能恢复记录。只有当前已发布、尚待本人确认的页接受新决定，暂停时除外。
- `bin/vh artifacts read <项目> --json` 的 `rounds[]` 在内容可核对时附上 `plan_version`、`plan_outline`、`plan_title`、`plan_output` 和 `plan_concept`。显示的页与状态必须同轮同版本。反馈带 `plan` 时也保留这个对象。历史版本只供回看。没有签名服务，本地文件由有写权限的程序维护，版本号用于防止陈旧提交和误认版本。

沿用下节三份反馈文件和原件路径。客户端和发布命令共用 `out/review/feedback/.submit.lock` 排他锁。提交时核对影片身份、轮次和版本，重试相同请求应返回原件。新式反馈额外带 `"plan": {"version": "<本版标识>", "action": "revise"}` 或 `"action": "approve"`，`defaulted` 一律为空。

1. 请修改只提交有实际文字的意见，`decisions` 为空，文字版不附任何默认同意声明。助手收到后在这份反馈对应的 REVIEW 节写 `- 已处理：具体改了什么` 或 `- Handled: …`，再发布新版。处理记录不批准任何方案。
2. 确认只提交本人明确选定的全部选项，不夹带修改意见。选项标有 `needs_note: true` 时应走修改流程。Studio 在原件顶层另存 `approval_sha256`，对 `[plan.version, decisions, 原话围栏内去首尾空白的正文]` 用 Python 的 `json.dumps(…, ensure_ascii=False, sort_keys=True)` 序列化后取 UTF-8 的 SHA-256。核对时原话或所选答案不一致，先恢复对应记录。旧客户端无此字段时继续核对版本、答复、原件引用及原话。确认原话和决定随这份提交一次记入 REVIEW。等待的助手仍会收到这份确认一次。只有当前版本对应的确认才通过立意检查，历史轮的决定、推荐值和普通聊天均不代替它。预算、其他审阅点及工具权限照原规则。

## 从样片开始

接口 11 起，`bin/vh new --samples --json` 返回内置样片目录。每项有稳定的 `id`、内置类型 `type`、中英文 `title`、参考风格 `style`（可为 null）、画面尺寸、帧率、秒数和镜头数。样片源目录 `source`、海报 `poster` 和本地视频 `video` 都相对于 Core 根目录。视频没装时 `video` 为 null，仍可看海报和新建项目。客户端在提供文件前应检查路径和文件类型。

例如，`bin/vh new --sample launch my-demo --no-install --json` 按产品发布片的七镜节奏建立独立项目。新建结果多一个 `sample` 字段。客户端用 `artifacts read` 读回 `shots.items`，或用 `timeline --resolved` 取帧号。镜头时间和改编提示只维护在新项目的 `shots.json` 里。按新主题重写每镜的 reads，再按声音和读时调整镜头。原片的时长只供参考，预算、审阅、场景代码、旁白和素材都不从原片带过来。旧 Core 仍可用普通 `new`。

## 客户端写什么

客户端只写 `tools/artifacts.json` 里 `made_by: "app"` 的那几类，加上 `REVIEW.md` 里的一节。最主要的是**一份提交**：人在客户端里看完一页、点评完、交出去，客户端按这个顺序写：

1. `out/review/feedback/<轮>-<YYYYMMDD-HHMMSS>.md`：一条一行的文字版，人的话原样不动；
2. `REVIEW.md`：插一节，插在模板的"授权跳过怎么记"之前，没有这一节就接在文末。v0.10.0 的 Studio 这样写，客户端照着写：
   ```
   ## 审阅台反馈 · 关卡 <轮> · <日期 时间>
   - 页面：<在哪交的>；反馈原件 `out/review/feedback/<轮>-<YYYYMMDD-HHMMSS>.json`
   - 原话（审阅台里逐条写的，照抄）：
   （一个代码块，装着第 1 步那份 .md 的全文）
   - 定了：　改了：
   ```
   英文是 `## Review desk feedback · Gate <轮> · …`、`- Page: …; the original \`…json\``、`- Verbatim (…):`、`- Decided:　Changed:`。节名照旧叫"审阅台反馈"，旧片子里的也是它。`bin/vh status` 靠代码块**外面**点名的那份 `.json` 把这一节和那份提交对上；agent 在"定了"后面写了东西，这份提交就算答过了。没点名 `.json` 的一节，它的提交永远算没答。
3. `out/review/feedback/<轮>-<YYYYMMDD-HHMMSS>.json`：最后写，原子替换。同一秒里的第二份、第三份加 `-2`、`-3`，按数字排。

一份提交只在三种状态里的一种：**还没人取**；**取走了**（客户端把它交给 agent 时记在 `out/review/feedback/.consumed`：`files` 是名字，`taken` 记着每一份是什么时候、被哪一次运行取走、在哪个 agent 程序下）；**答过了**（它在 REVIEW.md 里的那一节写了"定了"）。`bin/vh status` 照这三种状态说：有还没答过的提交，下一步先让 agent 读 REVIEW.md 里那一节、把决定记进去，不管是哪一轮的。

客户端在新普通提交中写入 `"decision_scope": "submission"`，逐版提交已有 `plan` 标记。这两种反馈按原件逐份核对，同轮补交的第二份即使已经答过，第一份仍要单独记录决定。旧客户端没有这两项，已取走的反馈沿用原有的关卡记录规则。取走但未答的提交不再列入 `review.unread`，但 `waiting_on` 与 `next_step.who` 仍为 `agent`，即使下一轮已经发出或影片已经交付。暂停时优先等人恢复，已完成的交付记录保持原样。

JSON 的格式：

```json
{
  "round": "1c", "lang": "zh", "project": "2026-10-01-glass-of-water", "submitted_at": "2026-10-04T02:38:50",
  "decisions": {"look": "F2"}, "defaulted": [],
  "items": [
    {"target": "seg:9", "status": "change", "label": "大纲 第 9 段 这一次", "text": "这个压根没有升华主题……"},
    {"target": "cap:c11", "status": "change", "label": "字幕 c11", "text": "", "orig": "信号好，一次装 8 个；信号差，只装 2 个。", "suggest": "……"},
    {"target": "time:12.4", "status": "ask", "label": "小样 0:12.4", "text": "这里看不清", "t": 12.4},
    {"target": "range:20-24.5", "status": "change", "label": "小样 0:20.0–0:24.5", "text": "这一段太慢", "t": 20, "t1": 24.5}
  ],
  "general": "大体可以"
}
```

- `decisions`：这一页每个决定选了哪个选项；`defaulted` 列出人没动、按推荐算的。
- `items[].status`：`ok` 可以、`change` 要改、`ask` 疑问。没标的条目都算通过。
- `items[].target` 的前缀说明点评的是什么：`dec:` 决定、`least:` 没把握的、`deleg:` 替人定的（gate JSON `delegated` 的序号）、`concept:line` 立意、`seg:` 大纲段、`cap:` 字幕或旁白条、`shot:` 镜头、`fact:` 素材、`time:` 小样的某一秒、`range:<a>-<b>` 小样的一段（秒，ASCII 数字，须满足 a < b，不再截断到百分之一秒；小样页按 I、O 选）、`atime:` 音轨的某一秒、`event:<id>` 某个带显式稳定 ID 的事件（如 `audio/events.json` 或 `data/time.map.json` 里的 `click_2`；无 ID 的事件不编造 ID）、`occurrence:<shot_id>:<路径>` 同一素材在某镜头中的特定一次出场（路径规则同 `asset:`）、`chapter:<id>` 一章、`asset:<路径>` 项目里的一件素材（相对项目的路径，不出项目；路径前后、每一段前后都不能有空格）、`card:<id>` 一张立意卡、`led:` DECISIONS 里 agent 定的事（序号）、`doc:<文件>#<小节>` 文档的某一节。整个 target 都要合这个写法：结尾多一个换行、带控制字符的都不收。
- `t` 是秒（保留完整浮点精度）；`range:` 的条目另有 `t1`，两个都按 target 里的数存，页面发来的不算。没写 `label` 的，REVIEW.md 里按 target 起一个（"片段 0:12.4–0:15.0""章节 c2""素材 assets/a.jpg""立意卡 B""事件 click_2""出场 S02:assets/ui.png"）；一段的 `label` 后面总带着它的起止。
- `items[].anchor`（可选）：结构化精确锚点，用于无帧漂移地回跳与定位。可含 `kind`（`frame` / `frame_range` / `time` / `range` / `shot` / `event` / `occurrence` / `asset`）、`fps`（有理帧率 `[num, den]`，如 `[60, 1]`、`[30000, 1001]`）、`frame` 或 `frame_range`（`[start_frame, end_frame]`，仅当 CFR 且有确切帧率时写入；可变帧率 VFR 写 `"vfr": true` 且不写 `frame` / `fps`）、`t` / `t1`、`event_id`、`event_kind`、`event_source`、`occurrence_id`、`shot_id`、`asset`、`occurrence_index`、`occurrence_total`、`base_version`、`base_film`、`base_sha256`、`region`（归一化 `{x, y, w, h}`）。
- `items[].ref`（可选）：指定只借鉴参考的某一方面，含必填 `only`（只借鉴什么），以及可选 `avoid`（不要照搬什么）、`source`、`t`、`t1`、`frame_range`、`fps`。
- `suggest` 是人直接写的"改成"，`orig` 是原句。

客户端写之前要检查：轮次对得上一份 `gate-<轮>.json`（还没有审阅页时用 `notes`），决定和选项都在那一页里，每个字段的类型、状态和 target 合法，单条文字不超过 4000 字、整份不超过 256 KiB，正文和 Content-Length 对得上；不合的不写。

## 要数据，找哪条命令

| 要什么 | 哪条命令 | 只读吗 |
|---|---|---|
| 这个 Core 是哪一版、讲第几版格式 | `bin/vh version --json` | 是 |
| 可用的样片和分镜 | `bin/vh new --samples --json` 列目录，`bin/vh new --sample <id> <slug> --json` 新建 | 列目录只读 |
| 这台机器上所有项目，各自到哪了 | `bin/vh projects --json` | 是（`--assign` 写 id） |
| 只要一支（或几支）片子的那一行 | `bin/vh projects <项目>… --json` | 是（`--assign` 写 id） |
| 一个项目的全貌和下一步 | `bin/vh status <项目> --json`；不读素材台账、cast、调研的快的一份：加 `--light` | 是 |
| 这支片子该有哪些文件，缺什么、什么过期了 | `bin/vh artifacts list <项目> --json` | 是 |
| 这支片子的文档写了什么：大纲、文案、素材、决定、审阅记录、每一页审阅、提交、镜头表、节拍、各文档的 HTML | `bin/vh artifacts read <项目> --json` | 是 |
| 在自己的窗口里显示一页审阅、一支片子的播放器 | `bin/vh review <项目> [页] --body`，`bin/vh review <项目> --stage <片子>` | 是 |
| `now` 那一句和审阅页用的字（中英），各站的名字 | `bin/vh status --words --json`，`bin/vh review --words --json` | 是 |
| 播放和拖动用的文件（当前片子、代理、缩略图、波形） | `bin/vh status --json` 的 `media`；还没有的，对着 `media.film` 跑 `bin/vh proxy`、`thumbs`、`peaks` | `media` 是 |
| 整条时间线：镜头、旁白、字幕、节拍，秒和帧 | `bin/vh timeline <项目> --resolved --json` | 是 |
| 版本、可编辑恢复、复审核查与保留项 | `bin/vh versions <项目> --json`，`versions use <项目> <vN> --project\|--video-only --json`，`versions audit`，`versions keep add\|list\|end` | 列表、`audit`、`keep list` 是 |
| 配乐导入/选曲、人耳校拍与音效变体固定 | `bin/vh bgm import\|pick`，`bin/vh beats edit`，`bin/vh sfx pin` | 写音乐/节拍/事件表 |
| 到位锚定运镜规划与 ROI 到位核查 | `bin/vh motion presets\|plan\|audit --json` | 是 |
| 一条命令跑得怎么样 | `bin/vh activity <项目> --follow --json` | 是 |
| 停下一条命令 | `bin/vh cancel <项目> [run] --json` | 写结束行 |
| 出一页审阅 | `bin/vh gate <项目> <n> --json` | 写页面 |
| 文本的退路 | `bin/vh history save\|list\|diff\|restore` | `list`、`diff` 是 |
| 检查记录 | `bin/vh check <片子> --json` | 写记录 |
| 素材台账 | `bin/vh assets <项目> --json` | 是 |
| 每条命令读什么、写什么 | `bin/vh commands --json`，`bin/vh <命令> -h` | 是 |
| 这台机器能用什么 | `bin/vh doctor --json` | 是 |
| 这台机器的设置（下载镜像、Studio 的三项），和 `bin/vh` 为镜像设置导出的变量 | `bin/vh settings --json`（`exports`） | 是 |
| 改 Studio 的一项设置，改下载镜像 | `bin/vh settings set <名> <值>\|--unset --json`，`bin/vh settings mirror cn\|off\|auto --no-chrome --json` | 写设置文件 |
| 各家服务的 API Key 从哪里来，哪几家要 key | `bin/vh settings keys --json` | 是 |
| 存、删一个 API Key | `bin/vh settings keys save <名> --json`（key 从标准输入读），`bin/vh settings keys clear <名> --json` | 写这台电脑的密码存储 |

每条命令的字段以它的 `-h` 和 `tools/schemas/output/<命令>.schema.json` 为准，这里不再抄一遍。

### 错误的形状

加了 `--json` 的命令失败时，stdout 是一行 `{"version": 1, "error": {"code", "message", "hint"}}`，给人看的那一行照旧在 stderr，退出码和不加 `--json` 时一样（`tools/jsonerr.py`）。`code` 是稳定的，按它分支，别按文字：`usage`、`no_project`、`not_found`、`invalid`、`exists`、`refused`、`missing_tool`、`no_key`、`timeout`、`failed`。几种记录有自己的 `error` 字段，是字符串而不是对象（`bin/vh check --json` 读不了片子时，`bin/vh doctor --json` 没有 python3 时），所以先看 `error` 是不是对象。

## 各条命令给出的数据

下面是客户端最常用的几条命令，各自的数据怎么来、字段什么意思。完整的字段以各自的 schema 为准（`tools/schemas/output/`）。

### 所有项目：`bin/vh projects [--root DIR …] [--assign] [--json]`

在 `$OVH_PROJECTS`、`<仓库>/projects` 和每个 `--root` 下面找带 `BRIEF.md` 的文件夹（不进 `out/`、`node_modules`、隐藏文件夹这些；一个文件夹只算一次），一行一个项目，最近动过的在前。每行：`id`（还没有时是 `null`）、`name`（文件夹名，和项目根之间隔着文件夹时带上它们：`旧片/docs`）、`title`、`path`（真实路径，和 `bin/vh status` 的一样）、`type`、`effort`、`state`、`station`（停在哪一站：`{"id", "name"}`）、`waiting_on`、`next_step`（这两个和 `bin/vh status --json` 同一个形状）、`running`（正在跑的命令名）、`last_activity`（`t`、`at`、`cmd`、`run`、`state`、`exit`）、`film`（当前片子：`path`、`size`、`mtime`、`version`、`check`、`stale`）、`delivered`（交付了的片子哪天交付的，`YYYY-MM-DD`；没交付是 `null`）、`same_id_as`（同一个 id 的别的路径：整个文件夹拷过一份）、`error`（读不了时为什么，其余字段是 `null`，列表照常往下）。

`state` 是一个词：`paused`、`delivered`、`waiting_person`、`waiting_agent`、`in_progress`、`no_record`（模板有 REVIEW.md 之前的项目）、`not_started`。它用 `bin/vh status` 自己的读法（`tools/status.py` 的 `collect`，不读素材台账、cast 和调研，列表用不上），30 个项目 0.2 s 左右，不用缓存。每行另有 `now`、`plan`：和 `bin/vh status --json` 的同名字段一样（这一支现在怎么样、它的打算），空间的卡片照 `now` 写。

**身份**：`.ovh/project.json`（`"version": 1`、`id`、`created`）。`id` 随机，和路径无关，从不改，文件夹搬走还是它：客户端用它认项目。`bin/vh new` 写它；老项目没有，`bin/vh projects --assign` 才写（`created` 是这时的时间），只读的命令从不写。整个文件夹拷过一份，两份同一个 `id`，列表用 `same_id_as` 说出来：删掉副本里的 `.ovh/project.json`，再 `--assign` 一次。

**只要几支**：`bin/vh projects <项目>… [--assign] --json` 只列点名的片子（文件夹、里面的一个文件，或 `$OVH_PROJECTS`、`<仓库>/projects` 下的名字），按给的顺序一支一行，同一个文件夹只算一次，`name` 是文件夹自己的名字；不往任何文件夹里找，所以 `roots` 是 `[]`。记录的形状和整张列表一样，每一行和列表里那一行同一个读法。点名的不是项目，退出码 2（`no_project`）；和 `--root` 一起用是用法错误。客户端只开一支片子，或者有几支片子不在它找的文件夹下时用它。

### 跟着一条正在跑的命令

每条作用在项目上的命令都往日志写，所以客户端不用自己起命令也能跟：`bin/vh activity <项目> --follow --json`，一行一个 JSON（`start`、`progress`、`note`、`end`，见下面"活动记录"），先是最近的，然后新的一行来一行，不会自己结束，不要了就结束这个进程。

**崩溃没有行可写**，所以只跟 `--follow` 看不出来：命令被 `kill -9`、机器重启、bash 被 TERM 杀掉，都不会有 `end`。客户端在有命令 `running` 又好一阵没新行时，隔几秒问一次 `bin/vh activity <项目> --json`，看这个 `run` 的 `state`：

- `running`：没有结束行，进程还在；
- `ok`：退出码 0；
- `failed`：别的退出码。`error`（`{"code", "message"}`）是工具说的原因，有的工具说不出来就是 `null`，看 `exit`；`cancelled` 为 `true` 是 `bin/vh cancel` 停的，不算出错；
- `gone`：没有结束行，进程也没了：这就是崩溃，或者被杀掉、机器重启过。它留下了什么，看 `outputs` 和 `kept`。

### 停下一条命令：`bin/vh cancel <项目> [run] [--timeout S] [--json]`

只停这份日志起的：没有结束行、pid 活着、开始的时间对得上（pid 会被复用）、命令行还是那条命令（`./vh` 也算，exec 进去的工具也算：`music` 的 `lyria.py`）、开始行写的项目（`project`，真实路径）就是这个文件夹。日志谁都能复制、能写，里面的话不照单全收：pid 没了或者是别的时间起的，状态 `not_that_process`，这个 run 从此读出来是 `gone`；开始行是别的文件夹的（这里是复制出来的一份，或者挪过），也是 `not_that_process`，什么都不发、不写；时间对得上而命令行对不上、开始行没写项目（旧版 `bin/vh` 写的）、run 的 id 不是 `bin/vh` 写的那种，状态 `not_confirmed`，什么都不发、不写，退出码 1：它可能还在跑，要人看一眼。`ps` 说不出来（失败了、不让看）时同样什么都不写，接着等，最后是 `still_running`。不写 `run` 就停所有在跑的，但只是在等人的（Studio 的服务和它等提交的命令）要点名才停。

怎么停：`bin/vh` exec 进去的工具（render、patch、页面工具）只给它自己发 SIGINT，浏览器和编码器它自己收；`bin/vh` 等着的工具（tts、deliver、proxy……）给它和它底下的进程发 SIGINT，和 Ctrl-C 一样，3 s 没停再发 SIGTERM（脚本里用 `&` 起的命令忽略 SIGINT）。还不停就不再加码，说出来，退出码 1；记号留着，工具卡在收不到信号的一步（`spawnSync` 的 ffmpeg）时，这一步结束它自己停，结束行还是写 `cancelled`。

结束行都写清楚：`"cancelled": true`，`exit` 是 130 或 143，不是 `gone`。工具留了什么可以接着做，`kept` 一句话（render 的 chunk，tts 的句子），`--json` 的每个 `run` 里都有；没有就是什么也没留。字段见 `bin/vh cancel -h`。

### 波形：`bin/vh peaks <音频|片子|项目> [--bins 1000] [--json]`

每一格的最小和最大值（`peaks`：`[[min, max], …]`，-1 到 1，各声道放在一起算），ffmpeg 解成 48 kHz、声道不混、分块读，只用标准库，两小时的片子半分钟，内存 130 MB 上下，和片长无关。看不到的：两个采样点之间的峰值（真峰值可能更高），和 24 kHz 以上的内容。记录放在代理旁边（`out/proxy/<名字>.peaks.json`，别的 `--bins` 是 `<名字>.peaks-<N>.json`），带着来源的大小和修改时间，来源没变再跑一次只读记录，不起 ffmpeg。字段见 `bin/vh peaks -h`。

### 一条时间线：`bin/vh timeline <项目> --resolved [zh|en] [--words] [--json]`

`shots`（剪辑表的段，或 `shots.json` 的镜头，或页面渲染时记在 `.render.json` 里的镜头）、`narration`、`captions`、`beats`、可选 `music`（来源、吸附模式、工作流模式、乐句放置 `placement`、人耳校正、钉拍与能量段落；其中 `beats`、`pins`、`sections` 已按 `placement.film_start` 对齐成片时间线）、`events`（来自 `audio/events.json`、`data/time.map.json` 和 `.render.json` 的事件，仅保留显式 `id`，无 `id` 的为 `null`）、`occurrences`（每个镜头里素材的具体一次出场，含 `shot_id`、稳定 `id` 及 `index` / `total`），每一项都有秒和帧（`start`、`end`、`start_frame`、`end_frame`，`end_frame` 是下一段的第一帧；节拍与事件是 `t`、`frame`），顶层同时给出 `fps_rate`（有理帧率 `[num, den]` 或 `null`）和 `cfr`（是否恒定帧率；VFR 或默认退回的帧率时 `cfr: false`、`fps_rate: null`，事件和出场不伪造帧号），`sources` 是每个来源文件的路径和 sha256。有剪辑表时读 `bin/vh edit build` 解出来的东西（`out/edit.resolved.json` 还是这份 `edit.json`、读的文件也都没变时就用它，否则同一段代码在内存里解一次，不写文件）。每一行带着表里的其他字段；章节来自剪辑表或片子的 `.render.json`；只渲了一段的片子，镜头从它自己的第一帧算，超出的不要、跨边界的截断。少的部分（读不了、不是 UTF-8、时间是 NaN 也算）是空列表，`missing` 说哪部分、为什么，退出码还是 0；模板自带的示例时间轴不算旁白。只读，不开浏览器，不记日志。字段见 `tools/resolved.py` 开头。

### 文本的退路：`bin/vh history save|list|diff|restore`

`tools/artifacts.json` 里 `made_by` 是 person 或 agent、格式是 markdown、json、text 的文件（不超过 1 MiB），按内容存在 `.ovh/history/objects/<sha256>`，每个快照是 `.ovh/history/index.jsonl` 的一行。`save` 没有变化就什么都不写；`bin/vh gate` 每发出一页存一次，存不了也不挡页面，锁被占着最多等 2 s，跳过时说一声；`restore <文件> [--at <快照>]` 先存当下的状态，读回来确认存下的就是这些字节，所以能撤销（`undo` 就是那条命令）；存不下（超过 1 MiB、里面像有 key）就什么都不写，退出码 1，`code` 是 `refused`；路径上有链接、那个位置是文件夹，同样拒绝。里面像有 key 的文件不进快照，`skipped` 说是哪个文件，不说内容；`.ovh/history/.gitignore` 让项目自己的 git 不提交这个库。`diff` 是 unified diff。很多项目不在 git 下，这是它们唯一的退路。字段见 `bin/vh history -h`。

### 命令表：`bin/vh commands [--stage <阶段>] [--json]`

命令面板读它：每条命令的名字、一句话、什么时候用、属于哪几个阶段（playbook/01 总表的 0–9，加 `env`、`any`；`stages[0]` 是主站）、读写什么、用法和子命令，来源是 `tools/commands.json`。`reads`、`writes` 是给人看的文字，带 `<project>`、`<x>` 这类占位，不是能直接解析的路径；子命令名带尖括号的（`style` 的 `<preset>`）也是占位。字段见 `bin/vh commands -h`。

### 这台机器能用什么：`bin/vh doctor [--json] [--probe]`

每个外接模块（`tools/modules.json`：程序、包、模型、服务、agent）在这台机器上的状态：找到没有、版本对不对、服务的 key 设了没有（只说有没有，从不给值），再加上页面工具的浏览器和 WebGL、参考仓库、LOCAL.md、AGENTS.md。`--probe` 给每个设了 key 的服务在不花钱的接口上打一次。字段见 `bin/vh doctor -h`。

### 这台机器的设置和 API Key：`bin/vh settings`

设置存在 `$XDG_CONFIG_HOME/ovh/settings.json`（`~/.config/ovh/settings.json`），一台机器一份，在所有克隆外面，文件的形状见 `bin/vh settings -h`。改设置用这两条：

- `bin/vh settings set <名> <值> --json`，`set <名> --unset --json`：Studio 的三项，`studio_lang`、`studio_theme`、`agent_default`。
- `bin/vh settings mirror cn|off|auto [--why 一句话] --no-chrome --json`：下载镜像。`--no-chrome` 只改设置；不带它，选 cn 时还会接着从镜像下 HyperFrames 的 Chrome（约 93 MB），等不了的调用方都带上它，渲染的命令第一次要用时自己会下。

带 `--json` 时，两条都打出写完以后 `bin/vh settings --json` 的那份记录，给人看的字走 stderr。记录里的 `exports` 是 `bin/vh` 为镜像设置导出或去掉的每个变量（`tools/mirrors.txt` 的各镜像变量，加上 `OVH_MIRROR`），`{变量名: 值或 null}`，值是这次运行里的样子。一直开着的进程改完镜像以后再跑一次 `bin/vh settings --json`，照着在自己的环境里设上或删掉（null 是删），它之后起的 agent 和安装就跟上了设置。`mirror --json` 打出的记录和它几乎一样，只有一处不同：人自己设的某个变量恰好等于镜像的地址时，只有重新跑的那一次留着它。给的是最终值，不是差多少：`bin/vh` 开头已经按设置改过一次环境，差值会对着改过的环境算错；最终值重复设也不出错。

`bin/vh settings keys --json` 说 key 从哪里来：`store` 是这台电脑的密码存储（`keychain`、`secret-service`、`wincred`；`none` 时 key 只能来自环境变量），`keys` 里每个 key 有 `name`、`source`（`env`、`studio` 或 `null`：命令会从哪里拿到它，环境变量优先）和 `saved`（存储里有没有一份），`services` 是 `tools/modules.json` 里要 key 的服务，按表的顺序，各带 `module`、`keys`（key 名）、`cost`、`key_url`、`probe`（`bin/vh doctor --probe` 能不能试它）。从不给 key 的值。`bin/vh settings keys save <名> --json` 存一个：key 只从标准输入读一行，不放进命令参数（进程列表看得见参数）；`bin/vh settings keys clear <名> --json` 删掉存着的那份。两条带 `--json` 时都打出改完以后的 `settings keys --json`。

出错码照 `tools/jsonerr.py`：名字或值不对是 `usage`（退出码 2）；设置文件是更新的版本写的是 `refused`（1）；写不进、存储没收下是 `failed`（1）；标准输入来的不像 key 是 `invalid`（2）；这台电脑没有密码存储时，`keys save` 是 `missing_tool`（1），`keys clear` 没有东西可删，退出码 0。

### 项目里的文件：`bin/vh artifacts spec|list|check [--json]`

每种中间文件的规范在 `tools/artifacts.json`，`spec` 打印它；`list <项目>` 只读，不开浏览器（零点几秒）：这支片子每种文件有哪些路径、版本、schema 的结果、过期没有和为什么、还剩几处 `{…}`，以及到现在该有而没有的。字段见 `bin/vh artifacts -h`。schema 在 `tools/schemas/`：字段只加不改，所以 schema 只钉必需的字段和类型。

### 一个项目到哪了：`bin/vh status <项目> [--json] [--light]`

只读，只看已有的文件，不开浏览器、不跑 ffprobe（`tools/status.py`，零点一秒左右）。`--light` 是 `bin/vh projects` 读每一支片子用的那份快的读法：不读素材台账、cast 和调研，`assets`、`cast`、`research` 是 `null`，别的字段一样。`bin/vh status --words --json` 不带项目，打出下面 `now` 那一句用的字（`tools/standing.py` 的 `WORDS`，`words` 里一个键对应 `[中文, 英文]`，命令的 `cmd.*` 多一个：英文里把它当一件事说的说法；`{x}` 是要填的），客户端说同样的话时用它。默认几行字；`--json` 的字段：

- `project`：`id`（`.ovh/project.json` 的 id，还没有时是 `null`；见 `bin/vh projects`）、`path`、`slug`、`title`（BRIEF 第一行）、`type`（类型文档，如 `02-knowledge-short`）、`effort` 和 `effort_from`（BRIEF、LOCAL.md 或默认）、`director`（BRIEF 的 Director 一行）、`lang`（审阅语言）、`spec`（BRIEF 的 Spec 各行，原样的键）。
- `stops`：这支片子在哪几处停（`tools/gatecheck.py` 的 `plan_of`）：`gates`（计划里的关卡，`["1", "3"]` 或 `["1", "2", "3"]`；quick 是空的）、`checkpoints`（Stops 行和 Director 行点名的检查点）、`line`（BRIEF 的 `Stops:` 一行，没有这一行是 `null`：按三道关卡算）、`costly`（关卡 ② 为什么在计划里：片长、3D、付费）、`kept`（Stops 行没写、片子自己留下的关卡）、`note`（一句话）。
- `stations`：按流程顺序的各站。计划里的关卡总在（① 和 ③；② 在片子长、3D 渲染重、有付费调用，或 Stops、Director 行点名时在；没有 `Stops:` 行的项目和 quick 的项目照旧列 ①②③），关卡 ② 不在计划里但有页面或有记录时也列出来；检查点 E0–E5 有页面、REVIEW.md 有它的一节或 Stops、Director 要它（写了 `stop=E3`，或者 `voice=own` 这种人要亲自定的事，按 `playbook/01` 导演模式的表落到最早的那一站：`voice`、`script` 在 E1，`character`、`theme` 在 E0）时才在；别的名字的审阅页（`final`）自成一站；最后是交付。每站：`id`、`name`、`kind`（gate、checkpoint、page、deliver）、`state`、`pages`（这一站的页名）、`page`（最新一页的路径）、`current`（是不是这一轮）、`record`（`decided`、`said`、`waived`、`from`：从哪读出来的，`gate1`（关卡 ① 按 gatecheck 的规则）、`page`（写了这一页的节）、`stop`（这一站的节，还没有页）、`stop_by_date`（这一站的节没写页面，按日期算它是关于这一页的）、`stop_older`（这一站的节有定了，但没写页面、又早于这一页，不算）；关卡 ① 另有 `concept_on_record`）、`feedback`（这一页之后的提交：`submitted`、`handed`、`pending`、`last`）、`note`（一句为什么）；交付那一站交付了还有 `delivered`（`date`：哪天交付的；`films`：记录里点名的成片，可能已经不在本机。来自交付记录、成片过了检查、REVIEW.md 里写了日期的成片那一行，或者更早的片子写完了 LESSONS.md：做在交付记录之前、日志里没有 render、关卡 ③ 已过或跳过的片子，日期取 NOTES.md 或 REVIEW.md 里写定稿的那一行）。
- `state` 七种：`done`（REVIEW.md 里有它的"定了"：先看关于最新那一页的最后一节，客户端为提交写的那节、或写了 `gate-<n>.html` 的那节，模板的三节都预先写了；没有这种节，就看这一站自己的节，而且 REVIEW.md 要晚于这一页，`note` 里会说是按日期算的。关卡 ① 和 `bin/vh render`、`check` 用同一条规则（`tools/gatecheck.py`）：关卡 ① 的节里有定了和人的原话；`record` 另有 `concept_on_record`、`concept_from`（`REVIEW.md`，或者老项目 DECISIONS.md 里立意那一行）和 `concept`（关卡 ① 定了那一行的原文：写的是哪张卡就是哪张卡，只写"通过"就是"通过"））、`skipped`（quick 档：这一站没有自己的页面，Director 也没要它（`stop=`、`x=own`）；或者 REVIEW.md 里有用户原话授权跳过）、`waiting_person`（这一页发出去了（`bin/vh gate` 出的页面：写好还没发的 gate JSON 不算，上一次被 `bin/vh gate` 拒绝、退出码 1 的也不算，那一次什么都没发给人），是这一轮（`out/review/.current`），还没有回音）、`waiting_agent`（人提交了还没交给 agent，或者交了但 REVIEW.md 还没写定了；或者这一轮已经往后走、这一页没有记录；或者关卡 ① 定了，但缺人的原话，render 和 check 会拒绝）、`in_progress`（前面都过了，agent 正朝这一站做）、`not_started`、`no_record`（standard、studio 的项目没有 REVIEW.md，模板有它之前做的：无从读起，gatecheck 也不查）。交付：`bin/vh deliver` 写过记录，或成片（`out/final*`、`out/final/`、直接放在 `media/` 下的文件、Manim 1080p 及以上的渲染；不含它 480p15、720p30 的草稿，也不含 `bin/vh patch` 留下的 `.failed`）有一份通过的检查记录、而且就是这支成片的（记录里的 `size` 和 `mtime_ns` 和它现在的一样；没有这两个字段的老记录，要比它晚），而且关卡 ③ 过了（`done` 或 `skipped`），就是 `done`；关卡 ③ 还没过时 `note` 会说；各站都过了是 `in_progress`；没有 REVIEW.md 是 `no_record`。
- `waiting_on`：`person`、`agent`、`nobody`（交付且没有待答反馈）或 `unknown`（没有 REVIEW.md，又没有命令在跑）；REVIEW.md 写了暂停（`paused: true`）也是 `person`。机器写的记录（检查记录、`.render.json`、`.deliver.json`、客户端的提交）里类型不对的字段当作没有。`next`：一句话，谁下一步做什么。
- `next_step`：下一步，按项目停在哪一站算出来：`who`（`person`、`agent`、`nobody`、`unknown`）、`do`（一句话，还没填的 `{…}` 和 gate 骨架里的占位有几处都说出来；Director 写了 `x=own`、还没有记录的事排在最前面，记录是它那一站过了，或者 DECISIONS.md 里它那一行写了已定）、`commands`（能直接跑的命令，`<Scene>` 这类尖括号是要换的）、`read`（该读的：`<文件>#<节>` 由 `bin/vh know --show` 打印，没有 `#` 的整篇读）、`unfilled`（`BRIEF.md`、`STYLE.md`、`STORYBOARD.md` 各还有几处 `{…}`，不算代码块和行内代码里的，也不算模板的 `{none}` 和 `{fill: #e33}` 这种带值的花括号；交付且没有待答反馈时 `who` 是 `nobody`，这里是空的，没有要填的了）。
- `now`：这支片子现在怎么样，说给人听的（`tools/standing.py`，Studio 说的也是这些字；字都在它开头的 `WORDS` 表里，中英文挨着）。只说磁盘能证明的：最后记下的事和它在什么时候（命令的开始和结束、交出的意见、Studio 对话的事件、片子自己文件的改动）、现在有没有进程在跑、等着的进程和它等的 agent 活不活着、Studio 的一轮怎么结束的、一条命令是在哪个 agent 程序下跑的（那个 agent 还活着，就是有 agent 开着这支片子）。磁盘不知道 agent 是不是正在两条命令之间想事情，所以安静的片子只说"12 分钟前，渲染做完了。"，从不说没人在做；"停下了"要有正面的证据；"让 AI 接着做"是一个可以点的选项，不是"没人在做"的断言。字段：`code`、`who`（下一步该谁动，和 `waiting_on` 一致）、`you`（人跟它有什么事：`decide` 在等人定，`nudge` 要人说一声，`offer` 人可以点，`none`）、`tone`（点的颜色：`you` 琥珀、`busy` 紫、`quiet` 灰）、`say`（`{zh, en}` 一句短话，两秒读完）、`more`（`{zh, en}` 或 `null`：下面那一行）、`short`（`{zh, en}` 卡片上的几个字，不带路径，也不带不在词表里的命令名）、`act`（至多一件事：`{kind: "open", mod, sub, label}` 去 Studio 的哪个模块；`{kind: "settings", sub, label}` 去设置页的哪一节（片子等一家服务的 API Key 时：`code` 是 `needs_key`，`facts.keys` 是还没设的 key 名，`facts.service` 是哪一家，`facts.need` 是 key 拿来做什么：`voice`、`timing`、`music`、`image`；下面那一行按它和这台电脑有什么来说不用 key 的办法，没有就直说没有。从整份记录里找（`activity.key_stop`），不看最近几条：有一个 key 设上了、后来同类的活做成了（配音成了，配音和对时间的停都算过去）、或者后来有别的命令失败了，就不再这么说。只在终端的环境变量里设了 key、Studio 又是从别处打开的，Studio 看不到这个变量，会一直说在等，直到那条命令在那个终端里再跑一次）；`{kind: "tell", label, text, confirm, secondary}` 对 agent 说的那句话，`confirm` 是先问一次（最近 30 分钟里还有动静，或者有 agent 开着），`secondary` 是它不是主要该做的事、写成第二行的小字；`{kind: "none"}`）、`facts`（`paths`：这些话里点到的项目文件，Studio 里点得开；还有 `stop`、`listening`、`pending`、`cmd`、`film`、`subtitles`、`version`、`keys`、`service` 这些）。

  `code` 按这个先后取第一个对上的：`paused`（REVIEW.md 写了暂停）；`revision_ready`（有一条复审等人看）；`waiting_you`（一站的页发出去了等人：`facts.listening` 在这个 Core 里总是 `false`（只有 v0.10.0 的审阅台会等着收提交），所以说的是"发出去以后，回到 Claude Code 那边说一句"我发了""（不知道是谁时写"做这支片子的 AI"）；声音那一站是"等你听"）；有意见还没人取、又不只是这一站刚交的那一份时（补交的，或别的轮的），排在等人的页之前先说它们：`notes_late`（"文案那一轮被取走以后，你又发了 3 条，还没有 AI 来取。"）或 `notes_left`，下面一行说谁会来取：一个活着的 `wait` 正等着现在这一轮，"正在等的 Claude Code 马上会取"；做这支片子的 agent 在 Studio 窗口外面，"回到它那边说一声“我交了”"；都没有，"现在没有 AI 在等。下次有 AI 接着做这支片子，会先拿到它们。"；同时有页在等人，再加一句"大纲也出来了，等你看"。这一站刚交的那一份还没人取时，不管别的在不在跑都先说它：一个活着的 `wait` 正等着现在这一轮（`.listening` 里记着它等的 `round`）是 `notes_sent`，不然 `notes_unheard`（有命令在跑时写"渲染还在跑，但你 21:30 交的这一份没人取"；做这支片子的 agent 在窗口外面时，说回到它那边说一声，不给另起一个的按钮）；`notes_taken`（意见交到 agent 手里了，而且这会儿真有东西在为这支片子做：`bin/vh` 命令在跑，或 Studio 的一个对话拿着锁；没东西在跑时不说"正在改"）；`running`（`bin/vh` 命令在跑，带进度；pid 被后来的进程占去的不算在跑）；`working`（Studio 的一个对话拿着锁，锁的 pid 也照这样核对）；`delivered`（最新的一份交付记录：哪支成片、旁边的字幕、`versions` 里正好是它的那一版）；`no_record`；然后是轮到 agent、现在没东西在跑的几种。先把所有动静排一遍（结束了的命令：做完了、结束时报了问题、被停下了、中断了；发出的审阅页；开始等你的意见；它取走了你的意见；Studio 对话的最后一件事；片子自己的文件里最新改的那个：先看片子的文件夹，再一层层往下（广度优先，四层），不看 `out/`、`media/`、`renders/` 和 Studio 自己写的 `REVIEW.md`；`assets/`、`audio/`、帧序列这种重的文件夹（按名字，或者一个文件夹里超过 300 项）只看文件夹自己的时间，不一个个看；看到 4000 项还没看完就停，这时说的是"看到的最近一次动静"，"之后没有别的动静"这种话不说），取最新的那一件：它是一条没有结束记录、进程也没了的命令，或者 Studio 的一轮被停下、出错、做到一半断了，而且没有 agent 开着，才是 `stopped`（"AI 停下了：渲染中断了。"，下面一行是什么时候、到第几帧、之后没有别的动静、下一站）；做这支片子的 agent 还开着：它不是 Studio 自己那一列起的（往上找它的父进程，没有 `tools/desk/desk.py`），是 `agent_outside`（"这支片子开在这个窗口外面的 Claude Code 里；在这里打的字，它收不到。"，下一行"要它接着做，回到它那边说一句。"，"在这里另起一个 AI 做这支片子"降成第二行，点之前先问一次，问的话就是"外面那个 Claude Code 还开着。两个一起做，可能改到同一处。"（`act.sure`、`act.sure_note`）；`facts.program` 是它的程序名）；是 Studio 自己那一列起的，是 `agent_open`（"现在没在做什么；上次做这支片子的 Claude Code 还开着。"，"让 AI 接着做"降成第二行、点之前先问一次）：只在这个 agent 程序最近一次做的就是这支片子，或者这支片子最新的动静在 6 小时以内时这么说；一个开了很久、做过许多支片子的程序（比如 Studio 那一列背后的那个）不让它做过的每支片子都显得"开着"，那些片子照常说它们自己的情况，再加一句"做过它的 agent 程序还开着，可能在忙别的片子。"；各站都过了还没交付是 `ship_missing`；下一步是装引擎是 `setup`；其余是 `idle`（"现在没有命令在跑。"，下面一行"12 分钟前，……"）。一条命令出错结束（`check` 没过、`gate` 拒绝）是它的结果，不是停下了：写成"3 分钟前，检查查出 2 处要改"，下一步还是 agent 的。

  终端里 `bin/vh status` 在 `next:`、`run:`、`read:` 那几行后面打印 `now: <英文那一句>`，有 `more` 时下一行缩进两格，要人在 Studio 里做的再一行（"the person does this in Studio: …"）：不写要对 agent 说的话，也不印 `bin/vh studio` 这种命令，读它的常常是 agent 自己。`idle`、`setup`、`agent_open`、`no_record` 时不打印，`next:` 那一行已经说了，这一屏要短。原来的各行（`stops:` 在第二行、`next:`、`read:`）字和先后都不变：agent 每一站都读它们。
- `plan`：这支片子的打算，一句（`{zh, en}`，比如"30 秒竖屏，有旁白，中间停两次给你看：立意和初版"）：BRIEF 的 Output 一行的时长（`exactly 30s`、`2 min 30 s`、`1:30`、`60–90s`，`tools/gatecheck.py` 的读法；还是模板的 `{…}` 不算）和画幅、Language 一行的 narration（这一格就是否定、或者以否定开头的（none (music only)、无旁白、不要）才是没有旁白，"TTS voice, no music""Charon，不要背景音乐"里的否定说的是别的，照样是有旁白；以 song / 歌开头是配一首歌；待定、TBD、? 这种说不清的不写；其余是说了一个声音，就是有旁白），和这支片子自己的停。计划按 `stations` 的顺序列出 `stops` 的 gates 和 checkpoints，略过标成 `skipped` 的站。`Director` 点名的待定事项与对应的关卡或检查点一起列出，同一件事只列一次。已经在 `DECISIONS.md` 定下的事项不再列出。例如 `quick` 加 `concept=own, outline=own` 会显示“中间停下给你看：立意、大纲”。没有要停的地方才显示“中间不停，做完给你看”。这句话只在 `--json` 和 Studio 里显示。
- `review`：`current`（这一轮的页名）、`page`、`desk`（总是 `null`：这个 Core 不起审阅台服务，字段留给旧客户端）、`unread`（人交了、还没有 agent 取走也还没答过的提交，哪一轮的都算，从旧到新：`round`、`file`、`late`（这一轮被取走以后补交的）、`items`、`decisions`；有就排在下一步的最前面，文字版另起一行 `unread:`）、`taken`（每份取走的提交：`t`、`program`、`by`）。
- `holder`：开着这支片子的 agent 程序（`program`：claude、codex……），和它是不是在 Studio 窗口外面（`outside`）；没有就是 `null`。Studio 说"谁会来取你的意见"时叫它的名字。
- `open`：`review_items`（客户端提交里标了要改、疑问，而 REVIEW.md 那一节还没写定了 / 改了的条目：`round`、`file`、`target`、`status`、`label`、`text`）、`facts_to_verify`（NOTES.md 待核实里没打勾的）。
- `renders`：`out/`（不含 `out/versions/` 和 `out/proxy/`）、`renders/`、`media/` 往下三层的视频（不含 Manim 的 `partial_movie_files/`），新的在前，最多 10 个：`path`、`size`、`mtime`、`render`（`.render.json` 的帧数、帧率、像素、时间段）、`patches`、`delivery`（它是 `bin/vh deliver` 出的上传版时）、`check`（它最近的检查记录）、`version`（它是哪一版的当前文件，见下面"版本"）。`deliveries`：`bin/vh deliver` 的记录（`record`、`output`、`master`、`time`；接口 19 起有 `master_changed`：做完上传版以后母版又换了，按大小认，母版不在这台机器上算没换。最近一次交付是这样时，交付站回到 `in_progress`，`again` 是要重新交付的那支）。
- `versions`：版本记录（下面"版本"）的摘要，还没有记录时是 `null`：`record`、`keep`、`current`、`kept_bytes`、`stamp`、`last_switch`、`keeps`（接口 16 起提供，来自 `.ovh/keeps.json` 的未结束保留项摘要列表 `id`/`film`/`track`/`seconds`/`version`/`lasts`/`said`，记录无法读取时为 `null`）、`list`（每版 `id`、`at`、`t`、`film`、`file`、`state`、`made_by`、`from`、`note`、`changed`、`frames`、`pixels`、`check`、`snapshot`、`editable`，不可编辑时另有 `editable_why`）；记录读不了时是 `{"error"}`。
- `check`：最近一次 `bin/vh check` 的记录摘要：`record`、`video`、`at`、`verdict`、`exit`、`counts`、`fails`（前三条）、`stale`（视频不是检查时的那一支了：检查记录里的 `size` 或 `mtime_ns` 和视频现在的不同；没有这两个字段的老记录，看视频的修改时间是不是比记录晚，见"检查记录"）。
- `activity`：`running`（正在跑的命令）、`listening`（在跑的 Studio 服务和它等提交的命令：是在等人，不是在干活）、`recent`（最近结束的五条），每条是下面活动记录里的一个 run。
- `media`：客户端播放和拖动要的文件，都是相对项目的路径，只读、不算什么：`film`（当前片子：最新的当前版，否则 `bin/vh check` 取的那支；都没有是 `null`）、`version`、`from`（`versions` 或 `newest`）、`proxy`、`thumbs`（它的 `thumbs.json`）、`peaks`（它的记录），还没做的是 `null`；`stale`：其中不是这支片子做的（记录里的大小和修改时间对不上），比如 `["proxy"]`，对应的命令再跑一遍就是新的。
- `assets`：素材台账的摘要（`tools/assets/uses.py` 的 `overview`，下面"素材台账"）：`ledger`（有台账时是 `assets/ledger.json`，否则 `null`）、`records`（没删的记录条数）、`removed`、`uncleared`（许可有风险的：NC、ND、BY-SA、未知）、`not_taken`（其中这一档许可策略不收的）、`aigc`、`unregistered`（成片的页面载了、台账没有的素材个数；还没有一支成片记下载了哪些文件时是 `null`）、`films_known`（记下了的成片数）、`policy`、`policy_from`、`budget`（和 `bin/vh assets list --json` 的 `budget` 同一个形状，见下面"素材台账"）、`error`（台账或 Budget 一行读不了时）。不算哈希，很快。
- `cast`：项目 `cast/` 里的定稿参考（`tools/cast.py` 的 `overview`，`bin/vh cast`），没有这个文件夹时是 `null`：`entries`（条数）、`by_kind`（`character`、`costume`、`prop`、`set` 各几条）、`final`（定稿的条数）、`failures`（`bin/vh cast check` 会报的失败数，例如参考图在记录之后改过）；读不了时是 `{"error"}`。只读文件，算参考图的哈希。
- `research`：项目 `research/` 里的调研（`tools/scout/scout.py` 的 `overview`），没有这个文件夹时是 `null`：`scout`（`bin/vh scout` 的记录：`file`、`records` 行数、`latest` 看过的视频和帖子数、`films` 其中当作自己的片子记的、`last` 最后一条的 `fetched_at`）、`hot`（`days` 有热榜快照的天数、`first`、`last`）、`refs`（`bin/vh ref` 的参考：`file`、`records`、`error`）、`web`（`bin/vh web` 存下的网页：`file`、`records`、`error`、`last` 最后一条的 `retrieved`）；读不了时是 `{"error"}`。只读文件，不联网。

### 一支片子的文档写了什么：`bin/vh artifacts read <项目> [--json]`

上面"人写的文档怎么读"那些读法读出来的东西，客户端照它显示（`tools/project_reader.py`；`bin/vh status`、`bin/vh review` 读的也是它）。只读，不开浏览器、不跑 ffprobe，不记日志。`--json`（`version` 是 1）：`lang`（这一轮页面的语言，否则 BRIEF 的 Review language，否则 zh）、`project`（`slug`、`title`、`effort`、`paused`）、`stage`（这一轮的页面在 playbook/01 总表里是第几步，没有页面是 0）、`spec`、`concept`（BRIEF 的 Content）、`outline`（大纲表一行一段，时间是秒，写小节的按配乐的节拍换成秒）和 `outline_blank`（还是模板的行有几行）、`captions`（SCRIPT.md 的表）、`facts` 和 `fact_todo`（NOTES.md 的素材清单和待核实）、`ideas`、`packaging`（没有 PACKAGING.md 是 `null`）、`ledger` 和 `agent_decided`（DECISIONS.md；模板里的示例行不算）、`history`（REVIEW.md 里有原话或定了的节）、`rounds`（每一页审阅 `gate-<n>.json`：合并了 include、形状整理成一样的，按审阅的顺序，最后一页是这一轮）、`feedback`（最新的 200 份提交）、`shots`（镜头表：`shots.json`，或剪辑表解出来的段，没有是 `{}`）、`music`（节拍文件，没有是 `{}`）、`docs`（每份文档转成的 HTML；`blank`：还是模板原样，没人写过）、`warnings`（读不了的地方，一句一条：一张表读不出来就当原文显示，在这里说）。每一项的形状见 `bin/vh artifacts -h` 和 `tools/schemas/output/artifacts-read.schema.json`。一份记录的形状不对，读不下去（比如一页审阅的 `decisions` 写成了数字）：退出码 2，`code` 是 `invalid`，`bin/vh artifacts list` 说是哪个文件。

### 在自己的窗口里显示审阅页：`bin/vh review <项目> [页] --body`、`--stage <片子>`、`--words`

`bin/vh review` 平常是出一页静态的审阅页。客户端要在自己的窗口里显示时用下面几个开关，它们只打印，不写文件，也不记日志：

- `--body`：这一页的正文，和静态页、审阅视图同一份标记（`tools/review.py` 的 `page_for(…).body()`）。不给页名就是这一轮那一页。不是这一轮的页，找不到的文件收在一处折起来轻声说，不当成要修的错摆在最上面。`--live`：一个发出去的按钮，不是一句要复制的回复；`--lang zh|en`：页面自己的字以外，四周的字用哪种语言。加 `--json` 是一份记录：`html` 就是正文，另有 `gate`、`current`（是不是这一轮）、`this_round`、`title`、`lang`、`take_all`（照推荐回复的那一句）、`errors`、`warnings`、`summary`、`cards`（要定的事做成的小卡片，HTML）、`marks`（时间尺上的标记：`kind`、`t`、`t1`、`id`、`note`、`target`）、`not_reviewed`、`decisions`（`id`、`question`、`recommend`、`options`）。
- `--stage <片子>`：这支片子放进审阅视图的播放器，带着项目大纲和镜头表的时间尺（`stage_for`）。`<片子>` 是项目里的一个视频文件（`.mp4`、`.webm`、`.mov`、`.m4v`），写从项目开始的路径（`out/draft.mp4`），不能带 `..`。`--json`：`{"version": 1, "tool", "film", "html"}`。
- `--link-base URL`：配 `--body` 或 `--stage`，项目里的文件链接成 URL 接上它从项目开始的路径（按 URL 的规矩转义，`/` 不转）；不给就和静态页一样，是从 `out/review/` 出发的相对路径。
- `--words`：不带项目，打出审阅页四周的字（中英各一份）和各站的名字；`--json` 另有 `page_n`、`other_page`：页名是某一站的 id 加一个字母（`2b`），就是那一站的名字接上 `page_n`，`n` 是字母的序号（b 是 2）；别的名字（`final`）是 `other_page`，`g` 换成页名。客户端照这个拼页名，不用自己写这几句字。

没有这一页、不是 JSON、还有占位没填、字段形状不对：退出码 2，stderr 说为什么（`--json` 时 `code` 是 `not_found` 或 `invalid`）；片子不在项目里：退出码 2，`not_found`；不是视频文件：退出码 2，`usage`。这几个开关要写全，不认缩写（`bin/vh` 按写全的词决定不记日志）。字段见 `bin/vh review -h` 和 `tools/schemas/output/review-body.schema.json`、`review-stage.schema.json`、`review-words.schema.json`（`status --words` 的是 `status-words.schema.json`）。

### 活动记录：`bin/vh activity <项目> [--json] [--follow] [--limit N]`

每条作用在项目上的 `bin/vh` 命令往 `<项目>/.ovh/activity.jsonl` 追加 JSON 行；只读的 `status`、`activity`、`artifacts`、`projects`、`doctor`、`timeline --resolved`、`history list`、`history diff` 不记，找不到项目的命令也不记。客户端为了显示自己跑的命令（缩略图、波形）加环境变量 `OVH_ACTIVITY=0`，也不记：没有人在做这支片子，最后一次活动不该变。项目从参数里找：第一个是文件夹或文件（含 `--out=f`、`voice=f` 这种）的参数，往上最近的带 BRIEF.md 的文件夹；`review`、`gate` 这些也认 projects/ 下的项目名。每行都有 `v`（1）、`event`、`t`（epoch 秒），属于某条命令的还有 `run`：

| event | 字段 | 谁写 |
|---|---|---|
| `start` | `cmd`、`args`（照打的写，但不写秘密：名字（`=` 前那段）里带 key、token、secret、pass、auth、cred、cookie、header、bearer 的选项和 `名字=值` 的值，大写的 `NAME=值`、单字母选项后面的值，URL 里的 `用户:密码@`、查询参数的值和 `#` 后面，Bearer token，名字像秘密的 header，像 key 的参数，都写成 `…`；最多 24 个）、`cwd`、`pid`、`project`（这条命令所在文件夹的真实路径，复制出来的一份不算它；路径太长时没有）、`parent`（由另一条 `bin/vh` 起的）、`agent`（不是由另一条 `bin/vh` 起的那一条：往上最近的一个 agent 程序（claude、codex、dsh、opencode、gemini……，或者跑着其中一个的 node、bun），`{pid, start}`，`start` 是它开始的时刻（epoch 秒，`ps` 的 `etime` 算的）；名字整个对上才算；没找到、没有 `ps`、或者 `OVH_ACTIVITY_AGENT=0`（检查用：它们自己的命令不该算到跑检查的那个 agent 头上）时没有。同时把这个 agent 最近做的是哪支片子写进 `$XDG_CACHE_HOME/ovh/agent-work/<pid>.json`（一个程序一个小文件，整个替换）。Studio 靠这两样知道做这支片子的 agent 还开不开着） | `bin/vh` |
| `progress` | `done`、`total`、`unit`（`render`：frames，开头、每 15 s、结尾各一行；`patch`、`proxy`：frames；`tts`：lines；`thumbs`：pictures；`deliver`：percent，另有 `pass`、`passes`：这一行是第几遍；这些最多 5 到 10 s 一行，第一行和到头的一行总写） | 工具 |
| `note` | `summary`（一行）、`outputs`（写了哪些文件，项目里的写相对路径）；为什么失败的那一条：`level`（`error`）、`code`（`tools/jsonerr.py` 的错误码）、`summary` 是那句话；`kept`（工具被停下时，留了什么可以接着做：`render` 的 chunk、`tts` 的句子）；`gone`（`true`：`bin/vh cancel` 发现这个 pid 已经是别的进程，这条命令读出来是 `gone`） | 工具：render、patch、review、gate、mix、qa、tts、check、`versions compare`、Studio 等提交的命令、`versions use`；为什么失败：`tools/jsonerr.py` 和 `bin/vh` 的 `vh_fail`，render、patch 自己 |
| `end` | `exit`（退出码；Ctrl-C 是 130，写完 `bin/vh` 再用 SIGINT 结束自己，调用它的 shell 才知道是 Ctrl-C；自己处理信号 n 的工具（Studio 的服务和它等提交的命令）停下时是 128 + n；被 TERM、HUP 直接杀掉的命令当场结束，没有这一行，读出来是 `gone`）、`duration`（秒；没有 `EPOCHREALTIME` 的 bash，比如 macOS 自带的 3.2，只到整秒）、`cancelled`（`bin/vh cancel` 停的：`true`，`exit` 是 130 或 143） | `bin/vh` 的 EXIT trap；`bin/vh` exec 进去的工具（render、patch、frames 这些页面工具，gate；Studio 的服务）自己写 |
| `feedback` | `round`、`file`、`items`（按状态计数）、`decisions` | 客户端存下一份提交时；不属于哪条命令 |

`bin/vh` 把这条命令交给它起的进程：环境变量 `OVH_ACTIVITY_LOG`、`_RUN`、`_PID`、`_T0`、`_CMD`。不写进去的：环境变量、key、文件内容。每行一次 O_APPEND 的 write，几条命令同时写也不会把行写乱：`bin/vh` 写的不超过 1 KiB（bash 的 printf 会把更长的一行拆成 1024 字节一段段写），Python、Node 写的不超过 4 KiB；写不进去（磁盘满、项目只读）就丢掉这一行，命令照常跑完、不多说一句。

`--json` 是 `{"version", "project", "log", "runs", "events"}`。`runs` 里每条命令一项：`run`、`cmd`、`args`、`cwd`、`pid`、`parent`、`start`、`end`、`exit`、`duration`、`summary`、`outputs`、`progress`、`state`、`error`（为什么失败，工具说得出时是 `{"code", "message"}`，否则 `null`）、`cancelled`（`bin/vh cancel` 停的）、`kept`（留了什么可以接着做，否则 `null`）。`state` 是 `running`（没有结束行，进程还在，开始不到 7 天）、`ok`（退出码 0）、`failed`、`gone`（没有结束行，进程也没了：被杀掉，或者机器重启过）。`events` 是不属于命令的行（`feedback`）。`--follow` 先打印最近的，再一行一行跟着打印新的；加 `--json` 是一行一个 JSON。读的时候，读不了的行跳过，类型不对的字段丢掉（`outputs` 不是列表、`summary` 不是字符串……），一行坏了不会让 `activity`、`status` 或客户端停下来。只读日志最后 4 MB。

### 复审记录：`out/review/revisions/<id>.json`

人在客户端里拿一条意见和两版成片对照复审时，客户端写这份记录（`made_by: "app"`，schema 是 `tools/schemas/review-revision.schema.json`），两版成片的完整副本放在 `out/review/revisions/media/`，按内容摘要复用，以后重渲染同名文件，已经发去复审的一对仍能播放。复审通过或要求再改，和其他提交一样进 `out/review/feedback/` 和 `REVIEW.md`。`bin/vh status --json` 的 `review.revisions` 带上每条的答复和文件状态；`bin/vh clean` 保留记录和副本。

`before`、`after` 各是一份副本：`file`（副本，文件名是它的 sha256）、`source`（从哪个文件复制来，相对项目）、`sha256`、`size` 和 `mtime_ns`（副本自己的）、`duration`、`audio`；可选的 `version`（复制时它是哪一版，照 `bin/vh versions --json` 写，如 `v1`）和 `film`（那一版的片子路径）。`bin/vh versions audit --revision` 先核对副本还是记录里那份字节（大小、修改时间，再算 sha256），再认它是哪一版：写了 `version` 就用它，要那一版的片子正是副本这份字节（原版已不在时记为 `null`，继续比较副本，不据文件大小认版）；没写，就在复制来的位置（那里现在的版本、片子路径是它的版本、`out/versions/<id>/` 里的那一版）里找字节相同的唯一一版。认不出就是 `null`。

### 版本：`bin/vh versions <项目> [--json]`

项目里的视频每经 `bin/vh render`、`bin/vh patch`、`bin/vh mux`（接口 19 起）出一次，就是这支片子的一版（`tools/versions.py`），记在 `<项目>/out/versions/versions.json`。项目外的视频不记；`OVH_VERSIONS=off` 也不记，这时 render 照旧直接盖掉原来的文件，但保留项仍在保护当前版时会拒绝覆盖。

- **旧的片子怎么留**：render、`patch --in-place` 或 `mux` 要盖掉的那支片子，先整个挪进 `out/versions/<id>/`（连同 `.render.json`、`.mux.json` 和它的检查记录；只是改名，不复制，不花时间）。路径上原有的文件不是这几条命令出的（手放的、有记录之前出的），先记成一版 `found` 再留。`out/versions/` 里的东西从不被覆盖（编号也跳过那里已有的文件夹），记录跟着字节走：片子一挪就记它的新位置。路径上是一个链接时，换掉的是链接本身，它指向的文件不动（和有版本之前一样，`OVH_VERSIONS=off` 也是）。输出落在 `out/versions/` 里的 render 和 patch 在画之前就拒绝（退出码 2）。`patch --in-place` 只在路径上还是它切开的那支片子时（大小和修改时间）才放进去；中途被换过就不动它，新片放在旁边，退出码 1。新片放不进去时放在旁边一个没人用的名字（`<stem>.new.mp4`、`.new-2.mp4`……）。
- **默认按磁盘留**：挪走之后磁盘还剩它两倍大小、并且至少 5 GB，才留在项目里；每支片子最多留 `OVH_KEEP_VERSIONS`（默认 3）个旧版，多出来的最旧那个、或者磁盘留不下的，移到废纸篓（`<项目名> v2` 这样一个文件夹），在命令的输出、活动记录和这份记录里都写明；从不直接删。`bin/vh clean` 按它的规矩修剪旧版（先列出，`--yes` 才移到废纸篓，`--keep-versions N` 每支片子留最新的 N 个）。
- **`versions.json`**（`"version": 1`）：`next`（下一个编号）、`versions`、`events`（`use` 的记录：`t`、`at`、`event`、`id`、`film`、`displaced`、`project_restored`、`snapshot`、`saved_before`）。每版：`id`（`v1`、`v2`……不复用）、`n`、`t`、`at`、`film`（出片时的路径，`use` 放回这里）、`file`（现在字节在哪：当前就是 `film`，留着的在 `out/versions/<id>/`，进了废纸篓是 `null`）、`sidecar`、`made_by`（`render`、`patch`、`mux`、`found`；以后可能再加，客户端遇到不认识的照常列出来）、`from`（render：它替掉的那一版；patch：它从哪一版改来；mux：画面是哪一版，那支画面不在记录里时是它替掉的那一版）、`note`（`--note`）、`changed`（mux 的是 `sound`、`audio`（音轨的路径）和 `picture`：`same` 是画面和 `from` 那一版逐包相同，`unknown` 是说不准）、`size`、`mtime`、`frames`、`fps`、`pixels`、`span`、`edit`（剪辑表的片子：`path`、`sha256`、`resolved`，它从哪份剪辑表渲来）、`check`（留下时一起存的检查记录）、`problems`（render 报了问题的帧数，有才写）、`gone`（`at`、`why`：为什么不在了）、`snapshot`（接口 15 起：`.ovh/snapshots/manifests/<id>.json` 的快照编号，没有快照的旧版或 `found` 版是 `null`）、`snapshot_skipped`（快照跳过的文件与原因，有才写）。
- **`changed`**：render 是 `{"whole": true}`（剪辑表的片子另有 `entries`：画了哪些段）；patch 是 `{"whole": false, "frames": [[a, b]…], "seconds": [[s, e]…], "drawn": [[A, B]…], "shots": [...], "asked": {"shots", "chapters"}}`：点名的帧（含两端）、对应的秒、为了对上关键帧实际重画的帧、这些帧跨过的镜头（项目有 `shots.json` 用它，否则用页面的 `window.film.shots`），`asked` 是 `--shot`、`--chapter` 原样点的名；剪辑表的片子另有 `entries`：重画的窗口碰到的段。
- **`--json`** 输出 `{"version": 1, "project", "record", "keep", "current": {片子路径: id}, "kept_bytes", "stamp", "last_switch", "keeps", "versions", "events"}`；`stamp` 是当前版本状态的确定性摘要，供并发切换校验；`last_switch` 是最近一次 `use` 事件（或 `null`）；`keeps`（接口 16 起）是 `.ovh/keeps.json` 里未结束的保留项摘要（`id`、`film`、`track`、`seconds`、`version`、`lasts`、`said`），保留记录无法读取时为 `null`；每版另算 `state`：`current`（它的路径上就是这些字节）、`kept`（在 `out/versions/` 里）、`trashed`、`gone`（不在记录说的地方了）、`changed`（它的路径上现在是别的字节：在 render 和 patch 之外被换掉了），按文件大小和修改时间判断；`editable`（是否具备完整可恢复的工程快照）与 `editable_why`（不可恢复时的原因）；`check` 是它的检查记录摘要（当前版取 `out/check/` 里属于它的那份：记录里的 `size` 和 `mtime_ns` 和它现在的一样，没有这两个字段的老记录看是不是比它新；留着的版本，记录若带着这两个字段而和它们不一样就不给）：`verdict`、`at`、`counts`、`record`。读不了的记录：退出码 2；render 和 patch 遇到它会把它改名成 `versions.json.bad-<时间>` 留着，另起一份，不因此失败。

`bin/vh versions compare <项目> <vA> <vB> --t <秒> [--wipe [0.5]] [--out f.png] [--json]`：两版在 `--t` 秒显示的那一帧（第 floor(t·fps) 帧），并排（vA 在左）或擦除对比（线左 vA、线右 vB，默认在一半处），每边最宽 1920 px；默认写到 `out/check/versions/<vA>-<vB>-t<秒>.png`。PSNR（dB，RGB；尺寸不同时把 vB 缩到 vA 的大小）是从两支编码后的片子解出来的帧算的，两边都带着 x264 的损失，所以它说的是两支片子在那一刻差多远，不是两版页面画得差多远。`--json`：`{"version", "project", "t", "a": {"id", "file", "frame", "fps"}, "b", "psnr"（数，或 `"inf"`）, "layout", "wipe", "image", "from": "the encoded films"}`。

从接口 12 起，`bin/vh versions audit <项目> <A> <B> [--span s-e]… [--change picture|sound|both] [--level packets|full] [--min-psnr 40] [--json]`，或 `bin/vh versions audit <项目> --revision <id>`：两版之间改了什么，画面和声音分开说：改在哪，和人点名要改的那几秒（`--span`，按 A 的时间，可以给几段；`--revision` 取复审记录的 `span`、意见原话和两份副本）比有没有越界，哪些地方没法下结论。A、B 是版本号（`v3`）或视频文件。`--change` 说点名的那几秒里哪一轨可以变（默认 `picture`；在那几秒里、但这一轨本该不动的变化照样算越界，`in_span` 为真）。只读，什么文件都不写；找到什么退出码都是 0。

证据从便宜到贵，每一轨分开取：
1. **时间线**：帧数、帧率、尺寸；每帧显示的时间要从 0 起、按帧率等距（可变帧率的帧号对不上秒，不往下比，记 `unverified`）；播放器怎么显示它：显示矩阵转了、镜像了，或像素宽高比和 A 不同，每一帧看上去都变了，记 `differs`；色彩标记不同，光看像素说不准看起来怎样，记 `unverified`。声音：有几条音轨、先播哪一条（标为默认的，没有就是第一条），比的就是两边先播的那条，有不止一条时其余的没比，记 `unverified`；采样率、声道数和声道布局，不同就不逐样本比；起点和长度。对不上的一轨不逐秒比，记 `unverified` 并写明原因；例外两种：声音的每个包字节都相同、整体挪了同一段时间，记 `moved`（秒，B 比 A 晚为正）；声音的结尾相差不超过 0.05 s，前面照比，只有一边有的那一截记 `gone` 或 `added`（有损编码的结尾可能是编码器补的空白，那就是 `unverified`，要去听）。
2. **包**：一个 GOP 的包（字节和时间；H.264、HEVC 按 Annex B 带着参数集算摘要，所以从关键帧切开再接回去的片子和原片算得一样）全都相同、前一个 GOP 也相同，这些帧就是同样的帧；声音还核对编码、解码配置、包的附带数据和丢弃标记。字节序或解码增益不同，单靠包不能认定声音相同。
3. **解码**，只在包不同的地方：每帧对 A 的同一帧算 PSNR（∞ 是像素相同；不低于 `--min-psnr` 是 `close`；更低是 `changed`）；声音按它自己的采样率、逐个声道解码，按时间戳从 0 排好，以百分之一秒为一小段、十小段合起来判断（点名范围的两端会把它切开）：每个声道的 B − A 都是静音，就是样本相同；每个声道都比 A 低 15 dB 以上是 `close`；不到是 `changed`。`close` 只说按这个量度差得少，不说是不是重新编码造成的，也不替人判断看不看得出、听不听得出。有损编码会把一处改动带到前后 0.05 s：声音可以改的点名范围，只有完全落在范围里的小段才是 `asked`，范围两端 0.05 s 以内的是 `beside`，在那里变了记 `unverified`（可能是编码带过去的，也可能真改了，要去听）；无损编码（PCM、FLAC 等）只有被范围端点切开的那一小段是 `beside`。`--level packets` 不解码，包不同的地方记 `unchecked`，长片几秒就完。
4. **版本记录**只解释、不证明：B 是从 A 一路 patch 来的（盖在原片上，或另存成别的文件，沿每一版的 `from` 往回找），点名之外、只为对上关键帧而重画的帧记成 `beside`（变了照样算）；B 是 render 出来的，整支都重画过；中间只是 `mux` 套了声音、画面照旧的那一版，画面接着往回找。

`--json`：`{"version": 1, "project", "level", "a", "b", "revision", "asked", "timeline", "picture", "sound", "keeps", "seek"}`。
- `a`、`b`：`file`、`version`（认不出是哪一版就是 `null`；`--revision` 的副本怎么认见"复审记录"）、`made_by`、`duration`、`picture`（`codec`、`size`、`fps`、`frames`）、`sound`（先播那条音轨的 `codec`、`rate`、`channels`、`start`、`duration`），没有的那一轨是 `null`。
- `revision`：`{"id", "said", "target"}`，没给 `--revision` 是 `null`；`asked`：`seconds`（`[[s, e]…]`）、`change`（可以变的轨）、`said`（意见原话）。
- `timeline`：`same`、`notes`（两版对不上的地方，一句一条）。
- `picture`、`sound`（两边都没有这一轨是 `null`）：`verdict` 只看点名范围以外：`differs`（有一处变了、声音挪了、一轨没了或多了、画面显示得不一样了）、`unverified`（没有这些，但有地方没查或说不准）、`unchanged`；`exact`（`unchanged`，而且处处是同样的字节或样本）；`moved`（只有声音有）；`asked`（`changed`：点名的地方变了没有，`false` 是原样回来，`null` 是没查；`redrawn`：点名的地方是不是重新出过；`seconds`；没点名或这一轨不许变是 `null`）；`redrawn`（记录说的重画：`how` 是 `patch` 或 `render`，`frames`、`seconds`；说不出是 `null`）；`regions`（不相同的地方：`seconds`、画面另有 `frames`、`where`（`asked`、`beside`、`outside`）、`kind`（`close`、`changed`、`unchecked`、`gone`、`added`、`moved`）、`in_span`、`psnr` 或 `snr`（这一段最差的一处，dB）、`why`（这一段为什么说不准，或为什么整支都算变了，有才写））；`checked`（证明过的范围和凭什么：`packets`、`decoded`）；`unverified`（`seconds`、`why`）。
- `keeps`（接口 13 起提供）：`known`、`why`、`items`。保留项按片子认：B 那一版（认不出就按 A）沿 `from` 前后连起来、加上同一个路径上的各版，是同一支片子；另存成别的文件的 patch 也算，另起路径、从头 render 的不算。`known` 为假是说不准哪些保留项管得着 B：两边都不是项目里的版本、也不在哪支片子的路径上，复审副本认不出是哪一版，保留记录或版本记录读不了；`why` 说为什么，这时 `items` 可能不全（为空不等于没有）。`known` 为真、`items` 为空，才是查过、没有管得着的保留项。`items` 是这支片子每一条没结束的保留项，拿它那一版的这条轨、这几秒和 B 比，不管点名改的是哪里：`id`、`film`、`track`、`seconds`、`version`、`lasts`、`said`，加上 `status`（`held`：包相同或样本、像素相同；`held_close`：差得少，按 PSNR 或电平，要去看、去听；`broken`：变了，`regions` 说在哪、怎么变的；`unverified`：没法下结论，`why` 说为什么，比如那一版不在项目里了、时间线对不上、`--level packets` 没解码）、`regions`（`seconds`、画面另有 `frames`、`kind`、`psnr` 或 `snr`、`why`）、`why`。
- `seek`：点名范围以外要看、要听的地方，按时间排：`t`、`track`、`where`、`kind`。

复审记录的副本不见了、或者不再是写意见时那份字节（大小、修改时间或 sha256），两轨都是 `unverified`，`timeline.notes` 说是哪一份；记录里的 `id` 不是它的文件名，就不读它（退出码 2）。退出码：0 查完了，不管查到什么；1 版本或文件不在、ffmpeg 失败；2 用法错、没有这个项目、按版本号点名时记录读不了。`audit` 只读，不记进活动记录。

从接口 13 起，`bin/vh versions keep add <项目> <vN> --track picture|sound [--seconds s-e] [--lasts film|round] --said "<原话>" [--by <谁记的>] [--json]`、`keep list <项目> [--all] [--json]`、`keep end <项目> <kN> --how released|round-over --said "<原话>" [--by …] [--json]`：人说要保留的部分，记在 `.ovh/keeps.json`（schema `tools/schemas/keeps.schema.json`）。一条保留项说的是：哪支片子（`film`，版本记录里的路径）、哪条轨（`picture` 要给 `--seconds`；`sound` 不给就是整条）、以 vN 的样子为准、管多久（`film`：直到人说可以动；`round`：这一轮修改，人收下一版或放弃这一轮时由客户端结束）、人的原话（`said`，照抄，谁记的写在 `by`，助手代记也要原话）、什么时候。`end` 记下什么时候、怎么结束的（`released` 人说可以动了，`round-over` 这一轮结束了）和原话；什么都不删，`list --all` 连结束的一起列。`round-over` 只结束管这一轮的保留项：客户端在人收下一版或放弃这一轮后，按这一轮自己建的 id 逐条结束，重复调用无害（已结束的照样返回，退出码 0）；管整支片子的保留项拒绝 `round-over`（退出码 2，`code` 是 `refused`），只有人说可以动了才用 `released` 结束。
- 保留项管的是一支片子，不只是一个路径：它那一版沿 `from` 前后连起来的各版、加上同一个路径上的各版（render 盖掉的、`patch` 另存成别的文件的、`use` 放回去的，都是这支片子的一版）；另起路径、从头 render 的片子是另一支，不受管。
- 路径大小写不同时，先核实磁盘上是不是同一个文件。`patch` 另存按实际读的源片找上一版，其他片子即便大小和修改时间都一样也不会串进来。源片中途移走时，只在原路径的版本里找。若有保留项要继承却认不准上一版，保留现有输出，把这次生成的片子放到旁边。
- 旧记录可以没有 `from`。中间版已清理，只要版本记录还在，仍能往回查。明确写了上版却找不到、版本号重复或引用成环时，`patch` 先保护所有生效的画面保留项，`audit` 会给出 `keeps.known: false` 和原因。
- 有保留项时，清理和替换前还会核对原版文件与版本记录。索引缺失、记录残缺、原片时间戳对不上或不能唯一确认原版时，暂停清理，拒绝覆盖。原版文件丢了只拦它那支片子（同一个路径）的替换，别的片子照常出。先检查原片和 `out/versions/versions.json`，别用重新渲染覆盖现有记录。渲染器会把已生成的新版另存到原片旁边。
- 没结束的保留项钉住它那一版：`OVH_KEEP_VERSIONS`、磁盘不够、`bin/vh clean` 都不会把它挪进废纸篓（`bin/vh versions --json` 里这一版带 `held_by`）；它是当前片子时也一样，旁边另有成片（`out/final.mp4`）时 `clean` 也不把它当草稿挪走。`clean` 在挪草稿和旧版之前，在版本锁下再读一遍保留记录；`add` 也要先拿这把锁，所以期间新加的保留项照样算数。
- `bin/vh patch` 被点名要画的帧落进一条管得着这支片子的画面保留项，就在画之前拒绝（退出码 2），说出是哪一条、怎么结束它。只为对上关键帧多画的那一截碰到它不拒绝：那些帧本来就要原样回来（PSNR 检查管着），`audit` 也会报。整片 `render` 和 `mux` 不拦。版本记录读不了、说不准这是哪支片子时，每一条没结束的画面保留项都算数。
- `versions audit` 拿每一条管得着 B 的保留项和 B 比（上面的 `keeps`）。
- `--json`：`add` 和 `end` 是 `{"version": 1, "project", "record", "keep"}`，`list` 是 `{"version": 1, "project", "record", "keeps"}`；每一条是记录里的样子，加上 `state`（`open`、`ended`）、`version_state`（那一版在版本记录里的状态，查不到是 `unknown`）、`version_file`。退出码：0；1 版本、轨或保留项不在（进了废纸篓的版本没有东西可留）；2 用法错（`said` 是空的、画面没给秒数、秒数超出片长）、没有这个项目、记录读不了、`round-over` 碰上管整支片子的保留项。
- 保留记录整份读，不全就是读不了：每一条要有 `id`（`k` 加数字，不重复）、`film`、`track`、`version`、`lasts`、`said`、`at`，`seconds` 是 `[s, e]`（画面必须有），`ended` 有 `at`、`how`、`said`。读不了时文件原样留着、说出哪里不对好去修；`add`、`end` 拒绝，`patch` 拒绝，修剪和 `bin/vh clean` 一个旧版、一支草稿都不动，`audit` 照样比两版，`keeps.known` 为假、`why` 说原因。版本记录读不了而有没结束的保留项时，`clean` 也不动草稿和旧版（它认不出哪支是被保留的）。`add` 和 `end` 记进活动记录，`list` 不记。

`bin/vh versions use <项目> <vN> [--project | --video-only] [--expect-current <vM>] [--expect-stamp <stamp>] [--snapshot <pN>] [--json]`：让 vN 重新成为它路径上的当前片子。路径上现在的那支先挪进 `out/versions/` 留着（这里从不进废纸篓，也不按数量修剪），它在 `out/check/` 的检查记录跟着挪走；vN 的文件、`.render.json` 和它自己的检查记录放回原处。接口 15 起，若 vN 绑有可编辑工程快照（`.ovh/snapshots/`，由 `render` 和 `patch` 自动捕获，按内容去重并跳过 `REVIEW.md`、`.ovh/`、`out/`、隐藏文件、链接与疑似密钥的文件，大于 `OVH_SNAPSHOT_MAX_FILE`（默认 64 MiB）的文件仅按 sha256 校验引用），`use` 会先保存当下工作区（`saved_before`，保证随时可撤销），再连同页面代码、样式、分镜、事件、音频与素材依赖一起恢复；没有快照的旧版只切视频并明说。`--project` 强制要求完整快照（无快照或对象损坏时拒绝，返回 `refused`，不动视频与文件）；`--video-only` 只切换视频；`--expect-current` 与 `--expect-stamp` 防止过期窗口覆盖新决定（不匹配返回 `refused`）；`--snapshot` 可恢复指定工作区快照（如切走前未渲染的改动 `saved_before`）。render 或 patch 持有项目锁时拒绝；已生效的保留项（`.ovh/keeps.json`）绝不自动解除。什么都不删。`--json` 输出 `{"version": 1, "tool": "bin/vh versions use", "project", "id", "film", "already", "video_switched", "project_restored", "editable", "snapshot", "displaced", "saved_before", "written", "removed", "stamp", "lines"}`。退出码：0；1 版本不在、拒绝（并发冲突/锁占用/不可编辑）或失败；2 用法错、没有这个项目、记录读不了。`compare` 和 `use` 记进活动记录，列表不记。

### 拖动用的代理和缩略图：`bin/vh proxy`、`bin/vh thumbs`

都只用 ffmpeg（`tools/proxy.py`），参数给一支片子或一个项目；项目指它的片子：最新的当前版（`bin/vh versions`），否则 `out/` 里最新的、旁边有 `.render.json` 的视频，否则 `out/` 里最新的视频（不看 `out/check`、`out/review`、`out/proxy`、`out/versions`）。输出在 `<项目>/out/proxy/`（项目外的片子：它旁边的 `proxy/`），文件名照检查记录的起法（`out/review/sketch.mp4` 是 `review-sketch`）。`bin/vh clean` 把 `out/proxy/` 当作工具能重做的东西。退出码：0 做好了或本来就是新的；1 ffmpeg 或页面失败；2 用法错、`proxy` 没有片子、`thumbs` 既没片子也没页面。

`bin/vh proxy <片子|项目> [--size 360] [--gop N] [--crf 28] [--full] [--out 目录] [--json]`：`<名字>.mp4`，短边 `--size` 像素（不放大），H.264，每 `--gop` 帧一个关键帧（默认五分之一秒，30 fps 是 6），没有 B 帧，按快速解码调过，带片子的声音（AAC）：任意一处拖过去，最多解 `--gop` 帧。旁边的 `<名字>.mp4.json`（`"version": 1`）：`source`、`source_ident`（片子的 `size`、`mtime`）、`source_version`、`proxy`、`settings`（`size`、`gop`、`crf`）、`fps`、`frames`、`duration`、`audio`、`made`（`full`、`refreshed`）、`windows`（refreshed 时重编的帧段）、`t`、`at`、`seconds`。再跑一次：片子没变就什么都不做（`up to date`）；片子在那之后只经过原地 patch（版本记录里从代理那一版到现在每一步都是这支片子的 `patch --in-place`），就只把重画的帧所在的代理关键帧段从新片子重编、接进去，其余照拷，声音照旧；别的情况（重新 render、换了参数、`--full`）整支重做。接进去的几段和整支重做的同一段可能差一点点（x264 的码率控制会看段外的帧），在测试片上最差的一帧约 65 dB。`--json` 打印这份记录，另加 `state`。

`bin/vh thumbs <片子|项目> [--every 2] [--width 160] [--shot-width 320] [--full] [--out 目录] [--json]`：`<名字>.thumbs/` 里每 `--every` 秒一格（`--width` 宽），每 10×10 格拼一张 `sheet-01.jpg`……；每个镜头一张 `shots/<id>.jpg`（`--shot-width` 宽），取它的 `at`，没有就取镜头 60% 处，和 `bin/vh storyboard` 一样；`thumbs.json` 是对照表。镜头表：项目的 `shots.json`；没有的话，给的是片子就用它 `.render.json` 里记的（渲的时候页面的 `window.film.shots`；对片子不开浏览器，sidecar 里没有镜头就不出镜头图），还没有片子就读页面的。帧从同一支片子做的代理里取（快），没有就从片子取，没有片子就画页面（`bin/vh frames`，要 Chrome）。片子只经过原地 patch 时，只重取落在重画帧里的格子和镜头。`thumbs.json`（`"version": 1`）：`source`、`from`（`proxy`、`film`、`page`）、`source_ident`、`source_version`、`fps`、`duration`、`frames`、`settings`、`tile`（`[宽, 高]`）、`shot`（镜头图的 `[宽, 高]`）、`sheets`（每张 `file`、`tiles`、`size`）、`tiles`（每格 `i`、`t`、`frame`、`sheet`、`x`、`y`：在那张拼图里的左上角）、`shots`（每镜 `id`、`t`、`frame`、`start`、`end`、`file`）、`shots_from`、`made`（`full`、`refreshed`）、`taken`（这次取了几格、几个镜头）、`t`、`at`、`seconds`。时间都是片子的秒（从 `--range` 渲的片子，镜头时间已经减去它的起点）。

### 检查记录：`bin/vh check <视频> --json`

`bin/vh check` 每跑一次，都把结果存成视频所在项目的 `out/check/<名字>.check.json`（名字是文件名去掉扩展名，前面加上 `out/` 之后的文件夹：`out/review/sketch.mp4` 是 `review-sketch`；项目外的视频不存），`bin/vh clean` 留着它。`--json` 把同一份打到标准输出，给人看的那些行改去标准错误；检查本身、退出码和不加 `--json` 时一样（`tools/checkrec.py`）。

顶层：`version`、`tool`、`video`（项目里的写相对路径）、`project`、`record`、`t`、`at`、`size` 和 `mtime_ns`（检查开始时视频文件的字节数和修改时间，纳秒，都是整数，取自 `os.stat`，不算哈希；读不了视频时是 `null`）、`args`（`allow`、`against`）、`exit`、`verdict`（`pass` / `fail`，和退出码一致）、`counts`（`fail`、`warn`、`info` 各几条）、`probe`（时长、大小、各条流）、`motion`（动着的帧对占比、静止占比、硬切数；`opening` 是开头几秒：`seconds`、`events`、`cuts`、`starts`、`first`、`still_share`、`least`、`warn`，之前的记录没有）、`findings`、`skipped`（没跑成的检查和原因）。读不了视频时只有 `error`。建不了临时文件夹（`mktemp -d` 失败，比如 `TMPDIR` 指向不存在的地方）时，检查照跑，输出和退出码不变，多一行提示，不存记录；`--json` 只打 `verdict`、`exit` 和 `error`。

`size` 和 `mtime_ns` 是用来认片子的：`bin/vh status`（`check.stale`、各个 render 的 `check.stale`、交付那一站）和 `bin/vh versions`（每一版的 `check`）拿它们和视频现在的大小、`mtime_ns` 比，有一个不同，这份记录就不是这支片子的了（`stale` 为真，或这一版没有 `check`）。只看记录的时间认不出被换回来的旧片子：`cp -p`、`rsync -a`、`bin/vh versions use` 会把旧的修改时间一起放回去，视频看上去比记录还早；检查跑到一半被换上的片子也一样（记录存的是检查开始时的那一支）。没有这两个字段的老记录照旧：视频的修改时间比记录晚就算改过（`versions` 留 1 s 的宽限）。`mtime_ns` 超过 2^53，JavaScript 的 `JSON.parse` 读成数会丢低位：客户端要自己比就用 BigInt，一般直接看 `stale`。

每条 finding：`kind`、`severity`（`fail` 让退出码是 1，`warn` 要看一眼，`info` 只是说一声）、`message`、`t` 和 `t1`（秒，有时间或时间段的才有）、`frame` 和 `frames`（`[第一帧, 最后一帧]`）、`evidence`（判断依据：量到的数、BRIEF 那一行、画面的 key、确认它的那一条……）、`confirmed`（confirmed.json 盖住了是 true，能确认但没确认是 false，这一类从来不在那里确认就是 null）。没确认的孤立帧还带 `confirm`：填上 why 和 evidence 就能贴进 confirmed.json 的那一条。`kind` 用 confirmed.json 的名字：`check.spec`、`check.gate`、`check.black`、`check.freeze`、`check.silence`、`check.iso`（孤立帧；`declared: true` 是这次 `--allow` 声明的，`lapsed: true` 是确认失效了）、`check.periodic`、`check.static`、`check.cut`（从暗到亮的硬切）、`check.blind`（动得太多、扫描判断不了的一段）、`check.opening`（开头几秒画面事件太少，警告）、`check.template`（片子还是引擎的模板：示例原样、占位标记还在，或 BRIEF 的 Output 尺寸、帧率、Resolution 还是 `{…}`，失败）、`check.subtitles`、`check.captions`（字幕比它依据的时间轴旧：`audio/captions.args.json` 记的 sha256 和时间轴现在的不同）、`check.colour`、`check.packaging`、`check.scale`、`check.confirmed`（confirmed.json 里没用上、失效或没收下的条目）。

### 素材台账：`bin/vh assets <项目> [--json]`

一个项目用到的素材，一个文件（或一个文件夹，比如从片段烘出来的一组帧）一条记录，记在 `<项目>/assets/ledger.json`（`tools/assets/`，只用标准库）。记录的格式是 `tools/assets/asset.schema.json` 的 v1；仓库外的声音库、跨片的外观账本以后也是这种记录，只是放在别处（库是 `ledger.jsonl`，一行一条）。

- **一条记录**（`"v": 1`）：`id`（不复用）、`kind`（`image`、`video`、`audio`、`font`、`model`、`data`、`other`）、`path`（相对项目；文件夹以 `/` 结尾）、`sha256`（文件夹是它的清单的 sha256：每个文件一行"相对路径\tsha256\n"，按路径排）、`bytes`、`license`（`class`、`name`、`url`、`by`：分类器认的还是登记时给的）、`source`（`origin`：`download`、`generated`、`self`、`user`、`library`、`purchased`；`url`、`file_url`、`provider`、`provider_id`、`title`、`author`、`retrieved`、`range`）、`attribution`、`aigc`、`model`、`prompt`、`prompt_file`、`seed`、`cost`（`amount`、`currency`）、`added_at`、`updated_at`、`used_by`、`tags`、`derived_from`、`note`、`removed`（`at`、`why`）。没命名的字段原样留着（厂商条款、请求号、输入素材）。
- **`license.class`** 十三类（`tools/assets/licenses.py`）：`pd`、`cc0`、`cc-by`、`cc-by-sa`、`cc-by-nc`、`cc-by-nc-sa`、`cc-by-nd`、`cc-by-nc-nd`、`free`、`managed`、`own`、`generated`、`unknown`。认不出的一律 `unknown`。风险标签 `nc`、`nd`、`sa`、`unknown`；`Assets: strict` 收 `pd`、`cc0`、`cc-by`、`free`、`managed`、`own`、`generated`。
- **`ledger.json`**：`{"v": 1, "note", "assets", "events"}`；`events` 每条 `t`、`at`、`event`（`add`、`update`、`remove`）、`id`、`sha256`、`by`、`why`。记录从不删：`remove` 只是标上 `removed`。整份在 `assets/.ledger.lock` 的 flock 下先写临时文件再 `os.replace`，和 `versions.json` 一样。项目里以前每个生成片段一份的 `assets/genclips/<id>/ledger.json`（没有 `v`）照读成记录，台账里有同 id 或同路径的就以台账为准（`references/genvideo-ledger.md` 有字段对照）。
- **`assets/spend.jsonl`**：花钱的记录，一行一条，在 `assets/.spend.lock` 的 flock 下追加写（一次 O_APPEND）：`v`、`kind`、`t`、`at`、`amount`、`currency`、`what`、`tool`、`asset`、`estimate`、`run`。`kind` 三种：`payment`（花掉的钱，没有 `kind` 的老行也算）、`hold`（调用前预占的估价，另有 `id`，结算前算作已花）、`settle`（那次调用实际花了多少，另有 `hold`；没计费是 0）。预算读 BRIEF 的 `Budget:`，没有就读 LOCAL.md 的"默认预算"；按货币分别累计，不换算（`tools/assets/budget.py`）。
- **`list --json`**：`{"version": 1, "tool", "project", "ledger", "policy": {"assets", "from"}, "budget", "counts": {"assets", "removed", "uncleared", "aigc", "missing"}, "assets", "said"}`。`assets` 每项：`record`（原样），加上现在看到的 `from`（哪份台账）、`exists`、`class`、`risks`、`accepted`（这一档许可策略收不收）、`attribution`（`required`、`agreement`、`courtesy` 或 `null`）、`removed`、`problems`（对 schema 不合的地方）。`budget`：`limit`（上限，按货币）、`unlimited`（`不限`）、`from`、`raw`、`error`、`spent`、`held`（预占还没结算的）、`left`（都按货币）、`over`（超了的货币）；`bin/vh status --json` 的 `assets.budget` 是同一个形状。不算哈希，很快。
- **`check --json`**：`{"version": 1, "tool", "project", "ledger", "policy", "exit", "verdict", "counts": {"fail", "warn", "info"}, "records", "findings", "said", "uses"}`；每条 finding：`kind`、`severity`、`id`、`path`、`message`。台账自己的：`record`（对 schema 不合）、`missing`、`sha256`（另有 `sha256_now`）、`prompt_file`、`license`（另有 `class`、`risks`）、`credit`（要署名却没记作者）、`derived`（`derived_from` 指向不存在的记录，或者从别的素材做出来却登记了更宽的许可）。和成片两头比的（`tools/assets/uses.py`）：`unregistered`（页面载了、台账没有的素材，失败）、`stale`（成片载的这个文件和台账的字节不一样）、`unused`（没有成片载、没有混音用、也没写 `used_by` 的记录；至少有一支成片记下了文件时才报）、`mix`（混音用了、台账没有的声音文件，`info`，另有 `paths`）。`uses`：`films`（每支 `film`、`sidecar`、`page`、`files` 个数）、`older`、`unknown`（记下文件之前渲的成片）、`mixes`。要读每个文件算哈希，大项目要几秒。
- **成片用了什么**：`bin/vh render` 把浏览器加载过的、页面文件夹里的每个文件和它的 sha256 写进 `<成片>.render.json` 的 `files`（从页面所在的文件夹算的相对路径；宿主自己的脚本只记在续渲用的 `plan.json` 里）；`bin/vh patch` 把新画的帧载的文件并进去，成片原来没有这张表就不写（几帧的表不是整支片子的）。一个页面出过几支成片时只比最新的一支（按 `versions.json` 里当前那一版的时间，没有就按文件时间，整支的排在只渲一段的前面），`check --film <片子>` 只比那一支，`--all-films` 全比；`uses` 另有 `older`（没比的旧片子）。混音用的文件来自 `<混音>.mix.json` 的 `inputs`。不改页面合约（`engines/CONTRACT.md`）。
- **`credits --json`**：`{"version": 1, "tool", "project", "film", "lang", "left_out", "required", "courtesy", "aigc": {"count", "kinds", "models", "public", "declare", "notice"}, "missing", "text"}`；`required`、`courtesy` 每项 `id`、`ids`（合进这一行的所有记录）、`line`、`merged`（被合掉的不同写法）。`text` 是可以直接贴的文字，AI 那一段只有 `public`；`declare` 是给发布人的话，`notice` 是两句连起来（原有字段）。`--film` 给了时，`left_out` 是没列进去的记录。

## 把片子交给客户端：`bin/vh studio`

`bin/vh studio [<项目>]` 找到这台机器上装着的 Studio，把片子的完整路径交给它，片子留在原处（`tools/studio_link.py`）。按这个顺序找：`$OVH_STUDIO`（指定一个 Studio 目录：有 `bin/vh` 就算，这个仓库自己不算），OVH Studio 图标打开的那个目录，体验版目录（`$OVH_STUDIO_PREVIEW_DIR`，否则 `~/OpenVideoHarness-Studio-Preview`）。后两个要像 v0.10.0 那样带着 `tools/desk/studio.py` 才算。交过去时 `$OVH_PROJECTS` 设成这个仓库放片子的地方，Studio 新建的片子也落在这里；`$OVH_CORE` 设成这个仓库，自己不带 Core 的 Studio 就用交给它片子的这个 Core。

体验版的 `projects/` 文件夹会变成一个指向这里片子目录的链接（`--install` 时，和每次从这里打开体验版时），所以体验版的 Studio 列出的就是这里的片子，以后新做的片子不用再做什么就出现在那边。体验版里已经有自己的片子时，`projects/` 不动，`--where` 和 `bin/vh doctor` 说是哪几支、该挪到哪。`bin/vh studio --where --json` 说找到的是哪一个、图标指向哪里；`bin/vh studio --install` 装 v0.10.0 体验版，图标原来开着另一个带 Studio 的目录时不去动它。v0.10.0 的小启动器图标在这个仓库里跑 `bin/vh studio --icon open|alive|quit`，也照样交给找到的 Studio。

不带 Core 拷贝的 Studio：它的 `bin/vh` 只管 `studio` 和 `desk`，别的命令交给它找到的 Core（`$OVH_CORE`，否则它记下的上一个，否则旁边的 `../OpenVideoHarness`，否则 `~/OpenVideoHarness`）；它本身在 `tools/desk/`，所以上面的找法和 v0.10.0 的图标都照样认它。它和别的客户端一样，不 import 这里的模块：读写都经片子的文件夹、`bin/vh … --json` 和 `bin/vh version`（上面的"客户端握手"）。

反过来也有一处：`tools/standing.py` 的 `in_studio` 判断一个 agent 是不是 Studio 自己那一列起的。Studio 给它起的 agent 设环境变量 `OVH_STUDIO_AGENT=1`，`bin/vh` 记一次运行时把它记进那次运行的 `agent`（`"studio": true`），这里先认它。还没设这个变量的 Studio，照旧靠 agent 的父进程里有没有 `tools/desk/desk.py` 来认（这样的 Studio 要在 `tools/desk/` 下运行），这条老认法再留一个版本。

## 音乐选段、人耳校拍与到位锚定 Motion 规划（interface 17）

客户端通过 `bin/vh version --json` 的 `interface >= 17` 判断以下配乐与 Motion 联动能力：

- **本地音乐导入与乐句裁切**：`bin/vh bgm import <项目> <文件>` 与 `bin/vh bgm pick` 支持 `--start`、`--end`、`--fade-in`、`--fade`、`--film-start`、`--mode music_first|picture_first` 与 `--replace`。切片生成的 `audio/<as>.beats.json` 保留 `source_kind`（`analyzed` / `score` / `unanalysed`）、`snap_mode`（`beats` / `free`）、`mode`、`sections`（纯 numpy 能量起伏段落 `name`/`start`/`end`/`energy_db`/`mood`）以及 `placement`（`source`、`title`、可选项目内原轨 `source_file`、`track_in`、`track_out`、`track_duration`、`film_start`、`fade_in`、`fade_out`、`mode`）。`bin/vh mix` 读取同目录 `<music>.beats.json` 的 `placement.film_start > 0` 自动延后入点，并将该节拍表纳入混音依赖以识别过期混音。
- **人耳校拍与强调拍**：`bin/vh beats edit <beats.json>`（纯标准库，原子落盘并持文件锁）支持 `--shift`、`--half-beat`、`--downbeat-phase 0..3`、`--pin T[:LABEL]`、`--unpin T`、`--clear-pins`、`--snap-mode beats|free`、`--mode music_first|picture_first` 及 `placement` 更新；若节拍表来自乐谱（含 `bars`），同步偏移 `bars` 与 `downbeats` 以维持 `MusicClock` 一致性。
- **统一时间线透出**：`bin/vh timeline <项目> --resolved --json` 新增可选 `music` 对象（`source_kind`、`snap_mode`、`mode`、`placement`、`corrections`、`pins`、`sections`，已按 `placement.film_start` 映射至成片时间）；`tools/project_reader.py`（`artifacts read`）保留音轨内相对时间与 `placement.film_start`，供客户端播放器与波形轨对齐。
- **到位锚定 Motion 规划与局部 ROI 核查**：`bin/vh motion presets --json` 返回内置运动预设（`push_land`、`settle_reveal`、`follow_smooth`、`pull_hold`、`snap_beat`）；`bin/vh motion plan <项目> --land S --duration D` 固定到位时刻（仅在显式传 `--snap-beat` 且非 `free` 模式时吸附到最近的钉拍或重拍），计算帧精确起动/速度峰值/到位时刻，并自动检查镜头边界、前置字幕/旁白读时与 `.ovh/keeps.json` 保留项冲突；`bin/vh motion audit <clip> --at S [--roi x,y,w,h] --json` 核查目标区域是否在到位前真正运动并在到位后停稳。

## 已采用音效变体固定（interface 18）

客户端与 agent 可通过 `interface >= 18` 使用 `bin/vh sfx pin <events.json> [--from <sidecar|meta.json>] [--lib DIR] [--dry-run] [--json]`（纯标准库，原子写盘）：将事件表中尚未锁定 `variant` 的可变内置音效写入其当前派生或已采用的整数 `variant`，同时原样保留 `@a4>`、`@#id`、`{"$music": [bar, beat]}` 等动态时间引用与录音/提示音事件，避免局部增删一个音效时重摇全片既有声音。

## 创意短片、3D 起步页和 AI 自己的改动（interface 20）

- `bin/vh new creative <slug>` 建一支自写页面的创意短片（`video-types/13-creative-short.md`）。`--three` 除了 `canvas-film`，也能配 `--engine page`：`film.html` 是一个打好光的小场景，`three/` 里是钉好版本的 three.js。
- 审阅页的 JSON 多两个可选字段：`self_edits`（给人看之前 AI 自己改过的地方，`id`、`t`、`t1`、`was`、`now`、`before`、`after`）和 `idea`（人没要的一个主意，`text`、`cost`、`path`）。`bin/vh artifacts read --json` 的 `rounds[].data` 里有它们时，前者是对象的列表，后者是一个对象；`bin/vh review --body` 的 HTML 用 `.g-edits`、`.g-pair`、`.g-idea` 三个类，样式在 `tools/review_ui/ui.css`。
- 以往片子的经验（各支 `LESSONS.md` 的条目）能查了：`bin/vh know --lessons <project> --json` 按引擎、类型和 BRIEF 的用词挑几条，`bin/vh know <词> --kind lesson` 按词找。`bin/vh strategy add` 顺手把这支的 `LESSONS.md` 存一份在策略台账旁的 `lessons/`，输出多一个 `lessons`（存了几条）。这些只在本机。
- `bin/vh pack init … --kind types --from <project>` 从做好的一支起草自己的片型（`docs/packs.md`）。
- `bin/vh status`：成片交付以后，早就过去的页不再等人。只算两种：页比 `REVIEW.md` 的成片日期早（没有交付记录的旧片，比它文件里写的定稿日早），或者是关卡 ③ 之前的一站、页又比通过了的关卡 ③ 那一页早。站点记成 `done`（原先已有决定）或 `skipped`，`note` 写明是哪一页。成片只过了检查、只出了上传副本，等人的页照旧等着。

## 现在还没有的

这些是故意没做的，不要指望它们：

- **写入的命令**：改一句旁白、改 BRIEF 的一行，都还是直接改文件；改之前 `bin/vh history save`，出了错能退。
- **项目锁**：两个进程同时写同一个项目没有东西拦着。各命令自己的写是原子的、记录有各自的锁，但没有项目一级的。
