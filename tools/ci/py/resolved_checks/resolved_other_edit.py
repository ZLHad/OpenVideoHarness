import json, sys
d = json.loads(sys.argv[1])
sys.exit(0 if d["shots"] == [] and d["missing"][0]["part"] == "shots" and "does not resolve" in d["missing"][0]["why"] and len(d["narration"]) == 2 and d["fps_from"] in ("BRIEF.md", "the default") else 1)
