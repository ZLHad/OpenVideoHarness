import json, sys
rec = json.loads(sys.argv[1])
sys.exit(0 if rec["count"] == 1 and rec["projects"][0]["name"] == "p2" and rec["projects"][0]["film"]["path"] == "out/final.mp4" and [r["from"] for r in rec["roots"]] == ["OVH_PROJECTS", "repo", "--root"] else 1)
