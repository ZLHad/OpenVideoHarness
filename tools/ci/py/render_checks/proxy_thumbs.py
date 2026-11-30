import json, re, subprocess, sys
x, refreshed, e = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
def run(*a): return subprocess.run(a, capture_output=True, text=True)
keys = [i for i, l in enumerate(run("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=flags", "-of", "csv=p=0", refreshed).stdout.split()) if "K" in l]
st = run("ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,nb_frames,has_b_frames", "-of", "json", refreshed).stdout
st = {s["codec_type"]: s for s in json.loads(st)["streams"]}
m = re.findall(r"average:(inf|[\d.]+)", run("ffmpeg", "-v", "info", "-i", refreshed, "-i", x + "/out/proxy/final.mp4", "-lavfi", "psnr", "-f", "null", "-").stderr)
rec = json.load(open(x + "/out/proxy/final.mp4.json"))
ok = keys == list(range(0, 90, 6)) and st["video"]["nb_frames"] == "90" and (st["video"]["width"], st["video"]["height"]) == (160, 90) and "audio" in st
ok = ok and m and (m[-1] == "inf" or float(m[-1]) >= 50) and rec["made"] == "full" and rec["source_version"] == "v4"
ok = ok and e["made"] == "refreshed" and e["taken"] == {"tiles": 3, "shots": 1} and e["from"] == "proxy" and [s["id"] for s in e["shots"]] == ["S01", "S02", "S03"]
ok = ok and e["tiles"][3] == {"i": 3, "t": 1.5, "frame": 45, "sheet": 0, "x": 240, "y": 0} and e["sheets"][0]["size"] == [480, 46]
sys.exit(0 if ok else 1)
