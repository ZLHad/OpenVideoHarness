**CI 里的 Python 挪成文件：一段一个，pyflakes 查得到，单独也能跑**
- Why: 272 段 Python 以 heredoc 写在 `tools/ci/groups/` 的组文件里。pyflakes 查不到它们（第一次查就出了 16 处），出了错只报 `<stdin>` 的行号，想单独跑一段得先把它抠出来；macOS 自带的 bash 3.2 还会吞掉 `$( )` 里 heredoc 的反斜杠续行。
- 每段原样搬进 `tools/ci/py/<组>/<名字>.py`，名字说它查什么。组文件里改成 `python3 "$ROOT/tools/ci/py/<组>/<名字>.py" <原来的参数> </dev/null`：stdin 和原来 heredoc 读完以后一样是空的，它起的命令不会去读终端或循环的输入。写成临时文件给后面用的换成 `cp`，存进变量再 `python3 -c` 跑的换成文件的路径，在 `tools/` 下靠当前目录 import 的那一段加了 `PYTHONPATH`。`tools/ci/lib.sh` 的 `px_are` 留在原处。挪完逐段核过：把文件塞回去和原来的组文件逐字节相同，bash 自己读到的 heredoc 正文和文件内容相同；`tools/ci.sh --committed` 整跑前后通过的检查一样。
- pyflakes 查出来的改掉了：14 个没用到的 import，一个没用到的变量，一个没有占位的 f 字符串。`voices_end_on_zero` 里的 `import music` 看着没用，其实它载入时往声音表里加了 11 个声音，删了就少查这些，所以留着并改成用到它。
- `tools/ci.sh --changed`（`tools/ci_select.py`）：`tools/ci/py/<组>/` 下的文件改了、加了、删了，跑那一组；`--check` 查每个文件都在某一组的目录里，那一组的文件跑它，别的文件不写到它。这些 Python 里跑的 `bin/vh` 命令照旧算给它那一组，和写在组函数里时一样。新加的检查也这样写（`CONTRIBUTING.md` 的"推送前自查"）。
