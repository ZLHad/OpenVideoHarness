import json, sys
p, check = sys.argv[1], json.loads(sys.argv[2])
d = json.load(open(f"{p}/assets/ledger.json", encoding="utf-8"))
R = {r["id"]: r for r in d["assets"]}
ev = [f"{e['event']}:{e['id']}" for e in d["events"]][5:]
new = R["new"]
pay = [json.loads(x) for x in open(f"{p}/assets/spend.jsonl", encoding="utf-8")]
fs = {(f["kind"], f["id"]) for f in check["findings"] if f["severity"] == "fail"}
ok = (ev == ["add:new", "update:new", "remove:loop", "remove:gc-0001"]
      and new["license"] == {"name": "CC BY-SA 4.0", "class": "own", "by": "given"} and new["source"]["author"] == "Someone"
      and new["cost"] == {"amount": 0.25, "currency": "USD"} and "updated_at" in new
      and R["loop"]["removed"]["why"] == "a CC0 loop instead" and R["gc-0001"].get("legacy") == "genclip-ledger" and "removed" in R["gc-0001"]
      and [x["amount"] for x in pay] == [0.04, 0.25] and pay[1]["asset"] == "new"
      and fs == {("sha256", "knock"), ("sha256", "frames")} and check["verdict"] == "fail" and check["records"] == 5)
if not ok:
    print(f"{ev} {new} {pay} {fs} {check['records']}")
sys.exit(0 if ok else 1)
