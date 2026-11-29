import json, os, sys
d, out = sys.argv[1], sys.argv[2]
j = json.loads(out); rec = json.load(open(d + "/out/check/odd.check.json", encoding="utf-8"))
iso = [f for f in j["findings"] if f["kind"] == "check.iso"]
ok = j == rec and j["version"] == 1 and j["exit"] == 1 and j["verdict"] == "fail" and j["video"] == "odd.mp4" and j["record"] == "out/check/odd.check.json"
st = os.stat(d + "/odd.mp4")   # the film's size and mtime_ns as checked: what status and versions compare with the film later
ok = ok and j["size"] == st.st_size and j["mtime_ns"] == st.st_mtime_ns
ok = ok and len(iso) == 1 and iso[0]["severity"] == "fail" and iso[0]["t"] == 1.0 and iso[0]["frame"] == 30 and iso[0]["confirmed"] is False
ok = ok and iso[0]["confirm"]["tool"] == "check.iso" and iso[0]["evidence"]["key"].startswith("pic:") and j["counts"]["fail"] == 1
json.dump({"items": [dict(iso[0]["confirm"], why="the red flash", evidence="STORYBOARD.md S01")]}, open(d + "/confirmed.json", "w"))
print(out[:300]); sys.exit(0 if ok else 1)
