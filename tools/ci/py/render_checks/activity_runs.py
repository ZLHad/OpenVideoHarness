import json, sys
runs = {}
for r in map(json.loads, open(sys.argv[1], encoding="utf-8")):
    runs.setdefault(r["run"], []).append(r)
print(" | ".join(" ".join(r["event"] + (":%s" % r["exit"] if r["event"] == "end" else "") for r in rs) for rs in runs.values()))
render = next(rs for rs in runs.values() if rs[0]["cmd"] == "render")
note = next(r for r in render if r["event"] == "note")
sys.exit(0 if note["outputs"] == ["out/film.mp4", "out/film.mp4.render.json"] and [r["done"] for r in render if r["event"] == "progress"][-1] == 60 else 1)
