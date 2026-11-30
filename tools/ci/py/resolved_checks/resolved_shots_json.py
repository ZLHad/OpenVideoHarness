import json, sys
a, b = json.loads(sys.argv[1]), json.loads(sys.argv[2])
ok = a["fps"] == 25 and a["fps_from"] == "BRIEF.md" and a["shots_from"] == "shots.json" and [x["start_frame"] for x in a["shots"]] == [0, 63] and a["shots"][1]["end_frame"] == 100 and a["frames"] == 100 and a["duration"] == 4 and a["duration_from"] == "the last end"
ok = ok and a["narration"][0]["text"] == "one" and a["sources"]["narration"]["path"] == "audio/timeline.en.json" and b["narration"] == [] and {m["part"] for m in a["missing"]} == {"captions", "beats"} and {m["part"] for m in b["missing"]} == {"narration", "captions", "beats"}
sys.exit(0 if ok else 1)
