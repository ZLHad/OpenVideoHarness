**精确选区锚点与时间线稳定事件/出场标识（interface 14）**
- Why: 在 60fps 或 29.97fps 等帧率下，仅用保留小数点后 1–2 位的秒数定位会出现跨帧合并与 1 帧漂移；同时同一素材多次出场或同名音效需要稳定的镜头出场与显式事件 ID 才能区分"哪一次"。
- `tools/timegrid.py` 新增 `rational_rate()` 与 `frame_seconds()`，支持有理帧率 `[num, den]` 与整数帧的零漂移互转。
- `bin/vh timeline --resolved --json` 新增 `fps_rate`、`cfr`、`events`（仅保留显式 `id`，不按数组下标伪造）与 `occurrences`（区分同一素材在不同镜头的第几次出场），VFR 或默认退回帧率时不伪造帧号。
- `tools/project_reader.py` 保留 `music.hits[].id`；`docs/project-format.md` 与 `tools/review_feedback.py` 支持 `event:` / `occurrence:` 目标前缀以及可选 `items[].anchor` 与 `items[].ref`。
