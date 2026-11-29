import json, sys
f, recommend = sys.argv[1:3]
def fill(x):
    if isinstance(x, dict): return {k: fill(v) for k, v in x.items()}
    if isinstance(x, list): return [fill(v) for v in x]
    return "填好了" if isinstance(x, str) and x.startswith("{") else x
d = fill(json.load(open(f, encoding="utf-8"))); d.pop("assets", None)
for x in d.get("decisions", []):
    x["recommend"] = recommend
    for o in x.get("options", []):
        if isinstance(o, dict): o.pop("frame", None)
json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False)
