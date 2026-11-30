import json, sys
r = {x["id"]: x for x in json.load(open(f"{sys.argv[1]}/assets/ledger.json", encoding="utf-8"))["assets"]}["fox-made"]
sys.exit(0 if [x["path"] for x in r["inputs"]] == ["cast/fox/front.png", "cast/fox/left.png", "cast/fox/sheet.png", "cast/fox/left.png"] and all(len(x["sha256"]) == 64 for x in r["inputs"]) else 1)
