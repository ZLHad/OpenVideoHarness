# BRIEF

<!-- 由 agent 根据用户需求填写，花括号是提示，不是要填满的表：这支片子用得上的写，用不上的整行删掉；standard / studio 在关卡 ① 给人看。工具读 Spec 里的 Effort、Director、Stops、Budget、Assets、Output、Watch on、Pace、Resolution、Review language 几行；必填的只有 Output 的画面尺寸和帧率、Resolution（bin/vh check 拿成片对这两行），其余的花括号写给人和 agent 看。 -->

## Spec
- Effort: standard  <!-- quick | standard | studio：做多认真，规则见 CLAUDE.md "努力程度"。用户在对话里说的优先 -->
- Director: default  <!-- 进阶写法，多数片子留 default（按 Effort 的默认）。人点名的写成 hook=own, packaging=own, rest=delegate（own 人选 / review 人过目 / delegate agent 定），stop=E3 加一个检查点。规则见 playbook/01 "导演模式"，对话里说的优先 -->
- Stops: default  <!-- 这支片子在哪几处停下来给人看，规则见 CLAUDE.md "停在哪"。default = 工具按片子算（bin/vh status 的 stops: 说现在的计划）。人说了就照写："看方向和初版"是 `1, 3`，"每步都看"是 `1, 2, 3`，检查点也写在这（`1, E3, 3`）；"直接出"不写在这一行。片子本身贵（长、3D、付费）时，这一行不写 2 也照样停，少停只认用户本人的原话（REVIEW.md） -->
- Budget: default  <!-- 付费接口这支片子最多花多少：$5、¥30、不限；0 是不花钱。default 用 LOCAL.md 的"默认预算"，都没写就不调付费接口（tools/assets/budget.py） -->
- Assets: default  <!-- strict | record：strict 下 NC、ND、BY-SA 和许可不明的素材 bin/vh assets check 判失败；record 都能用，记清并列出风险。default 用 LOCAL.md 的"素材许可"，再没有就是 strict -->
- Output: {W}x{H}, {fps} fps, exactly {N}s ({frames} frames)  <!-- 合成尺寸（代码按它写，4K 也照写 1080p 的尺寸）、帧率、时长；时长没定时写范围 {60–90}s。bin/vh check 拿成片对这一行和 Resolution 一行，对不上就失败（playbook/01 "规格"） -->
- Watch on: {watch}  <!-- 主要在哪看，定字号下限和可读性检查缩到多宽（playbook/03 §4）：phone 手机竖屏；feed 横屏片放在手机信息流里，竖着拿、不转屏；desktop 电脑，或手机转成横屏全屏。bin/vh new 按画幅填了默认值，人说了发在哪就照着改 -->
- Pace: normal  <!-- relaxed | normal | brisk：画面文字读得多从容，定 bin/vh readcheck 的目标（playbook/03 §2）。relaxed 讲解、论文、书信体，观众边读边想；normal 大多数片子；brisk 快剪、梗、卡点 MV。bin/vh new 给 math、paper 写 relaxed，meme 写 brisk，其余 normal。底线（够快读一遍）不随它变；某一段要换挡，在合成里标 data-pace -->
- Resolution: {res}  <!-- 交付哪几种：1080p、4k、1080p, 4k（4k 是合成尺寸的 2 倍），默认 1080p。4k 照常按 1080p 写合成和字号，出片时渲成 4K（HyperFrames `render --resolution 4k`，竖屏 `portrait-4k`，方形 `square-4k`，4:5 没有 4K 预设；Manim `-qk --fps 30`；Remotion `--scale=2`）；canvas、Three.js、手绘引擎和出 4K 前的检查见 playbook/01 "规格"、engines/README.md "出 4K" -->
- Review language: zh  <!-- zh | en：审阅页的语言，按用户第一句话的语言定（bin/vh new --lang）；字幕和项目文档照旧用项目自己的语言 -->
- Engine: {HyperFrames | Remotion | Manim CE | ClaudeAnimationBase (p5.brush) | other}
- Platform / audience: {where it plays, who watches, sound-on or muted}
- Language: {zh-CN | en}, narration: {TTS voice | user recording | song | none}
- Deliverables: {final.mp4 (+ 9:16 / 3:4 cuts?), cover image?, SRT?}

## Content

<!-- Strategy 块写给制作和评审的人看。按这支片子用自己的话填，示例可改。 -->

- Purpose: {看完要观众怎样：懂了 / 知道了 / 信了想用 / 会做了 / 被打动记住 / 开始想 / 被说服 / 乐了 / 表达本身——开放写法，可自拟}
- Speaker: {谁在说，和这件事是什么关系：第三方讲解者 / 当事方（品牌、作者本人）/ 亲历者 / 角色或物件 / 不出声的作者；决定语气和可信度来源}
- Audience & context: {谁看、怎么来的、在哪看：刷到随时划走 / 搜到或订阅点开愿意等 / 会议课堂 / 发给特定的人}
- Takeaway (one sentence): {观众看完带走的一句话，以及希望他产生的感受；写不出来先别写大纲}
- Core question: {观众心里会问的那个问题，整片只围绕答这一个问题}
- Domain & boundaries: {这一行的规矩和不能踩的红线，如金融医疗监管口径、学术出处、新闻时效、当事人同意；无则写 none}

- Concept (one line): {这支片子怎么讲，以及它怎么服务上面定的目的。可以用形式讲内容（如把按下回车后的 3 秒放慢到 2 分钟，屏幕上的计时器一直在走），也可以选一个视角、重排材料或直接讲。关卡 ① 用立意卡定讲法（playbook/12-ideation.md），后面的结构和画面顺着它走}
- Specifics: {the 3–5 items from NOTES.md 素材清单 the film is built on: numbers, verbatim quotes, artifacts, each with its source}
- Spine (one line): {the story in one sentence: X wants/asks ___, but ___, so ___}
- Recurring motif: {one object/visual that evolves and pays off}
- Source material: {paper path / product URL / data.csv / song path / script}

## Outline
<!-- 关卡 ① 的大纲，段数跟片子走（playbook/09-narrative.md 第 3 节）。段名按内容或阶段起，看名字就知道这段讲什么，例如"按下发送 / 信道编码与调制 / 基站接住"；起承转合、幕这类结构标签最多写进"标签"列，可以不写。
     审阅页按这张表画时间条；时间写"0–10 s"，有配乐时也可以加"小节"列。 -->
| # | 段落 | 标签 | 时间 | 观众看完知道 / 感到 | 关键画面 |
|---|---|---|---|---|---|
| 1 | {按内容起的段名} | {可不写：起 / 承 / 转 / 合} | {0–10 s} | {…} | {…} |

## Style
- Style refs (repo presets): {none}  <!-- styles/ 里拿来参考的预设，bin/vh new --style a,b 或 bin/vh style apply 会填；参考，不是规定：借了什么记进 DECISIONS.md，和它们不一样不用解释 -->
- Refs (2–3 named works): {…}
- Explicitly NOT: {what this film won't look like, and why, from the concept}
- Palette: bg {hex}, fg {hex}, accent {hex}  <!-- 默认一个饱和强调色；立意要几个颜色时，在 STYLE.md 写明每个颜色的意思 -->
- Type: {display} + {mono | serif}
- Motion: {从立意推出：缓动的语域、快慢、2–3 种转场、主方向；没想法时从 playbook/03 §1、§2、§6 的默认值起步。卡通、手绘照 ANIMATION_GUIDE.md}

## Text rules
- On screen at once: <= {8} words or {16} CJK chars per line; min sizes and the safe box follow Watch on (playbook/03 §4, §5): {numbers for this film}
- Reading time: the floor and the Pace target are TASTE_CHECKLIST #5 (`bin/vh readcheck`); exceptions in this film: {none}
- Navigation and pause pages: {none}  <!-- 章节进度条里不是当前一章的块、片尾的参考页：不按限时阅读算、字号低于下限，都要人本人同意，在提出它的那一站就问（playbook/03 §4"导航和暂停页"），同意了写成"进度条 6 块，当前块 44 px，其余 32 px；片尾参考页 32 px，停 4 s（REVIEW.md 关卡 ②）" -->

## Determinism
Every frame is a pure function of t (CLAUDE.md hard rule 1).

## Process
<!-- 流程见 CLAUDE.md 和 playbook/01-pipeline.md，这里不重抄；只记本片和默认流程不一样的地方，例如跳过的关卡（用户原话在 REVIEW.md）。在哪几处停写在上面 Spec 的 Stops 一行。 -->
{none}

## Acceptance
- [ ] {e.g. hook readable within 1s with sound off}
- [ ] {e.g. every number matches source}
- [ ] {e.g. 45s ±0.5s, 1080x1920, loudness -14 LUFS}

## TYPE
- Type doc: {type doc}  <!-- 这类片子的默认做法在类型文档的"Prompt 增量块"里，立意定了再读：画幅、字幕规格、平台安全区这类类型参数照用，抄进上面各节；语域、配色、节拍顺序是默认口味，和立意冲突时以立意为准（playbook/12-ideation.md 第 6 节）。 -->
