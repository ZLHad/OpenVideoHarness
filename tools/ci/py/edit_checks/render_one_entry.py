import json, re, subprocess, sys
d = sys.argv[1]
md5 = lambda f: [l.split(",")[-1].strip() for l in subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "framemd5", "-"], capture_output=True, text=True).stdout.splitlines() if l and not l.startswith("#")]   # noqa: E731
a, b = md5(d + "/page.mp4"), md5(d + "/edit.mp4")
same = a == b
if not same and len(a) == len(b):   # a browser that rasterises a page differently twice: the same picture is 45 dB or more
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", d + "/page.mp4", "-i", d + "/edit.mp4", "-lavfi", "psnr", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = re.findall(r"min:(inf|[\d.]+)", r)
    same = bool(m) and (m[-1] == "inf" or float(m[-1]) >= 45)
side = json.load(open(d + "/edit.mp4.render.json"))
ok = len(a) == 17 and len(b) == 17 and same and side["kind"] == "edit" and side["page"] == "edit.json" and side["runs"][0]["chunks"][0]["key"]
for f in ("/page.mp4", "/edit.mp4"):   # the last chunk is 2 frames: the frame rate stays whole, a constant-rate decode gives 17 frames
    rate = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=avg_frame_rate", "-of", "csv=p=0", d + f], capture_output=True, text=True).stdout.strip()
    n = len(subprocess.run(["ffmpeg", "-v", "error", "-i", d + f, "-vf", "scale=1:1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout)
    ok = ok and rate == "30/1" and n == 17
sys.exit(0 if ok else 1)
