# 内容包

内容包是带 `pack.json` 的本地文件夹。风格放在 `styles/<name>/`，组件放在 `components/<name>/`，配方和品味文档分别是 `recipes/**/*.md` 和 `taste/**/*.md`。风格、组件和配方沿用 Core 的文件格式。内置内容来自虚拟包 `@core/builtin`，等级为 `verified`。

## 清单

```json
{
  "version": 1,
  "id": "@example/field-notes",
  "name": "Field Notes",
  "pack_version": "1.0.0",
  "tier": "community",
  "kinds": ["styles", "taste"],
  "license": "CC-BY-4.0",
  "credits": "CREDITS.md",
  "requires": {"format": 1, "interface": 2},
  "network_at_render": false
}
```

`id` 的命名空间和包名使用小写字母、数字及连字符，`pack_version` 使用 SemVer，`tier` 可填 `verified`、`community` 或 `draft`。用 `ovh version --json` 查看 Core 的项目格式与接口版本。`pack check` 和 `pack add` 要求项目格式相同，且 Core 的接口版本须达到包声明的最低值。`network_at_render` 记录包对渲染网络的依赖。关卡、预算、素材台账及渲染检查仍由 Core 执行。`types`、`domains`、`sounds` 和 `providers` 可声明，本阶段只检查这些内容的许可和文件大小。

## 解析顺序

从高到低依次查以下四层。系统配置目录由平台决定，也可以用 `OVH_PACKS_DIR` 直接指定包目录。

1. 项目的 `.ovh/packs/<ns>/<slug>/`。在项目内运行时自动识别，`pack list --project DIR` 也可显式指定。
2. 包目录的 `links.json` 中登记的本地文件夹。
3. 包目录下的 `<ns>/<slug>@<version>/`。同一包 ID 在清单有效的版本里取 SemVer 最高的一版。
4. Core 内置内容。

短名取最上层的匹配项，列表标出它盖过的来源。同层有多个包提供这个名字时，用全名选一个，例如 `@example/field-notes:editorial-dark`。全名也能引用被盖过的内容。配方可用 `ovh recipes show @example/field-notes:cut` 阅读全文，文档可用 `ovh know --show "@example/field-notes:taste/notes.md#构图"` 阅读一节。

解析会跳过缺失的目录或无效的清单，仍会解析清单有效但与当前 Core 不兼容的包。`pack list` 在对应包的 `problems` 中报告这些问题。损坏的 `links.json` 会让解析命令在标准错误流提示一次，并继续读取其他层。`pack list` 在顶层 `problems` 中报告该文件，修复后才能运行 `pack add` 和 `pack remove`。

## 命令和许可

| 命令 | 作用 |
|---|---|
| `ovh pack list [--kind KIND] [--project DIR]` | 查看各包的来源、内容数量、覆盖关系、同层冲突和问题。 |
| `ovh pack check DIR` | 验证清单、许可、文件大小和内容。 |
| `ovh pack add DIR [--link] [--force]` | 检查后安装一份本地拷贝，或用 `--link` 登记原文件夹。覆盖相同版本或已有链接时加 `--force`。 |
| `ovh pack remove ID` | 有链接则撤销登记，并报告是否还有已安装的副本。无链接时卸载该 ID 的所有版本。 |

同样的命令也可以用 `bin/vh pack`，每条子命令都支持 `--json`。包内每个文件最多 8 MB，链接通过 JSON 登记。风格和组件源码须通过确定性检查，代码须通过 Core 的 API 密钥读取规则。

`pack remove --json` 的 `dirs` 列出撤销链接或卸载所涉及的全部目录，`dir` 给出其中第一项，`installed_remaining` 表示是否还有已安装的副本。

许可填写一个 SPDX 标识符。`styles`、`components`、`sounds` 只能使用 CC0-1.0、CC-BY-4.0、CC-BY-SA-4.0、MIT、Apache-2.0、BSD-2-Clause、BSD-3-Clause、OFL-1.1 或 ISC。拒绝 NC 和 ND，`PRIVATE` 仅限纯 `taste` 包。需要署名或保留通知的许可须附 `CREDITS.md`，默认放在包根目录，也可用 `credits` 指定包内相对路径。使用内容时依照其许可保留署名，并按项目要求登记素材。
