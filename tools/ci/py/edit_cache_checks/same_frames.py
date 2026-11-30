import re, subprocess, sys
md5 = lambda f: [l.split(",")[-1].strip() for l in subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "framemd5", "-"], capture_output=True, text=True).stdout.splitlines() if l and not l.startswith("#")]   # noqa: E731
a, b = md5(sys.argv[1]), md5(sys.argv[2])
ok = a == b and len(a) > 0
if not ok and len(a) == len(b) > 0:   # a browser that rasterises a page differently twice: the same picture is 45 dB or more
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", sys.argv[1], "-i", sys.argv[2], "-lavfi", "psnr", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = re.findall(r"min:(inf|[\d.]+)", r)
    ok = bool(m) and (m[-1] == "inf" or float(m[-1]) >= 45)
sys.exit(0 if ok else 1)
