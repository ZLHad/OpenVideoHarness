# 内部视频基准

维护者用这套工具对比两次视频制作流程。命令只读写本地文件，用 Python 3.9 或更新版本即可运行。制作、检查与评审由维护者另行安排，工具不会联网、调用模型或付费服务，也不渲染视频。

## 一次对比

从仓库根目录运行，分别为两组建立记录。

```sh
python3 tools/bench/bench.py list --suite all
python3 tools/bench/bench.py init ../bench-baseline --label workflow-baseline
python3 tools/bench/bench.py init ../bench-candidate --label workflow-candidate
```

`init` 记下 Git 提交、文档字节数和阅读量估算，并为每道题保存原始 `PROMPT.txt` 和 `meta.json`。默认使用 `core`。用 `--suite all --tasks H,T` 可以从两个套件中选题。写入已有的非空目录需要 `--force`，它重建所选任务的提示词和元数据模板，并使此前的汇总失效。

把影片项目放进各题的 `tasks/<ID>/project/`，在同题的 `meta.json` 中填写已知的用时、用量、费用。项目在别处时，优先读取 `meta.json` 的 `project`，相对路径从 `tasks/<ID>/` 起算。也可以把该目录直接作为项目目录，在里面放 `BRIEF.md` 或 `out/`。

```sh
python3 tools/bench/bench.py measure ../bench-baseline
python3 tools/bench/bench.py measure ../bench-candidate
python3 tools/bench/bench.py compare ../bench-baseline ../bench-candidate
python3 tools/bench/bench.py blind-pack ../bench-baseline ../bench-candidate --out ../bench-review --seed 42
```

`measure` 写出 `summary.json`。检查记录按修改时间取最新，同一时间取文件名按字典序排在最后的记录。底线通过率以有检查记录的任务数为分母，各项均值使用有该项数据的记录。`compare` 计算 B − A，客观汇总取双方都测量过的任务，阅读量按共同视频类型逐列对比。

把 `packet/` 给一位全新上下文的评审。评分填入 `scores.template.json` 的副本，交回 `scores.json`，再由维护者解盲。

```sh
python3 tools/bench/bench.py compare ../bench-baseline ../bench-candidate --manifest ../bench-review/manifest.json --scores ../bench-review/packet/scores.json --out ../bench-report.md
```

五条命令都可加 `--json`。`compare` 同时接受 `--out` 和 `--json`，前者保存 Markdown，后者在标准输出返回结构化数据。

## 题目

| 套件 | 题目 |
|---|---|
| `core` · 5 道 | H 冬天的白气，P 世界人口，S 拾页发布，R1 重疾险科普，R2 安护宝品牌短片 |
| `extended` · 2 道 | T snip 操作教程，E TCP 拥塞控制讲解 |

R1 和 R2 用同一题材观察第三方科普与品牌宣传的区别。评审逐项评 `purpose_fit`，然后在各自任务内比较 `better_purpose_fit`。题目的分析标签 `purpose_hint` 留在 `tasks.json` 和 `run.json` 里，交给制作者和评审的 `PROMPT.txt` 只取原始需求。

## 静止风险

`slide_deck_risk` 在静止占比缺失时留空。否则先计算 `still = clamp((still_share - 0.35) / 0.55, 0, 1)`。有开头事件数时，再计算 `opening = clamp((least - events) / max(least, 1), 0, 1)`，`least` 缺失或为 0 时取 2。总分为 `0.70 × still + 0.30 × opening`，缺开头事件数时直接用 `still`。结果保留四位小数，随汇总保留计算输入，供评审定位需要细看的片段。底线通过率仍由检查记录的判定决定。

## 盲评包

种子和任务编号决定每道题各自的排列。`manifest.json` 留给维护者，记录组名、目录、Git 提交和编号映射。`packet/` 只包含评审说明、评分模板、题目、脱敏简报、检查数字和以 `sheet-01.png` 等中性名字复制的联系表。命令发布前逐个核验包里的路径和文本，遇到固定字段与组名等标识冲突会报错。给两组使用有区分度的目录名和标签，由提交者核对联系表画面和内嵌信息。`blind-pack --force` 会重建 `manifest.json` 与整个 `packet/`。
