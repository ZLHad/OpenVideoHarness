**过渡期的 import 白名单只剩四行：`activity`、`jsonerr`、`keys`、`settings`**
- Why: 客户端读数据的地方都改用了命令（`artifacts read`、`status --light`、`status --words`、`projects <项目>`、`review --body`、`--stage`、`--words` 等），读数据的九个模块不再 import。白名单只减不加，用不到的名字留在表上，只会让这些模块改起来束手束脚。
- `docs/project-format.md` 过渡期一节的表去掉 `checkrec`、`gatecheck`、`packcheck`、`projects`、`resolved`、`review`、`shot_source`、`standing`、`status` 九行；剩下四行也去掉客户端不再用的名字：`activity` 的 `read`、`runs`，`keys` 测试用的 `forget`、`has_codex`、`missing`、`_CACHE`，`settings` 读设置的 `load`、`path`、`studio`、`mirror`、`kept_own`。
- 核对这张表的检查不再要求至少 10 行，改成这一节写出来的每一行表格都要读得出来（至少一行）：表再缩，也不用跟着改数。
