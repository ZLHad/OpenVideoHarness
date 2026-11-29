import json, subprocess, sys
d, ref = sys.argv[1], sys.argv[2]
W, H = 160, 90
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f"{d}/film.mp4", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"], capture_output=True).stdout
n = W * H * 3 // 2
Y = [raw[i * n:i * n + W * H] for i in range(len(raw) // n)]
row = lambda k, r: Y[k][r * W:(r + 1) * W]   # noqa: E731
ramp = [x for x, v in enumerate(row(2, 45)) if 38 < v < 213]   # luma between 10 % and 90 % of white
light = sum(min(1, max(0, (v - 16) / 219)) for v in row(2, 45))
ok = len(Y) == 15 and ramp == list(range(36, 48)) + list(range(66, 78)) and abs(light - 30) < 0.6
ok = ok and max(row(5, 10)) <= 18 and max(row(0, 10)) <= 18 and min(Y[6]) >= 124 and max(Y[14]) <= 128
mb = json.load(open(f"{d}/film.mp4.render.json")).get("motion_blur") or {}
ok = ok and (mb.get("samples"), mb.get("shutter"), len(mb.get("version") or "")) == (4, 1, 64) and "motion_blur" not in json.load(open(f"{d}/one.mp4.render.json"))
pk = lambda f: [l.split(",")[-1].strip() for l in subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-map", "0:v:0", "-c", "copy", "-f", "framemd5", "-"],   # noqa: E731
                                                                     capture_output=True, text=True).stdout.splitlines() if l and not l.startswith("#")]
one, whole = pk(f"{d}/one.mp4"), pk(ref)
ok = ok and len(one) == 30 and one == whole[:30]
png = lambda t: subprocess.run(["ffmpeg", "-v", "error", "-i", f"{d}/f/blur-t{t}.png", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout   # noqa: E731
g = png("0000.067")
steps = [v for v in g[45 * W:46 * W] if 0 < v < 255]   # 1/4, 2/4, 3/4 of white (an ffmpeg that truncates the mean: one less)
ok = ok and len(steps) == 12 and all(abs(v - e) <= 1 for v, e in zip(steps, [64, 64, 128, 128, 191, 191, 191, 191, 128, 128, 64, 64]))
cut, end = png("0000.167"), png("0000.467")   # frame 5 (before the cut) on black, frame 14 (the last) grey
ok = ok and len(cut) == W * H and max(cut[10 * W:11 * W]) == 0 and len(end) == W * H and set(end) <= {127, 128, 129}
sys.exit(0 if ok else 1)
