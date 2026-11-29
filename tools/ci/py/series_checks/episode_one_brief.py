import json, sys
from pathlib import Path
p = Path(sys.argv[1])
b = (p / "BRIEF.md").read_text(encoding="utf-8")
for old, new in (("- Output: 1920x1080, 30 fps, exactly {N}s ({frames} frames)", "- Output: 1920x1080, 30 fps, exactly 60s (1800 frames)"),   # bin/vh new fills the rate
                 ("- Platform / audience: {where it plays, who watches, sound-on or muted}", "- Platform / audience: 横屏，泛科普，有声"),
                 ("- Effort: standard ", "- Effort: quick "), ("- Budget: default ", "- Budget: 不限 "),
                 ("- Director: default ", "- Director: hook=own, rest=delegate "), ("- Assets: default ", "- Assets: record "),
                 ("- Concept (one line): {", "- Concept (one line): 第一集的立意 {"),
                 ("| 1 | {按内容起的段名} | {可不写：起 / 承 / 转 / 合} | {0–10 s} | {…} | {…} |", "| 1 | 冷开场设问 | 起 | 0–8 s | 一个问题 | 警笛 |\n| 2 | 回扣 | 合 | 8–60 s | 答案 | 街景 |")):
    assert old in b, old
    b = b.replace(old, new)
(p / "BRIEF.md").write_text(b, encoding="utf-8")
(p / "STYLE.md").write_text("# STYLE\n\n第一集定下的样子。\n", encoding="utf-8")
(p / "STORYBOARD.md").write_text((p / "STORYBOARD.md").read_text(encoding="utf-8") + "\n| # | 配方 | 转场出 |\n|---|---|---|\n| A | black-card | flash-cut |\n| B | 自创 | 硬切 |\n", encoding="utf-8")
(p / "audio" / "events.json").write_text(json.dumps([{"t": 1, "sfx": "whoosh"}, {"t": 2, "sfx": "click"}, {"t": 3, "sfx": "whoosh"}]), encoding="utf-8")
