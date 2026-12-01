**安装要多大，按现在的仓库重新量过；LOCAL.example 里机器那几行和 doctor 写的对上**
- Why: 只拉最新一个提交的克隆，10 月量的是下载约 95 MB、占盘约 200 MB；12 月 1 日从 GitHub 实际克隆，是下载约 110 MB、占盘约 230 MB（`du`，MiB）。默认安装连两处 node_modules（约 180 MB）一共约 410 MB，"约 400 MB"那句不用改。
- README（中英文）和 `install.sh` 开头的说明改成新量的数。
- `LOCAL.example.md`：已装工具、已装引擎两行的占位改成 `bin/vh doctor --fill-local` 写进去的样子（多了 git、Blender、ManimGX；canvas-film 内置，不用装）；渲染速度一行注明第一次渲染以后自己写；API key 的例子加上 `GEMINI_API_KEY`、`MINIMAX_API_KEY`。
