import json, sys
m, n = json.loads(sys.argv[1])["media"], json.loads(sys.argv[2])["media"]
ok = m == {"film": "out/film.mp4", "version": "v1", "from": "versions", "proxy": "out/proxy/film.mp4", "thumbs": "out/proxy/film.thumbs/thumbs.json", "peaks": "out/proxy/film.peaks.json", "stale": []}
ok = ok and sorted(n["stale"]) == ["peaks", "proxy", "thumbs"]
sys.exit(0 if ok else 1)
