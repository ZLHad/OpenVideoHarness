**CI 里跨行的 `python3 -c` 也挪成文件，`ci_select --check` 拦组文件里的 Python**
- Why: 上一轮把组文件里的 heredoc 挪成了文件，还剩 27 段跨行的 `python3 -c`：pyflakes 照样查不到，出错只报 `<string>` 的行号，想单独跑也得先抠出来。组文件里新写的 Python 也没有东西拦着。
- 27 段挪进 `tools/ci/py/<组>/<名字>.py`，Python 文字不变（逐段和 bash 自己读出来的程序比过）。组文件里改成 `python3 "$ROOT/tools/ci/py/<组>/<名字>.py" <原来的参数> </dev/null`；有两段从管道读标准输入，照旧接管道。`concept_checks` 那段原来在双引号里靠 shell 插值拿到 `$i`，改成参数传，造出的 PNG 和原来逐字节相同。
- `python3 tools/ci_select.py --check` 拦 `tools/ci.sh` 和组文件里的两种写法：当作 Python 程序的 heredoc（`python3 - <<'PY'`、写出一个 .py 文件、定界符以 `PY` 开头）和跨行的 `python3 -c`（`python3.11`、`-W ignore` 这样带选项的、`-c` 后面换行才写程序的也算）。单行的 `-c` 照旧可以，给一个 .py 文件喂数据的 heredoc 也可以；`tools/ci/lib.sh` 不查。拿挪之前的组文件试过：#261 之前的 272 段 heredoc 和这次的 27 段都报出来，HTML、JS、shell 替身这些 heredoc 和算术里的 `<<` 不报。
- 检查：`plumbing_checks` 测 `ci_select` 的小仓库里，一组的文件写了喂给 Python 的 heredoc、写出 .py 文件的 heredoc（`>` 写在标记前后都算）、几种跨行的 `-c`，`--check` 都报；单行的 `-c`、移位、HTML 的 heredoc、给 .py 文件喂数据的 heredoc 不报。`CONTRIBUTING.md` 的"推送前自查"跟着改。
