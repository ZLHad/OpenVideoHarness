import json, sys
q = sys.argv[1]
f = f"{q}/assets/ledger.json"
d = json.load(open(f, encoding="utf-8"))
d["assets"][0]["license"]["class"] = 5                                  # grey-square: a class that is not a string
d["assets"].append("not a record")
d["assets"].append(dict(d["assets"][4], id="loop-cut", path="assets/music/loop-cut.wav", license={"class": "own", "by": "given"}, derived_from="loop"))
d["assets"][2]["derived_from"] = "nothing-by-this-id"                    # hero: made from a record that is not there
json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False)
