import glob, sys
from PIL import Image
e = []
for f in sorted(glob.glob(sys.argv[1] + "/spill-t*.png")):
    k = round(float(f.rsplit("-t", 1)[1][:-4]) * 30); x = 200 + 3 * k
    im = Image.open(f).convert("L"); px = im.load(); bg = px[30, 30]
    e.append(sum(max(0, px[i, j] - bg) for i in range(x - 40, x + 42) for j in range(140, 222) if not (x - 4 <= i <= x + 6 and 176 <= j <= 186)))
spread = (max(e) - min(e)) / (sum(e) / len(e)) if e and min(e) > 0 else 9
print(f"{len(e)} frames, glow {[round(v) for v in e]}, spread {spread:.0%}")
sys.exit(0 if len(e) == 6 and spread < 0.2 else 1)
