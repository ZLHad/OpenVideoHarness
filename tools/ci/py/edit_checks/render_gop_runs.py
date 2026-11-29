import subprocess, sys
f = sys.argv[1]
durs = {l.strip() for l in subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=duration", "-of", "csv=p=0", f],
                                          capture_output=True, text=True).stdout.split()}
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vf", "scale=1:1:flags=area", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
C = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0)]
want = [c for c, n in zip(C, [6, 1, 2, 7]) for _ in range(n)]
got = [tuple(raw[3 * i:3 * i + 3]) for i in range(len(raw) // 3)]
sys.exit(0 if len(durs) == 1 and len(got) == 16 and all(max(abs(x - y) for x, y in zip(g, w)) <= 40 for g, w in zip(got, want)) else 1)
