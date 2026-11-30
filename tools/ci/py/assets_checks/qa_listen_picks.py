import json, sys
p, j = sys.argv[1], json.loads(sys.argv[2])
pts = {x["why"]: x for x in j["points"]}
g = json.load(open(f"{p}/out/review/gate-3.json"))
ok = (len(j["points"]) == 5 and pts["weakest-line"]["detail"]["line"] == "l2" and abs(pts["loudest-hit"]["t"] - 14.7) < 0.3 and "aac-risk" in pts["loudest-hit"]["note"]
      and abs(pts["biggest-turn"]["t"] - 10.0) < 0.01 and abs(pts["ending"]["t"] - 17.0) < 0.01
      and [x["t"] for x in g["listen"]] == [x["t"] for x in j["points"]] and g["assets"][0]["path"] == "audio/mix.wav"
      and [a["path"] for a in g["assets"][1:]] == [x["file"] for x in j["points"]] and all(x["file"].startswith("out/listen/") for x in j["points"]))
sys.exit(0 if ok else 1)
