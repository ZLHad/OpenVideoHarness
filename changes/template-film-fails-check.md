**`bin/vh check` 判没改过的模板片失败**
- Why: `bin/vh new` 建出来、一行没改的片子，渲出来能过 `check`；"没有占位"是 CLAUDE.md 的底线，原来只有 `bin/vh status` 的"还要填"在数 BRIEF 里的 `{…}`。
- `check` 加一项失败（`check.template`，`tools/templatecheck.py`），三种情况各报一条，写明文件和行：片子的文件还是引擎的示例原样（page 的 `film.html`、canvas-film 的 `src/50-shots.js`、ClaudeAnimationBase 页面还载入的 `src/scenes/demo.js`、HyperFrames 脚手架只有一个 "Title" 标题的合成）；片子的文件里还留着模板的占位标记；BRIEF 的 Output 行的尺寸、帧率或 Resolution 行还是 `{…}`（模板说必填的就这几处，其余花括号写给人看，没定的片长也不算）。`out/review/`、`out/check/` 下的草图样片和 animatic 不算片子，不查。
- 占位标记统一成一行 `OVH:PLACEHOLDER`，写在各引擎示例里要换掉的地方；`bin/vh hf-init` 把它写进 HyperFrames 的脚手架（`tools/hfinit.py mark`）。示例换成片子以后删掉这一行。
- 片子还是模板时，`bin/vh status` 的下一步说先写片子、渲草稿，不再说去渲正式版。
- 检查：`new_checks` 用 page、canvas-film 和替身 npx 搭的 HyperFrames 脚手架各建一支片子，渲 2 秒的测试画面：原样时失败并写明是哪个文件，改了画面但留着标记时失败，删掉标记后通过；BRIEF 的尺寸换回 `{W}x{H}` 时失败；`out/review/` 下的样片不报。
