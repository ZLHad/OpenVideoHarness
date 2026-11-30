import hashlib, json, sys
e = sys.argv[1]
side = json.load(open(f"{e}/out/film.mp4.render.json", encoding="utf-8"))
now = hashlib.sha256(open(f"{e}/assets/img/grey-square.png", "rb").read()).hexdigest()
sys.exit(0 if len(side.get("files", {})) == 4 and side["files"]["assets/img/grey-square.png"] == now and side.get("patches") else 1)
