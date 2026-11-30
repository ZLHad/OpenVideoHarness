import subprocess, sys
px = subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-vf", "select=eq(n\\,2)", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True).stdout
ramp = [tuple(px[(45 * 160 + x) * 4:(45 * 160 + x) * 4 + 4]) for x in range(39, 45)]   # the trailing edge of frame 2
ok = len(ramp) == 6 and all(abs(p[3] - a) <= 2 and abs(p[0] - 0xdc) <= 3 and abs(p[1] - 0x3c) <= 3 and abs(p[2] - 0x28) <= 3 for p, a in zip(ramp, [64, 64, 128, 128, 192, 192]))
sys.exit(0 if ok else 1)
