import json, sys
from PIL import Image
d = json.loads(sys.argv[1])
im = Image.open(d["out"]).convert("RGB")
ok = [r["label"] for r in d["refs"]] == ["hero · front"] and len(d["times"]) == 8 and abs(d["times"][0] - 0.25) < 1e-6 and abs(d["times"][-1] - 3.75) < 1e-6
ok = ok and "/out/check/cast-film-" in d["out"] and im.size[0] == 1600   # 4 columns of 400 px
r, b = im.getpixel((200, 90)), im.getpixel((200, im.size[1] - 40))   # the reference on top (red), a frame at the bottom (blue)
ok = ok and r[0] > r[2] + 60 and b[2] > b[0] + 60
sys.exit(0 if ok else f"{d['refs']} {d['times']} {im.size} top {r} bottom {b}")
