import hashlib, json, sys
p = sys.argv[1]; f = "compositions/components/grain-test.html"
r = next(x for x in json.load(open(f"{p}/assets/ledger.json", encoding="utf-8"))["assets"] if x["path"] == f)
sys.exit(0 if r["sha256"] == hashlib.sha256(open(f"{p}/{f}", "rb").read()).hexdigest() else 1)
