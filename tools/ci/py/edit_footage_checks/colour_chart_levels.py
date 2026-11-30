import subprocess, sys
box, W = [(i % 3 * 50 + 5, i // 3 * 45 + 7) for i in range(6)], 160
def means(n):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-vf", f"select=eq(n\\,{n})", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                         capture_output=True, check=True).stdout
    return [[sum(raw[(y * W + x) * 3 + c] for y in range(y0 + 6, y0 + 24) for x in range(x0 + 6, x0 + 34)) / 504 for c in range(3)] for x0, y0 in box]
P = [means(1), means(3), means(5)]   # the page, the image, the clip
ok = True
for a, b in ((0, 1), (0, 2), (1, 2)):
    d = [abs(u - v) for pa, pb in zip(P[a], P[b]) for u, v in zip(pa, pb)]
    ok = ok and sum(d) / len(d) <= 1 and max(d) <= 3
sys.exit(0 if ok else 1)
