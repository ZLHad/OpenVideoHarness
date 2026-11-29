import json, sys
texts = json.load(open(sys.argv[1], encoding="utf-8"))
span = lambda s: [(x["start"], x["end"]) for x in texts if x["text"] == s]
r = next(r for r in json.load(open(sys.argv[2], encoding="utf-8"))["reads"] if r["text"] == "跨镜头的字卡")
ts = [q["t"] for q in r["samples"] if q["found"]]
sys.exit(0 if span("跨镜头的字卡") == [(4.4, 8.6)] and span("说到哪张，哪张落下") == [(7.138, 12.283)]
         and len(ts) == len(r["samples"]) and min(ts) < 6.638 < max(ts) else 1)
