import re, subprocess, sys
p, W, H = sys.argv[1], 160, 90
md5 = lambda f: [l.split(",")[-1].strip() for l in subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "framemd5", "-"], capture_output=True, text=True).stdout.splitlines() if l and not l.startswith("#")]   # noqa: E731
a, b = md5(p + "/out/edit.mp4"), md5(p + "/out/fresh.mp4")
same = len(a) == 54 and a[15:45] == b   # the footage: exact
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", p + "/out/edit.mp4", "-vf", "select=eq(n\\,15),format=gray", "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True).stdout
sys.exit(0 if same and sum((raw[10 * W + 20 * b + 10] > 128) << b for b in range(8)) == 14 else 1)
