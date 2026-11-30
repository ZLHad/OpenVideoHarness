import json, subprocess, sys
p, W, H = sys.argv[1], 160, 90
def frames(f):
    dec = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vf", "format=gray", "-f", "rawvideo", "-"], capture_output=True)
    return [dec.stdout[i * W * H:(i + 1) * W * H] for i in range(len(dec.stdout) // (W * H))], dec.stderr.strip()
code = lambda x: sum((x[10 * W + 20 * b + 10] > 128) << b for b in range(8))   # noqa: E731
f, err = frames(p + "/out/edit.mp4")
g, err2 = frames(p + "/out/png.mp4")
side = json.load(open(p + "/out/edit.mp4.render.json"))
ok = len(f) == 54 and [code(x) for x in f[15:45]] == [11 + m * 800 // 1001 for m in range(30)] and err == b"" and len(g) == 12 and err2 == b""
ok = ok and [code(x) for x in g[6:12]] == [11 + m * 800 // 1001 for m in range(6)]
ok = ok and side["inputs"] == {"page": "jpeg q95", "clip": "rgb24"} and [r["draw"] for r in side["runs"]] == ["page", "clip", "color"]
sys.exit(0 if ok else 1)
