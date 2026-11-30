import json, sys
d = json.load(open(sys.argv[1]))
fr = {e["id"]: e["frames"] for e in d["entries"]}
ok = fr == {"S01": [0, 9], "S02": [9, 24], "S03": [24, 39], "S04": [39, 45], "S05": [45, 54], "S06": [54, 68]}
ok = ok and [r["draw"] for r in d["runs"]] == ["page", "page", "still", "slate", "page", "color"] and d["slates"] == ["S04"]
ok = ok and d["chapters"][1] == {"t": 0.8, "title": "二", "ref": "@|S03"} and d["refs"][0]["kind"] == "timeline" and d["entries"][1]["ref"] == {"end": "@l1>"}
sys.exit(0 if ok else 1)
