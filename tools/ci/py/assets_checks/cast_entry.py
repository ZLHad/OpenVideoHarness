import json, sys
from pathlib import Path
d, p = json.loads(sys.argv[1]), Path(sys.argv[2])
e = d["entries"][0]
c = json.loads((p / "cast/fox/cast.json").read_text(encoding="utf-8"))
ok = (e["id"], e["kind"], e["name"], e["status"]) == ("fox", "character", "小狐狸", "final") and [r["file"] for r in e["refs"]] == ["front.png", "left.png", "sheet.png"]
ok = ok and e["views"] == {"front": "front.png", "left": "left.png"} and c["version"] == 1 and c["refs"][0]["from"] == {"path": "assets/genimg/x/a.png"}
ok = ok and c["refs"][2]["from"] == {"file": "sheet.png"} and (c["refs"][2]["source"], c["refs"][2]["license"]) == ("drawn for the test", "own work")
ok = ok and all(len(r["sha256"]) == 64 for r in c["refs"]) and [x["severity"] for x in d["problems"]] == ["warn"] and "without the back, right views" in d["problems"][0]["message"]
sys.exit(0 if ok else 1)
