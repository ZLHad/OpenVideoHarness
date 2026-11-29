**真做片子时撞到的几处：系列下一集不带片长，换剪辑表只说一句，有剪辑表的项目直接出封面，脚手架的 10 秒不再悄悄截掉字幕；四条会偶发失败的检查**
- Why: 用这套工具做一支 12 分钟的长片、几支从零开始的测试片时，撞到几处工具不顺手的地方：上一支 33:31 的片长被当成新一集的默认，换一份剪辑表看上去像镜头全丢了，封面要绕到 `film.html` 上去出，HyperFrames 脚手架根节点的 10 秒把之后的字幕都略掉了。另有四条检查在 GitHub 的机器上偶发失败，每次都得重跑。
- `bin/vh new --from`：新一集带上一集的画幅和帧率，片长留给这一集自己写；大纲只留 `#` 和"标签"两列，"时间""小节"清空。输出和 `DECISIONS.md` 都写明上一集多长（`tools/series.py`）。
- `bin/vh edit build`：上一次的条目大半不在这份剪辑表里时（比如分镜的 animatic 换成了全片的剪辑表），只说"another edit list"和有几条还在，不再一条条报 "S1_1 is gone …"（`tools/edit.py`）。
- `bin/vh frames <项目> --covers` 在有 `edit.json` 的项目上画项目自己那一页（`film.html` 等）的 `COVERS`，并说出用的是哪一页；项目没有自己的页时，照旧说怎么做（`tools/film/frames.mjs`）。
- `bin/vh captions` 因为 `index.html` 根节点的 `data-duration` 比旁白短而略掉字幕卡时，说出两边各多长、去改哪一处；`bin/vh hf-init` 搭完脚手架时说出根节点是几秒（HyperFrames 0.8 的空白模板是 10 秒）。
- 运行记录里，Studio 给自己起的 agent 设 `OVH_STUDIO_AGENT=1`，`bin/vh` 把它记成那次运行的 `agent.studio`；`tools/standing.py` 认一个 agent 是不是 Studio 起的，先看这一项，看父进程的老办法再留一个版本（`docs/project-format.md`、两份输出 schema）。
- 说明：`bin/vh web` 在后台无头打开网页，不在人眼前弹窗，要点击、登录的页才用 agent 自己的浏览器（CLAUDE.md、`skills/open-video-harness-web`）；翻页里要露出章名时，翻页长度按章名的读时定，`COVERS` 的 `at` 收秒数、cue 字符串或 getter（`engines/canvas-film/README.md`）；录音文件当音效用时不能在事件里变调，先用 ffmpeg 做好几个音高（`tools/audio/README.md`）；竖屏按整个安全框排版（`playbook/03-motion-design.md`）；Manim 每段时长取整帧、进 mux 前转 BT.709（`video-types/01-math-science-explainer.md`）；`hyperframes snapshot` 的帧存在 `.hyperframes/artifacts/snapshots/<id>/`（`engines/README.md`）。
- 检查：`status_checks` 和 `new_checks` 各有一处同名项目，跨过零点时会建出两个日期的文件夹（main 的定时检查 11-28 就这样红过一次）：`status_checks` 那一处平常测到的其实是前面另一支片子，现在用自己的名字；`new_checks` 测"重名会被拒"之前先建一份当天的。"Ctrl-C under uv run" 等替身 uv 起来再发 Ctrl-C（最多等 60 s，原来 10 s 一到就发，等不到就说出来），替身改用一收到信号就能退的等待；"edit list after a new take" 失败时说出是帧数、PSNR 还是分段对不上。
