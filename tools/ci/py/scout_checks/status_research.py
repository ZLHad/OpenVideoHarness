import json, sys
r = json.loads(sys.argv[1])["research"]
ok = r["scout"]["file"] == "research/scout.jsonl" and (r["scout"]["records"], r["scout"]["latest"], r["scout"]["films"]) == (1, 1, 1) and r["scout"]["last"]
ok = ok and r["hot"]["days"] == 1 and r["hot"]["first"] == r["hot"]["last"] and r["refs"] == {"file": "research/refs.json", "records": 4, "error": None}
sys.exit(0 if ok else 1)
