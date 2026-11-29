**补回"读 key 都经 `tools/keys.py`"的检查；`bin/vh sync-agents --check`；入口文件有了大小上限；手绘引擎的 p5 升到 2.4.0**
- Why: 拆分 Studio 时，查"每处读服务的 key 都经 `tools/keys.py`"的那项检查跟着 Studio 的设置页一起移走了，这个仓库就没人查了；`sync-agents` 给了 `--check` 也照样重写文件；`CLAUDE.md` 已经 29 KB，离 Codex 读 `AGENTS.md` 的上限只差 3 KB 多，超了不会报错，只会悄悄丢掉后面的部分。
- `tools/ci/py/keyreads.py`（`static_checks` 每次跑）：在 `bin/`、`tools/`、`engines/`、`components/`、`styles/` 的代码里找绕过 `tools/keys.py` 直接从环境变量读 key 的地方，自己先拿旧写法试一遍，确认还认得出来。
- `bin/vh sync-agents --check`：说出 `CLAUDE.md` 的命令行一行、`AGENTS.md`、插件里的 skill 副本和版本哪些过时，什么都不写，有过时的就退出 1；不认识的参数现在是用法错误（2），以前会被悄悄忽略、照样重写。
- `doc_checks`：`CLAUDE.md` 和 `AGENTS.md` 都不超过 32768 字节（Codex CLI 读 `AGENTS.md` 的默认上限），超了就红，提示挪一部分进 `playbook/`。
- 手绘引擎（`engines/ClaudeAnimationBase`）的 p5 从 2.3.3 升到 2.4.0（#244）：showcase 01 在两个版本下渲 0.5、3、6、9、11.5 秒的全图，逐像素相同。
- 拆 `tools/ci.sh` 时留下的两个没用的变量（activity 组的 `i`、history 组的 `n0`）删掉，它们整文件的 SC2034 豁免也去掉了。
