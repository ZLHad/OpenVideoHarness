import json, os, sys
a, b, p = json.loads(sys.argv[1]), json.loads(sys.argv[2]), sys.argv[3]
ok = a["version"] == 1 and a["bins"] == 4 and len(a["peaks"]) == 4 and a["state"] == "made" and b["state"] == "up to date" and a["peaks"] == b["peaks"] and a["source"] == "audio/mix.wav"
quiet, loud = a["peaks"][:2], a["peaks"][2:]
ok = ok and all(abs(lo) < 0.02 and abs(hi) < 0.02 for lo, hi in quiet) and all(-1 <= lo < -0.5 and 0.5 < hi <= 1 for lo, hi in loud) and abs(a["duration"] - 2) < 0.01
f = f"{p}/out/proxy/audio-mix.peaks-4.json"
s = os.stat(f"{p}/audio/mix.wav")
ok = ok and os.path.isfile(f) and json.load(open(f))["source_ident"]["size"] == s.st_size
sys.exit(0 if ok else 1)
