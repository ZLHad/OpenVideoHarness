import json, sys
recs = [json.loads(x) for x in open(sys.argv[1], encoding="utf-8")]
notes = [r for r in recs if r["event"] == "note" and r.get("level") == "error"]
print("; ".join(f"{r['cmd']}/{r['code']}" for r in notes))
