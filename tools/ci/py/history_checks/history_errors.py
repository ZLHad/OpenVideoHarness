import json, os, sys
a, t, p = sys.argv[1:]
codes = [json.load(open(f"{t}/o{i}"))["error"]["code"] for i in range(1, 6)]
ok = codes == ["not_found", "not_found", "usage", "not_found", "no_project"] and len(json.loads(a)["snapshots"]) >= 4 and not os.path.exists(f"{t}/x")
sys.exit(0 if ok else 1)
