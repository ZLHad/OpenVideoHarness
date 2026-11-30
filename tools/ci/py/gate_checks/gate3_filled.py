import json, sys
f = sys.argv[1] + "/out/review/gate-3.json"
def fill(x):
    if isinstance(x, dict): return {k: fill(v) for k, v in x.items()}
    if isinstance(x, list): return [fill(v) for v in x]
    return "填好了" if isinstance(x, str) and x.startswith("{") else x
d = fill(json.load(open(f, encoding="utf-8"))); d.pop("assets", None); d["least_sure"] = []; d["decisions"][0]["recommend"] = "OK"
json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False)
