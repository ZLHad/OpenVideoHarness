import json, os, sys
p = sys.argv[1]
r = {x["id"]: x for x in json.load(open(f"{p}/assets/ledger.json", encoding="utf-8"))["assets"]}["tile"]
spend = [json.loads(x) for x in open(f"{p}/assets/spend.jsonl", encoding="utf-8")] if os.path.exists(f"{p}/assets/spend.jsonl") else []
sys.exit(0 if "image_gen via codex (codex-cli 0.0.0-test)" in r["model"] and "cost" not in r and r["aigc"] and not any(x.get("asset") == "tile" for x in spend) else 1)
