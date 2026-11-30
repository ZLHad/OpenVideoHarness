import json, subprocess, sys
sys.path.insert(0, "tools")
from assets import ledger
fp, bad = sys.argv[1], []
def luma(f, n=0):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vf", f"select='eq(n\\,{n})',format=gray", "-frames:v", "1", "-f", "rawvideo", "-"], capture_output=True).stdout
    return sum(raw) / max(1, len(raw))
pad = json.load(open(f"{fp}/assets/footage/cam-pad/clip.json", encoding="utf-8"))
if (pad["rate"], pad["gop"], pad["file"], pad["from"]["file"], pad["color"]) != ("30000/1001", 29, "clip.mp4", "orig.mkv", ["tv", "bt709", "bt709", "bt709"]) \
        or pad["from"]["range"][0] != 2.002 or not pad["frames"] or pad["audio"]["rate"] != 48000 or pad["source"]["ref"] != "nasa:KSC-04012026-C4829":
    bad.append(f"cam-pad's clip.json: {pad}")
first = luma(f"{fp}/assets/footage/cam-pad/clip.mp4")
if abs(first - 120) > 3:   # source frame 60 (2.002 s, the keyframe): luma 2·60
    bad.append(f"cam-pad's first frame is not the keyframe's: luma {first:.1f}, 120 wanted")
crs = json.load(open(f"{fp}/assets/footage/cam-crs/clip.json", encoding="utf-8"))
if crs["rate"] != "25" or crs["frames"] != 150 or crs["audio"] is not None or not any("BT.601" in x for x in crs["assumed"]) or crs["from"]["range"] is not None:
    bad.append(f"cam-crs's clip.json: {crs}")
st = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", f"{fp}/assets/footage/cam-crs/clip.mp4"], capture_output=True, text=True).stdout)
v = st["streams"][0]
if (v["codec_name"], v.get("profile"), v["pix_fmt"], v.get("color_transfer"), v.get("color_primaries"), float(v["start_time"])) != ("h264", "High", "yuv420p", "bt709", "bt709", 0.0):
    bad.append(f"cam-crs's clip.mp4: {v['codec_name']} {v.get('profile')} {v['pix_fmt']} {v.get('color_transfer')} {v.get('start_time')}")
d = json.load(open(f"{fp}/assets/ledger.json", encoding="utf-8"))
R = {r["id"]: r for r in d["assets"]}
if sorted(R) != ["cam-crs", "cam-pad"] or any(ledger.validate(r) for r in R.values()):
    bad.append(f"the ledger: {sorted(R)} {[ledger.validate(r) for r in R.values()]}")
else:
    p, c = R["cam-pad"], R["cam-crs"]
    if (p["path"], p["kind"], p["license"]["class"], p["source"]["provider"], p["source"]["range"], c["license"]["class"], c["source"]["author"]) \
            != ("assets/footage/cam-pad/", "video", "pd", "nasa", pad["from"]["range"], "cc-by", "The Eloquent Peasant") or "insignia" not in p.get("note", ""):
        bad.append(f"the records: {p} {c}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
