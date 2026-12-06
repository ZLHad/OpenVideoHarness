**原生 Windows 安装脚本，样片渲染各平台共用一个 Python 渲染器**
- Why: Windows 用户可以在原生终端里装好 OpenVideoHarness，并渲染风格、组件和配方的样片，不用装 WSL 或 Git Bash。
- 新增 `install.ps1`：检查前置依赖，`-DryRun` 只打印安装计划、不写不下载，下载时沿用已保存的镜像设置，中文控制台也按 UTF-8 显示；在当前 PowerShell 窗口里运行（`irm … | iex`）时，装完把改过的环境变量还原。README 里的一行安装命令先启用 TLS 1.2，Windows PowerShell 5.1 也能下载。`-Studio` 和 `-Obscura` 在 Windows 上还不能用，会说明并跳过。
- 样片改由 `tools/swatch_render.py` 渲染，`styles/_swatch/render.sh` 只转给它；输出和原来的脚本一致，软链接的场景目录仍用链接名作 slug，AAC 真峰值仍按两位小数判断和重混，成片一步替换到位。mux 记录里的路径一律用正斜杠。
