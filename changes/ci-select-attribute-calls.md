**`tools/ci.sh --changed` 不再把 Python 的属性调用当成 bash 函数**
- Why: `smoke_checks` 里一段 Python 调 `R.library_checks(lib)`（`tools/recipes.py` 的函数），`tools/ci_select.py` 把它算作调用了 bash 函数 `library_checks`，改 `library_checks` 时 `--changed` 会多跑 `smoke_checks`。
- 在检查的脚本里找谁调用一个函数时，跟在点号后面的同名词不算（`bin/vh` 那边本来就不算）。改 `library_checks` 现在只跑 `assets_checks` 和每次都跑的几组。
- 检查：`plumbing_checks` 测 `ci_select` 的小仓库里，一组的 Python 调了和另一组的辅助函数同名的模块函数，改那个辅助函数不会多选这一组。
