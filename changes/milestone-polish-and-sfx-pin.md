**阶段查漏补缺、`placement.film_start` 混音对齐与 `bin/vh sfx pin` 变体稳定化**

- Why：1A–2A 阶段性收口审计发现 `bgm import|pick` 尚未接入结构化 `--json` 错误契约、`placement.film_start` 尚未接入 `bin/vh mix` 可能导致声画偏移、增删单个内置音效会因全表计数哈希重摇其余未锁定音效（试验 B），以及部分跨平台编码/路径与契约 schema 缺口。
- 新增纯标准库命令 `bin/vh sfx pin <events.json> [--from <sidecar|meta.json>] [--lib DIR] [--dry-run] [--json]`（`tools/audio/sfx_pin.py`，`interface: 18`），将未锁定变体的可变内置音效一次性写回当前派生或已采用的 `variant` 整数，保留 `@a4>`/`@#id`/`$music` 等动态引用并跳过提示音与录音文件，解决局部改声牵动全片旧音效的问题；`playbook/04-audio.md` 与 `tools/audio/README.md` 同步补充 2A 音频命令用法与克制配声指导框架。
- `tools/audio/mix.py` 与 `tools/audio/mixstate.py` 接入 `<music>.beats.json` 的 `placement.film_start`（默认链与 profile 链均自动延后音乐入点，并将节拍表纳入混音依赖以识别过期混音）。
- `tools/audio/library.py` 接入 `jsonerr.guard()` 结构化错误契约，修复 `--replace` 在台账写入失败时覆写旧文件、非对象 `--beats` 崩溃、外部 `bgm import --no-beats` 丢弃 `beats.json`、误报 `(detected: ...)` 与 `-0.0` 序列化等问题。
- 补全 `beats-edit`、`bgm-import`、`bgm-pick`、`motion-presets`、`motion-plan`、`motion-audit`、`sfx-pin` 七份 `--json` 输出 schema 与 `tools/test_contract.py` 契约校验；同步 `tools/cli.py` 与 `bin/vh` 的活动日志与子命令识别；修复 `beats.py` 空/极短音频防护、`beats_edit.py` 空拍表与错误码细分、`motion_plan.py` 吸附后 `delta_start` 与缺 `ffmpeg` 错误码、`motion.py` 越界 `--at`（`out_of_range`）与边缘 ROI 裁切溢出、`resolved.py` 反斜杠规整与确定性节拍表排序、`status.py` 独立保留项可见性、`keeps.py` `--lasts` 校验，以及多处 Windows UTF-8 与 POSIX 路径兼容。
