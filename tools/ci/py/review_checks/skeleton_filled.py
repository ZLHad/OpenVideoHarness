import json, sys
f = sys.argv[1]
d = json.load(open(f, encoding="utf-8"))
def fill(x):
    if isinstance(x, dict): return {k: fill(v) for k, v in x.items()}
    if isinstance(x, list): return [fill(v) for v in x]
    return "填好了" if isinstance(x, str) and x.startswith("{") else x
d = fill(d); d.pop("assets", None); d["decisions"][0]["recommend"] = "A"
for o in d["decisions"][0]["options"]: o.pop("frame", None)   # a card's frame is a path: filled with words, it would be a missing file
json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False)
