import json, sys
sys.path.insert(0, "tools/audio"); sys.path.insert(0, "tools")
import edit, time_refs
p = sys.argv[1]
tl = json.load(open(p + "/out/edit.timeline.zh.json"))
lines = [(s["id"], s["start"], s["end"], s["text"]) for s in tl["segments"]]
srt = open(p + "/audio/captions.zh.srt", encoding="utf-8").read()
ev, _, _ = time_refs.load_events(p + "/audio/events.json")
ok = lines == [("l1", 0.05, 0.45, "第一句话"), ("S02_1", 0.641, 1.341, "码头上的人"), ("S02_2", 1.371, 1.491, "船")]
ok = ok and "00:00:00,050 -->" in srt and "00:00:00,641 -->" in srt and "码头上的人" in srt and "来了" not in srt and [round(e["t"], 6) for e in ev] == [0.5, 1.3]
mux = json.load(open(p + "/out/final.mp4.mux.json"))
ok = ok and mux["video"] == "edit.mp4" and mux["render"]["kind"] == "edit" and "as bin/vh mux kept it" in edit.film_facts(p + "/out/final.mp4")["from"]
sys.exit(0 if ok else 1)
