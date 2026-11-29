import json, sys
a, b = json.loads(sys.argv[1]), json.loads(sys.argv[2])
s = a["shots"]
ok = [x["id"] for x in s] == ["S01", "S02", "S03"] and "inner" not in s[1] and "inner" not in s[2]
ok = ok and [(x["id"], x["start"], x["start_frame"], x["end_frame"]) for x in s[0]["inner"]] == [("S01.A", 0, 0, 12), ("S01.B", 0.4, 12, 31)] and s[0]["inner"][1]["end"] == s[0]["end"]
ok = ok and not any("inner" in x for x in b["shots"]) and any("another edit.json" in m["why"] for m in b["missing"]) and not a["missing"]
sys.exit(0 if ok else 1)
