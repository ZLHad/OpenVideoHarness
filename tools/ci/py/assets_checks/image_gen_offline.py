import json, sys
sys.path.insert(0, "tools")
from assets import budget, ledger
p, bad = sys.argv[1], []
R = {x["id"]: x for x in json.load(open(f"{p}/assets/ledger.json", encoding="utf-8"))["assets"]}
r = R.get("sq") or {}
if ledger.validate(r) or (r.get("aigc"), r.get("model"), r.get("seed"), r.get("cost"), r["license"]["class"], r["source"]["origin"], r.get("prompt_file")) \
        != (True, "gemini/gemini-nano-banana-2.1", 7, None, "generated", "generated", "assets/genimg/sq/prompt.txt") or "a call: $0.0355" not in r.get("offline", ""):
    bad.append(f"the record: {r}")
spend = open(f"{p}/assets/spend.jsonl", encoding="utf-8").read() if __import__("os").path.exists(f"{p}/assets/spend.jsonl") else ""
if spend.strip() or budget.spent(p).get("USD", 0):   # a replay holds and spends nothing
    bad.append(f"the spend of a replay: {spend}")
req = json.load(open(f"{p}/assets/genimg/sq/request.json", encoding="utf-8"))
if req["model"] != "gemini-nano-banana-2.1" or req["response_format"] != {"type": "image", "mime_type": "image/jpeg", "aspect_ratio": "16:9", "image_size": "1K"} \
        or req["generation_config"] != {"seed": 7, "thinking_level": "minimal"} or req["store"] is not False:
    bad.append(f"request.json: {req}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
