import json, os, subprocess, sys
f = sys.argv[1]
st = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-of", "json", f], capture_output=True, text=True).stdout)["streams"]
v = next(s for s in st if s["codec_type"] == "video")
keys = [l.split(",")[0] for l in subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0", f],
                                                capture_output=True, text=True).stdout.split() if "K" in l.split(",")[1]]
ok = os.path.getsize(f) <= 500_000 and (v["pix_fmt"], v["color_range"], v["color_space"], v["color_transfer"], v["color_primaries"]) == ("yuv420p", "tv", "bt709", "bt709", "bt709")
ok = ok and [s["codec_type"] for s in st] == ["video", "audio", "subtitle"] and [round(float(k), 3) for k in keys] == [0.0]
sys.path.insert(0, "tools")
import schemalite
rec = json.load(open(f + ".deliver.json"))
ok = ok and rec["version"] == 1 and not schemalite.problems(schemalite.load("tools/schemas/deliver.schema.json"), rec)
sys.exit(0 if ok else 1)
