import json, sys
r = json.load(open(sys.argv[1] + "/out/check/film.check.json"))
f = [x for x in r["findings"] if x["kind"] == "check.captions"]
print(len(f), f[0]["severity"] if f else "", any(x.get("run") == "bin/vh captions" for x in f[0]["remedies"]) if f else "", [s["check"] for s in r["skipped"] if s["check"] == "captions"])
