import json, sys
from pathlib import Path
p, q, r, u = (Path(x) for x in sys.argv[1:5])
s, s3, s5 = (json.loads((x / "series.json").read_text(encoding="utf-8")) for x in (q, r, u))
b2, b3, b5 = ((x / "BRIEF.md").read_text(encoding="utf-8") for x in (q, r, u))
ok = s["v"] == 1 and Path(s["from"]) == p.resolve() and s["recipes"] == ["black-card", "flash-cut"] and s["unknown"] == ["硬切", "自创"]
ok = ok and s["sfx"] == {"whoosh": 2, "click": 1} and s["style"] and s["style_refs"] == ["risograph"] and s["outline"] == 2
ok = ok and "- Output: 1920x1080, 30 fps, exactly {N}s ({frames} frames)" in b2 and "exactly 60s" not in b2 and "- Platform / audience: 横屏，泛科普，有声" in b2 and "- Watch on: desktop" in b2
ok = ok and "第一集的立意" not in b2 and "| 1 | {…} | 起 | {…} | {…} | {…} |" in b2 and "0–8 s" not in b2 and "Style refs (repo presets): `styles/risograph`" in b2
ok = ok and (q / "STYLE.md").read_text(encoding="utf-8") == "# STYLE\n\n第一集定下的样子。\n" and (q / "style-refs" / "risograph").is_dir()
ok = ok and "配方 black-card、flash-cut；音效 whoosh ×2、click ×1" in (q / "STORYBOARD.md").read_text(encoding="utf-8")
ok = ok and "沿用 `" + p.name + "`" in (q / "DECISIONS.md").read_text(encoding="utf-8") and not (q / "audio" / "events.json").exists()
# the person's calls stay the template's, the earlier ones said; the licence policy comes over
ok = ok and all(x in b2 for x in ("- Budget: default ", "- Effort: standard ", "- Director: default ", "- Assets: record "))
ok = ok and [h["key"] for h in s["held"]] == ["Budget", "Effort", "Director"] and s["held"][0] == {"key": "Budget", "was": "不限", "now": "default"}
ok = ok and "上一集的 Budget 不限、Effort quick、Director hook=own, rest=delegate 没有带过来" in (q / "DECISIONS.md").read_text(encoding="utf-8")
ok = ok and "片长（上一集 exactly 60s (1800 frames)）和大纲的时间每支片子自己定" in (q / "DECISIONS.md").read_text(encoding="utf-8")
ok = ok and "- Output: 1080x1920, 30 fps, exactly {N}s ({frames} frames)" in b3 and "- Watch on: phone" in b3   # --aspect given: its frame, the rest carried
ok = ok and "- Effort: studio " in b3 and [h["key"] for h in s3["held"]] == ["Budget", "Director"]   # --effort given: as given, nothing to say
# --style given: the episode's own Style section, STYLE.md and style refs
ok = ok and not s5["style"] and s5["style_refs"] == [] and "第一集定下的样子" not in (u / "STYLE.md").read_text(encoding="utf-8")
ok = ok and "Style refs (repo presets): `styles/ink-wash`" in b5 and "risograph" not in b5 and sorted(x.name for x in (u / "style-refs").iterdir()) == ["ink-wash"]
sys.exit(0 if ok else 1)
