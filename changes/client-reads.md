**读一支片子要的数据，都能从命令拿到：`artifacts read`、`status --light`、`projects <项目>`、`review --body`、`--stage`、`--words`**
- Why: 客户端读一支片子时，有几样还只能 import `tools/` 的 Python 模块拿：文档读成的数据、快的一份状态、单独一支片子的那一行、在自己窗口里显示的审阅页和播放器、几张文案表。`docs/project-format.md` 写明接口是片子的文件夹和 `bin/vh … --json`，模块不是接口；读的这一半补齐，过渡期的 import 白名单才能接着删。
- `bin/vh artifacts read <项目> [--json]`：片子的文档写了什么，读成数据（`tools/project_reader.py` 的 `read_project`，`status`、`review` 读的也是它）：大纲、文案、素材、决定、审阅记录、每一页审阅、提交、镜头表、节拍、各文档的 HTML。做成 `artifacts` 的子命令，没有往顶层加动词（`CONTRIBUTING.md`：新命令按题目成组），命令还是 74 条。
- `bin/vh status <项目> --light`：`bin/vh projects` 每一行用的那份快的读法，不读素材台账、cast 和调研（这三项是 `null`）。`bin/vh status --words [--json]`：`now` 那一句用的字（`tools/standing.py` 的 `WORDS`）。
- `bin/vh projects <项目>… [--assign] [--json]`：只列点名的片子，一支一行，和列表里的那一行同一个读法；记录的形状不变，`roots` 是 `[]`。
- `bin/vh review <项目> [页] --body [--live] [--lang zh|en] [--link-base URL] [--json]`：这一页的正文，和审阅视图同一份标记；`--json` 另带标题、要定的事做成的卡片、时间尺上的标记、错误和警告。不是这一轮的页，找不到的文件轻声说。`bin/vh review <项目> --stage <片子>`：片子放进审阅视图的播放器，带着时间尺。`bin/vh review --words [--json]`：审阅页四周的字、各站的名字，和拼出任何页名的两句。这几个都只打印，不写文件，不记日志；没有这一页、页没填完、片子不在项目里，退出码 2。
- 不带新开关时，各命令的结果一个字没变（`-h` 和用法错误里的 usage 行多了新开关）。`review.gate_title` 里"第几页"和"审阅页 X"两句提成 `PAGE_N`、`OTHER_PAGE`，结果不变，`--words` 打出的就是它们。
- 检查：新输出各有 schema（`artifacts-read`、`status-words`、`review-words`、`review-body`、`review-stage`），`contract_checks` 真跑它们和它们的失败；`status.schema.json` 的 `assets` 多认一个 `null`（`--light`）。`artifacts_checks`、`status_checks`、`projects_checks`、`review_checks` 在 showcase 的片子和审阅 fixtures 上查：命令打出的和直接调这些函数的结果相同，`--body`、`--stage` 什么也不写。
