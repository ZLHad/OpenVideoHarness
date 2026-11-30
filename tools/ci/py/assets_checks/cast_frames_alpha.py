import json, sys
from PIL import Image
d = json.loads(sys.argv[1])
px = Image.open(d["out"]).convert("RGB").getpixel((200, 90))   # the middle of the reference tile
ok = d["video"].startswith("/") and d["project"].startswith("/") and max(px) - min(px) <= 6 and 100 <= px[1] <= 160
sys.exit(0 if ok else f"video {d['video']}, reference tile {px}")
