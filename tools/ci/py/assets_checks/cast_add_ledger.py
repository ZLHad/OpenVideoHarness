import json, sys
c = json.load(open(f"{sys.argv[1]}/cast/lake/cast.json", encoding="utf-8"))
ok = c["kind"] == "set" and c["views"] == {"front": "front-2.png"} and [(r["file"], r.get("view")) for r in c["refs"]] == [("front.png", None), ("front-2.png", "front"), ("dot.png", None)]
ok = ok and c["refs"][0]["from"].get("asset") and "asset" not in c["refs"][1]["from"]
sys.exit(0 if ok else 1)
