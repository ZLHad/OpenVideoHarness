# 内容包

内容包是带 `pack.json` 的本地文件夹。默认情况下，风格放在 `styles/<name>/`，组件放在 `components/<name>/`，视频类型放在 `types/<id>/`，录音音效放在 `sounds/`，配方、口味和领域文档分别放在 `recipes/**/*.md`、`taste/**/*.md` 和 `domains/**/*.md`。`ovh know` 索引口味与领域文档，`ovh know --show` 可直接读其中一节。风格、组件和配方沿用 Core 的文件格式。内置内容来自虚拟包 `@core/builtin`，等级为 `verified`。

## 清单

```json
{
  "version": 1,
  "id": "@example/field-notes",
  "name": "Field Notes",
  "pack_version": "1.0.0",
  "tier": "community",
  "kinds": ["styles", "taste"],
  "layout": {"taste": "notes/taste"},
  "license": "CC-BY-4.0",
  "credits": "CREDITS.md",
  "requires": {"format": 1, "interface": 2},
  "network_at_render": false
}
```

`id` 的命名空间和包名使用小写字母、数字及连字符，`pack_version` 使用 SemVer，`tier` 可填 `verified`、`community` 或 `draft`。用 `ovh version --json` 查看 Core 的项目格式与接口版本。`pack check` 和 `pack add` 要求项目格式相同，且 Core 的接口版本须达到包声明的最低值。`network_at_render` 记录包对渲染网络的依赖。关卡、预算、素材台账及渲染检查由 Core 执行。接口 8 开始解析 `domains` 文档，`providers` 可声明，运行时支持留给后续接口。

包的内容由 `pack.json`、署名文件和 `LICENSES/`（如有），以及 `kinds` 中声明的各类目录组成。校验、安装副本、项目锁摘要和内容解析都以此为限。可以链接现有的工作目录，把项目文件和大体积素材留在声明的目录之外。

可选的 `layout` 按 kind 指定目录。未映射的 kind 使用同名目录。路径相对于包根目录，各段用正斜杠分隔，不能有空段、`..`、盘符、开头的斜杠或反斜杠。每个 kind 使用各自的目录，已声明 kind 的映射必须指向包内已存在的普通目录。比如只声明 `taste` 时，`"layout": {"taste": "styles"}` 让 `@example/field-notes:taste/notes.md` 指向包里的 `styles/notes.md`。目录改名后，引用仍使用 `taste`。

## 解析顺序

从高到低依次查以下五层。系统配置目录由平台决定，也可以用 `OVH_PACKS_DIR` 直接指定包目录。

1. 项目的 `.ovh/packs/<ns>/<slug>/`。在项目内运行时自动识别，`pack list --project DIR` 也可显式指定。
2. 包目录的 `links.json` 中登记的本地文件夹。
3. 包目录下的 `<ns>/<slug>@<version>/`。同一包 ID 优先用项目锁里记录且清单有效的版本，其次取清单有效的最高 SemVer。随附包的锁记录不固定安装层的版本。
4. Core 检出目录中的 `packs/<ns>/<slug>/`，在列表中标为 `bundled`，无需安装。同一音效的安装版或链接版可以覆盖它。
5. Core 内置内容。

短名取最上层的匹配项，列表标出它盖过的来源。同层有多个包提供这个名字时，用全名选一个，例如 `@example/field-notes:editorial-dark`。全名也能引用被盖过的内容。配方可用 `ovh recipes show @example/field-notes:cut` 阅读全文，文档可用 `ovh know --show "@example/field-notes:taste/notes.md#构图"` 阅读一节。

解析会跳过缺失的目录或无效的清单，仍会解析清单有效但与当前 Core 不兼容的包。`pack list` 在对应包的 `problems` 中报告这些问题。损坏的 `links.json` 会让解析命令在标准错误流提示一次，并继续读取其他层。`pack list` 在顶层 `problems` 中报告该文件，修复后才能运行 `pack add` 和 `pack remove`。

## 命令和许可

| 命令 | 作用 |
|---|---|
| `ovh pack list [--kind KIND] [--project DIR]` | 查看各包的来源、内容数量、覆盖关系、同层冲突和问题。 |
| `ovh pack init DIR --id @scope/name` | 生成草稿清单和各类别的起步文件。 |
| `ovh pack init DIR --id @scope/name --kind types --from <project>` | 从一支做好的片子起草一个自己的片型。 |
| `ovh pack check DIR` | 验证清单、许可、文件大小和内容。 |
| `ovh pack add DIR [--link] [--force]` | 检查后安装一份本地拷贝，或用 `--link` 登记原文件夹。覆盖相同版本或已有链接时加 `--force`。 |
| `ovh pack remove ID` | 有链接则撤销登记，并报告是否还有已安装的副本。无链接时卸载该 ID 的所有安装版本。随 Core 分发的包是只读的。 |
| `ovh pack verify <project>` | 核对项目记录的内容包和 HyperFrames，列出差异和恢复命令。 |

同样的命令也可以用 `bin/vh pack`，每条子命令都支持 `--json`。包内容的每个文件最多 8 MB，路径中不可有符号链接或目录联接（junction）。`pack add --link` 通过 JSON 登记工作目录。风格和组件源码须通过确定性检查，代码须通过 Core 的 API 密钥读取规则。

`pack remove --json` 的 `dirs` 列出撤销链接或卸载所涉及的全部目录，`dir` 给出其中第一项，`installed_remaining` 表示是否还有已安装的副本。

许可填写一个 SPDX 标识符或 `PRIVATE`，拒绝 NC 和 ND。

| 声明的 kind | 许可 |
|---|---|
| 只有 `taste`、`types`、`domains` 中的类别 | 可以使用 `PRIVATE`，例如同时声明 `taste` 和 `types` 的个人资料包。 |
| 包含 `styles`、`components` 或 `sounds` | 使用 CC0-1.0、CC-BY-4.0、CC-BY-SA-4.0、MIT、Apache-2.0、BSD-2-Clause、BSD-3-Clause、OFL-1.1 或 ISC。 |
| 包含 `recipes` 或 `providers` | 使用 SPDX 标识符。若同时声明了风格、组件或声音，遵循上一行的许可范围。 |

需要署名或保留通知的许可须附 `CREDITS.md`，默认放在包根目录，也可用 `credits` 指定包内相对路径。使用内容时依照其许可保留署名，并按项目要求登记素材。

## 用脚手架建包

可以重复使用 `--kind`，每次可用逗号列出多个类别。上面的目录约定适用于 `taste`、`domains`、`types`、`styles`、`components`、`recipes` 和 `sounds`。省略 `--kind` 时生成一个口味包。包名默认从 ID 最后一段生成，也可用 `--name` 指定。

```bash
ovh pack init ./field-notes --id @example/field-notes --kind taste,domains
ovh pack check ./field-notes
ovh pack add ./field-notes --link
```

只包含口味、领域或视频类型时，默认许可为 `PRIVATE`。含有其他类别时，默认用 `CC0-1.0`。可用 `--license` 选择上表允许的许可。除 `CC0-1.0`、`Unlicense` 和 `PRIVATE` 外，脚手架会写入 `CREDITS.md`，供作者补上出处及许可要求的通知。

非空目录在默认模式下会收到退出码 `1`（`exists`）。`--force` 刷新清单和所选类别的起步文件，保留其他内容。生成后的目录必须通过 `pack check`。带 `--json` 时，`dir` 是包目录的绝对路径，`files` 列出生成或覆盖的包内相对路径。

脚手架按所选类别计算最低 Core 接口。口味及组件从接口 2 起可用，视频类型从 3 起，音效从 6 起，领域从 8 起。生成的风格带 `tags.tone`，生成的配方放在 `recipes/` 根目录，这两种起步文件需要接口 9。

已有外部风格可以省略 `tags.tone`。填了语气的风格会出现在相应的筛选结果中，比如 `ovh style list --tone trust`。可用的词见 [风格词表](../styles/families.json)。

## 领域与口味包

`taste` 保存个人或团队的创作口味，例如常用的构图和节奏。`domains` 保存领域红线、可信度惯例、行话讲法和参考片。两种包都可以用 `layout` 映射各自的目录，也可在只声明许可表允许的类别时填写 `PRIVATE`。可公开分发的领域包使用 SPDX 许可。声明 `domains` 时，把 `requires.interface` 设为 `8`。

用 `ovh pack add DIR --link` 登记编辑中的包，更新文档后即可搜索。`ovh pack list --kind domains` 显示领域包、文档数及覆盖关系。用 `ovh know <关键词> --kind doc` 搜索领域和口味文档，用 `ovh know --show "@ns/pack:domains/file.md#节名"` 直接读一节。`file.md` 也可写成 `sub/file.md`，引用中的 `domains` 始终是类别名。

## 项目锁

`.ovh/packs.lock` 跟随项目保存。`new` 记录所选类型和 `--style` 引用的包，`style apply` 和 `components add` 分别记录实际附加的风格和组件。`sfx place` 用 `sounds:<id>` 记录实际调用的音效，随附包同样入锁。`new` 或 `hf-init` 完成 HyperFrames 脚手架时记录确切版本及安装方式（共享缓存 `shared` 或项目本地 `local`）。只用内置内容且未初始化 HyperFrames 的新项目无需锁文件。

每条包记录包括包 ID、版本、等级、来源层、`used_for` 和包内容的 SHA-256。摘要按文件在包内的实际相对路径排序，路径用 UTF-8 和正斜杠，每个路径和每份文件原始字节分别以 8 字节大端长度开头。换行也参与计算，跨机器复现时请携带相同字节的包。以前的摘要若包含声明范围之外的文件，升级后核对会报告摘要变化。重新附加某一项会更新它的记录，其他项仍保留原来使用的摘要。

`ovh pack verify <project> [--json]` 按包 ID 核对记录中的内容现在解析到的版本、摘要和来源层，并比较当前 HyperFrames 的版本与安装方式。包来源换到了更高层时会报告覆盖。全部匹配或项目无锁文件时退出 `0`，有差异时退出 `1`，用法错误时退出 `2`。`doctor <project>` 和 `status` 会提示锁异常并给出核对命令。核对只读取文件，渲染和检查照常运行，`clean` 保留锁文件。

## 视频类型

在 `pack.json` 的 `kinds` 加入 `types`，把 `requires.interface` 设为 `3`。在 `types` 的目录内，每种类型用一个文件夹，例如默认的 `types/demo-explainer/`，内含 `type.json` 和 `TYPE.md`。`TYPE.md` 写该类型的制作方法，可以沿用内置文档的 `## 工作流`、`## 禁止` 和 `## Prompt 增量块` 小节。

```json
{
  "version": 1,
  "id": "demo-explainer",
  "label": "示例讲解",
  "aliases": ["demo"],
  "default_engine": "page",
  "concept_card_packaging": true,
  "requires_gate2": true,
  "payoff": {"seconds": 6, "note": "每 6 秒一个新的视觉回报"}
}
```

| 字段 | 用法 |
|---|---|
| `version` | `type.json` 的格式版本，必填，当前仅接受数字 `1`。 |
| `id`、`label`、`aliases`、`num`、`doc` | `id` 必填，须与目录名相同。`label` 默认用 `id`，`aliases` 可填多个短名。`num` 可填两位数字，Core 的编号保留。`doc` 默认是 `TYPE.md`。 |
| `default_engine`、`engine_label`、`scaffold` | `default_engine` 必填，可用 `hyperframes`、`canvas-film`、`page`、`manim`、`claude-animation` 或 `none`。`engine_label` 由 Core 按引擎给出。`scaffold` 默认与引擎相同，也可为 `hyperframes` 或 `canvas-film` 选 `edit-list`。所有脚手架都由 Core 提供。 |
| `default_aspect`、`allowed_aspects`、`frame_size` | 默认画幅为 `16:9`，初始像素尺寸按画幅计算。可填 `9:16`、`1:1`、`4:5` 或 `3:4`，以及引擎可接受的 `--aspect` 值。`frame_size` 用 `1920x1080` 这样的字符串。 |
| `default_resolution`、`allowed_resolutions`、`fps` | 默认 `1080p`。Core 根据引擎接受 `1080p` 和 `4k`。`fps` 默认 `30`，手绘引擎默认 `24`，填 `null` 时由项目填写。 |
| `default_watch`、`default_pace` | 观看场景可填 `phone`、`feed` 或 `desktop`，默认随画幅。阅读节奏可填 `normal`、`relaxed` 或 `brisk`，默认 `normal`。 |
| `concept_card_packaging`、`requires_gate2`、`payoff` | 两个开关默认关闭。前者给每张立意卡加两个标题和一个封面栏，后者把分镜列入关卡计划，`quick` 仍按 Core 规则跳过人工审阅。`payoff` 可填正的秒数和说明，供节奏检查读取。 |
| `experimental`、`brief_intro`、`edit_frame_note`、`aspect_error` | `experimental` 记录类型仍在实验中。补充说明用单行文本，`brief_intro` 是加入 BRIEF 的引用段落列表，`edit_frame_note` 补充剪辑表画幅说明，`aspect_error` 解释该类型拒绝某个画幅的原因。 |
| `recipe_tags`、`recipe_borrows`、`long_form` | `recipe_tags` 默认允许按类型 ID 标记配方，`recipe_borrows` 可列出筛选时一并查找的类型 ID。`long_form` 默认关闭，开启后状态页按长片提示阅读。 |

用 `ovh pack add DIR --link` 登记后，`ovh types` 会列出带包名的类型，`ovh new demo-explainer sample` 或 `ovh new @example/field-notes:demo-explainer sample` 都可建项目。BRIEF 引用 `@example/field-notes:types/demo-explainer/TYPE.md`，`ovh status --json` 在 `project.type_doc` 中报告该引用。可用 `ovh know --show` 读取引用指向的文档。项目级的包在该项目的上下文中解析。

`ovh types --json` 列出类型定义、来源层 `layer`、包 ID `pack`、全名 `full_name`、文档引用 `reference`、文档路径 `path` 和被盖过的来源 `overrides`。短名和别名按五层规则解析，内置编号和 BRIEF 中已有的内置文档引用仍指向 Core。

### 把做好的一支变成片型

同一类片子要接着做，就让做好的那一支起草：

```bash
ovh pack init ./my-types --id @me/night-story --kind types --name "夜晚小故事" --from <project>
ovh pack check ./my-types
ovh pack add ./my-types --link
```

`type.json` 取那支片子的画幅、帧率、分辨率、在哪看、节奏、引擎和要不要单独审分镜。`TYPE.md` 写进大纲的骨架（段落作用和占比，不带内容）、用过的配方、组件和音效、风格、`LESSONS.md` 里好用的做法和踩过的坑、验收条目，以及原来那份类型文档的引用。原片只读。

生成的是草稿。把只属于那一支的删掉，剩下的写短，再登记。以后 `ovh new night-story <slug>` 就从它开工，用不用、改哪里照旧由当时的片子决定。

## 录音音效

在 `pack.json` 的 `kinds` 加入 `sounds`，把 `requires.interface` 设为 `6`。在默认的 `sounds/` 或 `layout.sounds` 指定的目录内放音频和 `index.json`。索引包含 `version: 1` 和 `sounds` 数组，每条录音填写以下字段。

| 字段 | 用法 |
|---|---|
| `id`、`file` | 唯一的小写 slug，例如 `whoosh-2`。`file` 使用相对于音效目录的路径，以正斜杠分隔。内置音效名保留。 |
| `family`、`role` | `family` 描述声音，例如 `whoosh`、`page` 或 `chime`。`role` 指定混音类别，可填 `hero`、`detail`、`ambience` 或 `signal`。 |
| `hit`、`duration` | 分别是录音落点和总长，单位为秒。用 `tools/audio/hit.py` 的 `of_file` 计算落点，取解码到 48 kHz 后最响 50 ms 的中点。 |
| `sha256`、`license` | 文件原始字节的 SHA-256 和这条录音的 SPDX 许可，许可从上表的开放列表中选。 |
| `creator`、`source_url`、`title` | 创作者、来源页面和原始标题，供项目素材台账和署名使用。 |

`pack check` 检查索引是否覆盖目录中的全部音频，核对文件摘要、许可和时长。时长用 `ffprobe` 检查，允许约 1 ms 的误差。Core 自带的 `@ovh/cc0-starter-sounds` 提供 16 条 CC0 录音，逐条出处和处理记录见 [CREDITS.md](../packs/ovh/cc0-starter-sounds/CREDITS.md)。

在项目内运行 `ovh sfx lib --packs` 查看音效的全名、家族、时长、落点和来源层。事件表可以写 `"sfx": "whoosh-2"`，也可以写 `"sfx": "@ovh/cc0-starter-sounds:whoosh-2"`。`sfx place` 从事件表所在位置向上找最近的 `BRIEF.md`，按该项目解析包。短名优先匹配已有录音路径、`--lib` 和内置名称所采用的原有规则，再匹配内容包。项目中的录音副本及许可保存在 `audio/sfx/` 和 `assets/ledger.json`，已登记的同一条录音会复用。
