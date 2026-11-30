import json, sys
p = sys.argv[1]; tl = json.load(open(p, encoding="utf-8"))
for s in tl["segments"]:
    if s["id"] in ("b1", "b2"):   # a new take: the last two lines 0.4 s later
        s["start"] = round(s["start"] + 0.4, 3); s["end"] = round(s["end"] + 0.4, 3)
        for w in s.get("words", []): w["start"] = round(w["start"] + 0.4, 3); w["end"] = round(w["end"] + 0.4, 3)
tl["duration"] = round(tl["duration"] + 0.4, 3)
json.dump(tl, open(p, "w", encoding="utf-8"), ensure_ascii=False)
