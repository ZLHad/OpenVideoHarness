# quick 路径卡

用户要 `quick` 时（档位怎么定见 CLAUDE.md"努力程度"），不用把各步列的文档都读完，照这张卡做。人点名要拍板的事照样停（`playbook/01-pipeline.md` 的"导演模式"）；其余都是 `delegate`；需求有歧义时最多问 1 个问题。底线照旧（CLAUDE.md"任何档位都不降的底线"）。走到哪一步、下一步做什么，`bin/vh status <项目>` 的 `next:` 会说。

走"不用引擎"的路（`bin/vh new … --engine page`，CLAUDE.md 路由表的第一行）时不用读这张卡：`engines/page/README.md` 里有这一档要做的事。

1. **读**：路由表对应的类型文档，只读"工作流"和"禁止"两节（"Prompt 增量块"是这类片子的默认做法，挑定立意以后再读）；再读 `engines/README.md` 里对应引擎的一节，HyperFrames 先看其中的"最小写法"。
2. **建项目和立意**：`bin/vh new <type> <slug> --effort quick`，再跑 `bin/vh effort quick` 看这一档每一项做多少。先按人指定的参考、续集和品牌约定核对素材。立意已定就照做。还没定时，把两三个一句话点子写进 `NOTES.md`（`playbook/12-ideation.md` 第 3 节），再用 `bin/vh strategy near <项目> --json` 查上次取舍的理由这回是否适用，挑一个，写一行为什么，再写一行同题视频最常见的做法，交付时一起列给人看（第 7 节最后一条）；然后读类型文档的 Prompt 增量块，决定留哪些默认，留下的写进 BRIEF。风格从立意推出来；想参考预设就 `bin/vh style apply <preset[,preset]> <project>`（`bin/vh style list` 挑），副本放进项目的 `style-refs/`，写 STYLE.md 前翻一遍；借了什么在 `DECISIONS.md` 记一行，和它不一样不用解释。立意和风格各写一行理由进 `DECISIONS.md`；改了哪些口味默认，交付时一并列出。
3. **写**：补齐 BRIEF；分镜只写简表（镜头、时长、reads）；然后写场景代码。HyperFrames 用 `bin/vh hf run <项目>` 调用项目的安装。写完一段，用 `bin/vh hf run <项目> snapshot --at <秒> --describe false` 看几个关键时刻。
4. **出片**：HyperFrames `bin/vh hf run <项目> render --quality draft --output out/draft.mp4`；用 `&` 或 `nohup` 放到后台、命令在渲染结束前返回时，在那一行前加 `HYPERFRAMES_RENDER_DETACHED=1`，否则 shell 一退出，渲染就自己取消（`engines/README.md`）。手绘类用 `node render.mjs --clip --out=out/draft.mp4`。
5. **自查一遍，最弱的一处改一遍**：`bin/vh sheet out/draft.mp4` 看整片联系表，对着 `templates/TASTE_CHECKLIST.md` 的 20 条速查；有字就跑 `bin/vh readcheck <项目>`。再看两样（命令见 `playbook/02-verification.md` 的"手机测试"）：一张按目标屏缩的联系表（BRIEF 的 `Watch on`：phone、feed 缩到 360 px 宽，desktop 缩到 640），必读字读不读得出，读数、标签别贴着下限；前 2 s 的逐帧 strip：要进信息流的片子，看是不是第 0 帧就在动、有没有让人停下来的东西。`quick` 没有 reviewer，这两样最容易漏（`docs/research/06-concept-first-ab.md`）。然后挑全片最弱的一处，换一种做法重做，同一位置比，留更好的那版；`quick` 只改这一处。
6. **声音**（要的话）：`bin/vh music` 或 `bin/vh tts`，再 `bin/vh mix`（`profile=… dur=<画面秒数> stems=<项目>/audio/stems`）、`bin/vh qa <混音> <节拍表> --stems <同一个文件夹>`（没有配乐就不写节拍表；少了它们，谱子自己的休止和起伏会被当成问题）、`bin/vh mux`。
7. **交付**：自查过了就出正式画质（HyperFrames `bin/vh hf run <项目> render --quality delivery --output out/final.mp4`），档位只管迭代多少，不降成片的画质；`bin/vh check out/final.mp4` 必跑；把用户说过的话逐条对一遍（`playbook/01-pipeline.md` 的"交付前"，quick 没有关卡记录，对最初的需求和 REVIEW.md 里记下的话）；交 mp4 路径、联系表、自己最不满意的 1–2 处，以及 `DECISIONS.md` 里要人看的几行：选了哪个立意、刻意没选的最典型做法、改了哪些口味默认。
