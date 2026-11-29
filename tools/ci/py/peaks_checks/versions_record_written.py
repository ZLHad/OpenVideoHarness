import json, os, sys
p = sys.argv[1]; f = p + "/out/film.mp4"; s = os.stat(f)
os.makedirs(p + "/out/versions", exist_ok=True)
json.dump({"version": 1, "next": 2, "versions": [{"id": "v1", "n": 1, "t": s.st_mtime, "at": "2026-11-06T10:00:00+0800", "film": "out/film.mp4", "file": "out/film.mp4", "made_by": "render", "size": s.st_size, "mtime": s.st_mtime}], "events": []}, open(p + "/out/versions/versions.json", "w"))
