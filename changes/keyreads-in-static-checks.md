**`keyreads.py` 挪进 `tools/ci/py/static_checks/`**
- Why: 查"读 key 都经 `tools/keys.py`"的这段 Python 只有 `static_checks` 跑，却放在 `tools/ci/py/` 的顶上，是唯一一个不在组目录里的，所以 `tools/ci-paths.txt` 要为它单写一行。
- 挪到 `tools/ci/py/static_checks/keyreads.py`，`static_checks` 按 `"$ROOT/tools/ci/py/static_checks/keyreads.py"` 跑它，查的东西不变；`tools/ci-paths.txt` 里它那一行删掉，改它时照组目录的规矩只跑 `static_checks`。
- `python3 tools/ci_select.py --check` 现在也查 `tools/ci/py/` 顶上没有 Python 文件：每个都在跑它的那一组的目录里（`CONTRIBUTING.md` 的"推送前自查"）。`plumbing_checks` 的小仓库加了这种例子。
