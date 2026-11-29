import json, sys
p = sys.argv[1]; d = json.load(open(p, encoding="utf-8"))
next(x for x in d["slots"] if x["name"] == "slices")["default"] = 12
json.dump(d, open(p, "w", encoding="utf-8"))
