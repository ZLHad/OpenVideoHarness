import json, os, subprocess, sys
v, c = sys.argv[1], json.loads(sys.argv[2])
L = json.loads(subprocess.run([sys.executable, "tools/versions.py", v, "--json"], capture_output=True, text=True).stdout)
by = {x["id"]: x for x in L["versions"]}
ch = by["v3"]["changed"]
side = json.load(open(v + "/out/versions/v3/film.mp4.render.json"))
ok = [x["state"] for x in L["versions"]] == ["kept", "current", "kept"] and L["current"] == {"out/film.mp4": "v2"} and by["v2"]["note"] == "second take"
ok = ok and by["v3"]["from"] == "v2" and by["v3"]["made_by"] == "patch" and ch["frames"] == [[42, 50]] and ch["drawn"] == [[30, 59]] and by["v1"]["changed"] == {"whole": True}
ok = ok and side["page"] == "../../../index.html" and os.path.isfile(os.path.join(v, "out/versions/v3", side["page"]))   # a kept sidecar still finds its page
ok = ok and c["a"]["frame"] == 45 and c["b"]["frame"] == 45 and isinstance(c["psnr"], float) and c["psnr"] < 30 and os.path.isfile(os.path.join(v, c["image"]))
sys.exit(0 if ok else 1)
