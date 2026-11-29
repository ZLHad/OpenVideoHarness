import json, subprocess, sys
d = sys.argv[1]; W, H = 160, 90
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f"{d}/1.mp4", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"], capture_output=True).stdout
n = W * H * 3 // 2
Y = [raw[i * n:i * n + W * H] for i in range(len(raw) // n)]
ok = len(Y) == 12 and min(Y[5]) >= 124 and max(Y[5]) <= 128 and max(Y[6][10 * W:11 * W]) <= 18 and any(38 < v < 213 for v in Y[7][45 * W:46 * W])
mb = json.load(open(f"{d}/1.mp4.render.json")).get("motion_blur") or {}
ok = ok and (mb.get("samples"), mb.get("shutter"), len(mb.get("version") or "")) == (4, 0.5, 64) and "motion_blur" not in json.load(open(f"{d}/3.mp4.render.json"))
sys.exit(0 if ok else 1)
