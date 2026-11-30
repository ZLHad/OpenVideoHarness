import json, sys
e, a, x = sys.argv[1], json.loads(sys.argv[2]), json.loads(sys.argv[3])
side = json.load(open(f"{e}/out/new.mp4.render.json", encoding="utf-8"))
ok = ([f["film"] for f in a["uses"]["films"]] == ["out/new.mp4"] and a["uses"]["older"] == ["out/film.mp4"]
      and "files" not in side and side.get("patches") and x["uses"]["unknown"] == ["out/new.mp4"] and [f["film"] for f in x["uses"]["films"]] == ["out/film.mp4"])
sys.exit(0 if ok else 1)
