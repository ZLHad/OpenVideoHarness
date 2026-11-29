import json, sys
a, b = json.loads(sys.argv[1]), json.loads(sys.argv[2])
why = {m["part"]: m["why"] for m in a["missing"]}
ok = a["shots"] == [] and "browser" in why["shots"] and "example" in why["narration"] and "narration" not in a["sources"] and a["fps"] == 30 and a["fps_from"] == "the default"
ok = ok and b["shots_from"] == "out/film.mp4.render.json" and [(x["id"], x["start"], x["start_frame"], x["end_frame"]) for x in b["shots"]] == [("P1", 0, 0, 30), ("P2", 1, 30, 60)] and b["frames"] == 60 and b["duration"] == 2 and b["sources"]["shots"]["path"] == "out/film.mp4.render.json"
sys.exit(0 if ok else 1)
