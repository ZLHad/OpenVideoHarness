import json, sys
d = json.load(open(sys.argv[1] + "/edit.json")); r = json.load(open(sys.argv[1] + "/out/edit.resolved.json"))
E = d["tracks"][0]["entries"]
ok = d["fps"] == 25 and d["size"] == [1280, 720] and [e["src"] for e in E] == [None, None] and "start" not in E[1] and E[1]["unsure"] == "?"
ok = ok and r["frames"] == 100 and r["slates"] == ["S01", "S02"] and r["entries"][1]["frames"] == [38, 100]
sys.exit(0 if ok else 1)
