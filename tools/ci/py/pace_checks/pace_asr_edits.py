import json, subprocess, sys
t = sys.argv[1]; F = "audio/timeline.zh.json"
def edit(v, fn):
    tl = json.load(open(f"{t}/{v}/{F}", encoding="utf-8")); fn(tl["segments"]); json.dump(tl, open(f"{t}/{v}/{F}", "w", encoding="utf-8"), ensure_ascii=False)
def late(segs):
    for s in segs:
        if s.get("words"):
            s["start"] = s["words"][0]["start"] = round(min(s["start"] + 0.2, s["words"][0]["end"]), 3)
            s["end"] = s["words"][-1]["end"] = round(max(s["end"] - 0.3, s["words"][-1]["start"]), 3)
def inside(segs):
    p, q = segs[1], segs[2]                           # a2 | b1
    p["end"] = p["words"][-1]["end"] = q["start"] = q["words"][0]["start"] = round(p["end"] - 0.1, 3)
edit("f", late); edit("m", inside)
b4 = json.load(open(f"{t}/s/{F}", encoding="utf-8"))["segments"][-1]["start"]
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{t}/orig/voiceover.zh.wav", "-t", f"{b4 - 0.05:.3f}", f"{t}/s/audio/voiceover.zh.wav"], check=True)
