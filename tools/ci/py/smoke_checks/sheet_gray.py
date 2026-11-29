import sys
from PIL import Image
g, g2, c = (Image.open(f).convert("RGB") for f in sys.argv[1:4])
sq, gr = g.getpixel((210, 135)), g.getpixel((40, 240))   # the first tile (480 px wide, 1.5x the clip): the square, the ground
ok = sq[0] == sq[1] == sq[2] and gr[0] == gr[1] == gr[2] and abs(sq[0] - gr[0]) > 15 and list(g.getdata()) == list(g2.getdata())
cs = c.getpixel((210, 135))
ok = ok and cs[0] > cs[1] + 60   # the colour sheet: still red
sys.exit(0 if ok else f"gray {sq} {gr}, colour {cs}")
