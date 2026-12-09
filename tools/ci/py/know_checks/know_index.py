import json, re, sys
from pathlib import Path
sys.path.insert(0, "tools")
import know
d = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
units, by = d["units"], d["by_kind"]
ok = all(by.get(k, 0) > 0 for k in ("recipe", "style", "doc", "case")) and len(units) == sum(by.values())
ok = ok and all(set(u) >= {"kind", "id", "title", "file", "line", "summary", "tags", "chars"} and u["title"] for u in units)
tones = json.loads(Path("styles/families.json").read_text(encoding="utf-8"))["tags"]["tone"]["values"]
for u in units:   # a section's line is its heading's (or line 1, a file's lead)
    if u["kind"] in ("doc", "case") and u["line"] > 1:
        line = Path(u["file"]).read_text(encoding="utf-8").splitlines()[u["line"] - 1]
        ok = ok and bool(re.match(r"#{2,3} ", line))
    if u["kind"] == "style" and u["pack"] == "@core/builtin":
        tokens = json.loads(Path(u["file"]).with_name("tokens.json").read_text(encoding="utf-8"))
        tone = tones[tokens["tags"]["tone"]]
        ok = ok and {tone["zh"], tone["en"]} <= set(u["tags"])
ok = ok and len({u["id"] for u in units}) == len(units)
ok = ok and know.own_tags("text <!-- know: 翻页, 纸面、转场 --> more") == ["翻页", "纸面", "转场"]
ok = ok and know.terms("章节进度条 black-card") == ["章节", "节进", "进度", "度条", "black-card", "black", "card"]
sys.exit(0 if ok else 1)
