**过渡期的 import 白名单少了三行：`assets.ledger`、`schemalite`、`vhdraw`**
- Why: 仓库外的客户端不再 import 这三个模块：文件哈希、照 schema 查记录、按名字找片子，它改成自己做。白名单只减不加，用不到的名字留在表上，只会让这几个模块改起来束手束脚。
- `docs/project-format.md` 过渡期一节的表去掉这三行；`standing` 那一行的"谁在用"补上"在做"那一句（客户端拿 `WORDS` 不只在测试里）。
- `vhdraw` 不再转发 `project_dir`、`projects_base`：仓库里没有从它取这两个名字的地方，要用就从 `tools/projects.py` 取。`vhdraw.Usage`、`vhdraw.shown` 照旧。
- 按名字找片子的规则没变：一个文件夹，或者 `$OVH_PROJECTS`、`<仓库>/projects` 下的名字，日期前缀可以省。
