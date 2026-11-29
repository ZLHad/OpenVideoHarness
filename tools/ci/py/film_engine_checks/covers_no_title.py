import re, struct, subprocess, sys
def psnr(y, h):   # the two covers on rows y..y+h (two pages, so the same picture to within rasterising, not always byte for byte)
    f = f"[0:v]crop=iw:{h}:0:{y}[a];[1:v]crop=iw:{h}:0:{y}[b];[a][b]psnr"
    r = subprocess.run(["ffmpeg", "-nostdin", "-i", sys.argv[1], "-i", sys.argv[2], "-filter_complex", f, "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"average:(inf|[0-9.]+)", r.stderr)
    return None if r.returncode or not m else float(m.group(1))   # a failed or unread comparison is no comparison
hs = [struct.unpack(">I", open(p, "rb").read()[20:24])[0] for p in sys.argv[1:3]]
top, band = psnr(0, 700), psnr(880, 120)
sys.exit(0 if hs == [1080, 1080] and top is not None and band is not None and top >= 40 and band < 30 else 1)
