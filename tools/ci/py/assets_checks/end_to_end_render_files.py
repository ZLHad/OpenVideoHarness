import json, sys
e, c, st = sys.argv[1], json.loads(sys.argv[2]), json.loads(sys.argv[3])
side = json.load(open(f"{e}/out/film.mp4.render.json", encoding="utf-8"))
f = {(x["kind"], x["severity"], x["id"] or x["path"]) for x in c["findings"]}
mix = [x for x in c["findings"] if x["kind"] == "mix"]
a = st["assets"]
ok = (sorted(side["files"]) == ["assets/genimg/hero/image.png", "assets/img/grey-square.png", "assets/img/stray.png", "index.html"]
      and all(len(h) == 64 for h in side["files"].values())
      and f == {("unregistered", "fail", "assets/img/stray.png"), ("unused", "warn", "frames"), ("unused", "warn", "gc-0001"), ("license", "warn", "loop"), ("mix", "info", None)}
      and mix and mix[0]["paths"] == ["audio/voiceover.zh.wav"] and c["uses"]["films"][0]["files"] == 4 and c["uses"]["mixes"] == ["audio/mix.wav"]
      and not any(k.startswith("/") for k in side["files"])
      and {k: a[k] for k in ("records", "uncleared", "unregistered", "aigc", "films_known", "policy")}
      == {"records": 6, "uncleared": 1, "unregistered": 1, "aigc": 2, "films_known": 1, "policy": "record"}
      and a["budget"]["spent"] == {"USD": 0.54} and a["budget"]["limit"] == {"USD": 1.0} and a["budget"]["left"] == {"USD": 0.46})
if not ok:
    print(sorted(side["files"]), f, mix, c["uses"], a)
sys.exit(0 if ok else 1)
