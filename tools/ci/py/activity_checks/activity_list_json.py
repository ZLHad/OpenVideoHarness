import json, sys
d = json.loads(sys.argv[1]); f = [json.loads(l) for l in open(sys.argv[2], encoding="utf-8") if l.strip()]
st = [r["state"] for r in d["runs"]]
sys.exit(0 if d["version"] == 1 and st[-2:] == ["ok", "failed"] and d["runs"][-2]["outputs"] == ["out/review/gate-1.html"]
         and [r["event"] for r in f][-3:] == ["start", "note", "end"] else 1)
