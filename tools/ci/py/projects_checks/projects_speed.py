import json, sys
rec = json.loads(sys.argv[1])
print(f"{rec['count']} projects in {rec['seconds']} s")
sys.exit(0 if rec["count"] == 30 and rec["seconds"] < 15 else 1)
