import json, sys
d = json.loads(sys.argv[1])
ok = d["version"] == 1 and d["stage"] == "4" and d["artifacts"] and all("4" in e["stages"] for e in d["artifacts"]) and any(e["id"] == "timeline" and e["also"] == ["audio/timeline.json"] and "wins" in e["note"] for e in d["artifacts"])
sys.exit(0 if ok else 1)
