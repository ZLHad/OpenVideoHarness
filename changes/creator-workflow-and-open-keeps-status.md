**版本与状态接口透出保留项及产品片盲读与局部返修规范（interface 16）**

- Why: 客户端在展示当前状态与向助手透传当前版本上下文时，此前无法从 `versions --json` 或 `status --json` 直接读到已生效的开放保留项（`.ovh/keeps.json`），需额外起子进程且难以区分“无保留项”与“保留记录损坏”；同时产品介绍片和叙事文档缺少静音盲看、纯听去名与局部返修范围约束的具体核查口径。
- `tools/versions.py` 与 `tools/status.py` 在 `versions --json` 和 `status.versions` 中新增 `keeps` 字段（`interface: 16`），返回 `.ovh/keeps.json` 中未结束保留项的紧凑摘要（`id`、`film`、`track`、`seconds`、`version`、`lasts`、`said`），保留记录无法读取时返回 `null` 而不使状态接口失败；同步更新 `tools/commands.json`、输出 schema、`docs/project-format.md` 与 `audit_checks` 回归用例。
- 在 `video-types/03-product-promo.md` 与 `playbook/09-narrative.md` 补充静音盲看测试（无声且遮住解说字幕能否看清谁、做什么、哪一下改变结果）、纯听去名测试（遮掉产品名删去通用空话）以及局部返修只读当前版本源码、目标锚点、未解除保留项与按需单节参考的范围纪律。
