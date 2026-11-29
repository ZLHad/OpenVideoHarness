import json, re, sys
from pathlib import Path
p = Path(sys.argv[1]); d = p / "research/digest/talk"
plan, said = json.loads((d / "plan.json").read_text(encoding="utf-8")), json.loads((d / "said.json").read_text(encoding="utf-8"))
tr = (d / "transcript.md").read_text(encoding="utf-8")
refs = json.loads((p / "research/refs.json").read_text(encoding="utf-8"))
ok = [r["id"] for r in refs["assets"]] == ["talk"] and plan["chunks"] == [[0.0, 60], [60, 120], [120, 150.0]]
ok = ok and len(said["cues"]) == 30 and said["cues"][0] == {"start": 0.5, "end": 3.7, "text": "我们先从一个问题开始。"}
ok = ok and sorted(x.name for x in (d / "chunks").iterdir()) == ["001.json", "002.json", "003.json"]
heads = re.findall(r"(?m)^## .*$", tr)
ok = ok and heads == ["## 1 · 00:00–01:00", "## 我的小结：开场", "## 2 · 01:00–02:00", "## 3 · 02:00–02:30"]   # a heading of one's own kept
ok = ok and "- [00:00](../../../talk.mp4#t=0) **口播** 我们先从一个问题开始。为什么天空是蓝的？光在大气里会散射。" in tr   # CJK joined with no space
ok = ok and tr.count("冒充") == 1 and tr.count("**画面** 彩条") == 1 and "  右上角的字跟着动" in tr   # a said line by hand kept
for mine in ("一句话：这支讲", "- 注意：我自己记的一条", "# 我的笔记标题"):   # head lines, the tool's prefixes or not
    ok = ok and tr.count(mine) == 1 and tr.index(mine) < tr.index("## 1 ·")
ok = ok and bool(plan["written"]) and bool(plan["head"]) and "- 注意：我自己记的一条" not in plan["head"]
ok = ok and tr.count("本段要点：散射") == 1 and tr.index("[01:45]") < tr.index("本段要点：散射") < tr.index("## 3 ·")   # after the line it followed
ok = ok and tr.count("一句话：这支讲") == 1 and tr.index("一句话：这支讲") < tr.index("## 1 ·")   # the head keeps it
sec2 = tr.split("## 2 ·")[1].split("## 3 ·")[0]; sec1 = tr.split("## 2 ·")[0]
ok = ok and "**屏幕字** 「TEST」" in sec1 and "彩条测试图" in sec2
lines = sec2.splitlines()
at = lambda s: next(i for i, l in enumerate(lines) if s in l)
ok = ok and at("[01:00]") < at("**看帧**") < at("[01:15]") < at("**画面**") < at("[01:30]")   # sorted by time
ok = ok and "[01:10–01:30](../../../talk.mp4#t=70) **看帧** 25 帧，每 0.8 s · [联系表](look/00070-00090/sheet.jpg)" in tr
lk = d / "look/00070-00090"
frames = sorted(x.name for x in lk.glob("t*.jpg"))
ok = ok and len(frames) == 25 and frames[0] == "t00070.40.jpg" and (lk / "sheet.jpg").stat().st_size > 0
ok = ok and json.loads((lk / "captions.json").read_text(encoding="utf-8"))["t00070.40.jpg"] == "01:10.4"
ok = ok and len(list((d / "look/00140-00150").glob("t*.jpg"))) == 20
ok = ok and [x["dir"] for x in plan["looks"]] == ["look/00070-00090", "look/00140-00150"]
sys.exit(0 if ok else 1)
