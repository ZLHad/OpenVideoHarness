**`bin/vh check` 说开头几秒发生了什么，什么都没发生时警告**
- Why: 静止段从 3 秒起才报，开头没有专门的检查；钩子只靠 reviewer 看 0–3 秒的逐帧图。
- `tools/isoframes.py --motion` 多报一行：前 3 秒有几个画面事件（硬切，和静止 0.2 秒以上之后又动起来）、第一个在几秒、静止占多少。一个事件都没有时是警告，不失败；`check` 带出这一行，记录里多一条 `check.opening`，出路指向钩子配方。`--opening <秒>`、`--opening-events <个>` 可调。
- 默认值是量出来的：五支 showcase 成片和 33 支风格样片，前 3 秒都有 1 个以上的事件。静止占比只说不判：慢慢写出来的公式变化太小，算不上在动（showcase 03 开头 97% 静止，但有 2 次开始动）。没有跟 BRIEF 的 `Pace` 走：这一行查的是"开头有没有东西发生"，快慢各档都该有。
- `check --json` 记录的 `motion` 多一个 `opening`（`docs/project-format.md`）。
- 检查：`smoke_checks` 加一条，开头静止 4 秒的合成片警告，开头就在动的不警告，两支的退出码都是 0。
