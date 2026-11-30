import json, sys
sys.path.insert(0, "tools")
from assets import ledger
a, b, c, lib = json.loads(sys.argv[1]), json.loads(sys.argv[2]), json.loads(sys.argv[3]), sys.argv[4]
bad = []
got = [(x["ref"][:18], x["class"], x["license"]) for x in a["results"]]
if got[:2] != [("openverse:eab8a6e2", "cc0", "CC0 1.0"), ("openverse:f1dc6045", "cc0", "CC0 1.0")] or a["policy"] != "strict" or not all(x["taken"] for x in a["results"]) \
        or abs(a["results"][0]["duration"] - 3.155) > 1e-6 or "freesound.org" not in a["results"][0]["page"]:
    bad.append(f"strict search: {got}")
nc = [x for x in b["results"] if x["class"] == "cc-by-nc"]
if b["policy"] != "record" or len(nc) != 1 or not nc[0]["taken"] or nc[0]["ref"][:18] != "openverse:e8978d57":
    bad.append(f"record search: {[(x['ref'][:18], x['class']) for x in b['results']]}")
recs = ledger.read_jsonl(f"{lib}/ledger.jsonl")
if len(recs) != 2 or any(ledger.validate(r) for r in recs) or {r["license"]["class"] for r in recs} != {"cc0"} or not all(r["sound"]["duration"] for r in recs) \
        or "doors" not in recs[0]["tags"]:
    bad.append(f"sound add: {[(r['id'], r['path'], ledger.validate(r)) for r in recs]}")
if [x["ref"] for x in c["results"]] != ["lib:kenney-wood_door_close", "lib:kenney-metal_door_slam"]:
    bad.append(f"library search: {[(x['ref'], x['score']) for x in c['results']]}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
