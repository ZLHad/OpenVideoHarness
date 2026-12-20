**可编辑工程快照与可撤销版本恢复（interface 15）**

- Why: 此前 `bin/vh versions use` 仅把旧版 MP4 换回目标路径，页面源码、分镜、声音参数与素材引用仍留在新版，切回旧版后再重渲染会把旧版内容覆盖掉；同时缺乏并发基线校验，容易在多窗口或并发操作下覆盖新决定。
- 新增 `tools/snapshots.py`，在 `<project>/.ovh/snapshots/` 中以内容寻址方式保存与成片版本绑定的可编辑工程快照（页面代码、样式、分镜、时间线与事件 JSON、音频输入、项目内素材等），按 sha256 去重；明确保留并排除 `REVIEW.md`、`.ovh/`、`out/`、`media/`、`node_modules/`、符号链接、隐藏文件与疑似 API Key 文件；超大文件以 sha256 校验引用记录而不重复拷贝。
- `tools/versions.py` 在 `render`/`patch` 提交新版本时自动绑定工程快照，在 `versions --json` 与 `status --json` 中暴露 `snapshot`、`editable`、`editable_why`、`stamp` 与 `last_switch`；`bin/vh versions use` 新增 `--project`、`--video-only`、`--expect-current`、`--expect-stamp`、`--snapshot` 与 `--json`，恢复前先保存当前工作区（`saved_before`）确保可撤销，并严格校验无快照/损坏快照边界与并发冲突，绝不自动解除开放保留项（`.ovh/keeps.json`）。
- 顺带修正 `tools/keeps.py` 两处提示措辞：保留项指向的版本无法验证时明确给出 `bin/vh versions keep end` 解除方式，并避免在 `versions.json` 可读但保留版本缺失时误报“版本记录读不了”。
