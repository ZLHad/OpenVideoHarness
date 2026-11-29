import json, subprocess, sys
s = sys.argv[1]
L = json.loads(subprocess.run([sys.executable, "tools/versions.py", s, "--json"], capture_output=True, text=True).stdout)
by = {x["film"]: x for x in L["versions"]}
side = json.load(open(s + "/out/film.mp4.render.json"))
ok = side["shots"][2] == {"id": "S03", "start": 2.2, "end": 3, "transition": 0.3} and side["chapters"][1] == {"t": 1.4, "title": "two", "id": "ch-two"}
ok = ok and by["out/shot.mp4"]["changed"]["shots"] == ["S02", "S03"] and by["out/shot.mp4"]["changed"]["asked"]["shots"] == ["S02"] and by["out/shot.mp4"]["from"] == by["out/film.mp4"]["id"]
ok = ok and by["out/x.mp4"]["changed"]["shots"] == ["X1"] and "out/own.mp4" not in by
sys.exit(0 if ok else 1)
