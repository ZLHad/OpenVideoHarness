import json, sys; f = sys.argv[1]; d = json.load(open(f)); E = d["tracks"][0]["entries"]
d["tracks"][0]["entries"] = [{"id": "S01", "src": "title", "dur": 0.2}, {**{k: E[2][k] for k in ("src", "fit", "move")}, "id": "S02", "dur": 0.2}]
d.pop("chapters", None); json.dump(d, open(f, "w"), ensure_ascii=False)
