import json, sys
sys.path.insert(0, "tools")
import review
d = json.load(open(sys.argv[1], encoding="utf-8"))
sys.exit(0 if d["version"] == 1 and review.placeholders(d) and d["decisions"][0]["id"] == "concept" and len(d["decisions"][0]["options"]) == 2
         and all(review.placeholders(o.get("frame")) for o in d["decisions"][0]["options"]) and "assets" not in d
         and not any("titles" in o or "cover" in o for o in d["decisions"][0]["options"]) else 1)
