import json, sys
a, c, first, without = (json.loads(x) for x in sys.argv[1:5])
ok = a["seed"] == "roul" and [p["pool"] for p in a["picks"]] == ["styles", "sequences", "levers"] and all(p["name"] and p["path"] for p in a["picks"])
ok = ok and "styles/risograph" in a["left_out"] and all(p["id"] != "risograph" for p in a["picks"])
ok = ok and c["reroll"] == 1 and c["picks"][0]["id"] != first["picks"][0]["id"]
ok = ok and without["picks"][0]["id"] not in (c["picks"][0]["id"], "risograph")
sys.exit(0 if ok else 1)
