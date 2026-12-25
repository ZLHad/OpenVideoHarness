import json, sys
from pathlib import Path
g = Path(sys.argv[1]); f = g / "out/review/gate-1.json"
d = json.loads(f.read_text(encoding="utf-8"))
if "critic" in d:
    sys.exit("a standard film's skeleton asks for a strategy review (a studio film's does)")
opts = d["decisions"][0]["options"]
if not all(len(o.get("titles", [])) == 2 and "C1–C5" in o.get("cover", "") for o in opts):
    sys.exit("the skeleton's cards have no titles or cover: " + json.dumps(opts, ensure_ascii=False)[:300])
for o in opts:
    o.update(label=f"卡 {o['id']}", pro="画面", con="风险", titles=[f"标题{o['id']}一", f"标题{o['id']}二"], cover=f"C1 大字报：封面{o['id']}")
    del o["frame"]
d["decisions"][0].update(question="选哪张？", recommend="A", why="理由"); d["summary"] = "选立意"; d["delegated"] = ["规格"]
d["appendix"] = [{"title": "BRIEF", "path": "BRIEF.md"}]
f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
