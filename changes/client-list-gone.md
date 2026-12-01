**过渡期的 import 白名单删掉了：仓库外的客户端不 import 这里的模块，接口是片子的文件夹、`bin/vh … --json` 和 `bin/vh version`**
- Why: 客户端写设置、存删 API Key 也改用了命令（`settings set`、`settings mirror --no-chrome --json`、`settings keys`、`keys save`、`keys clear`，`settings --json` 的 `exports`）。查进程、失败的 JSON 记录、审阅台写进活动记录的那一行，它自己留了一份。`activity`、`jsonerr`、`keys`、`settings` 这四个模块不再被 import，表上没有名字了。
- `docs/project-format.md` 的过渡期一节删掉：白名单、讲白名单怎么用的几句、`tools/textcheck/browser.mjs` 那一句（客户端的页面测试有了自己的一份），以及已经过时的两句（`settings.set_studio` 这里自己不用；写入和密钥还没有命令）。还成立的三段挪到别处：v0.10.0 体验版那段进"版本和兼容"；不带 Core 拷贝的 Studio 怎么找 Core、`in_studio` 怎么认 Studio 的 agent，进"把片子交给客户端"。
- `CONTRIBUTING.md`：仓库外的客户端不 import 这里的模块，用片子的文件夹、`bin/vh … --json` 和 `bin/vh version`。
- 核对白名单的检查（`studio_checks` 里那一项，和它查 `browser.mjs` 有没有 `launchTab` 的那一行）一起删掉。`tools/settings.py`、`tools/review.py` 里指向过渡期一节的 docstring 改成指向命令。
