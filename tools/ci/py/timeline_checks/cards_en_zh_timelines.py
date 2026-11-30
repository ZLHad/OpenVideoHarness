import json, re, sys
d = sys.argv[1]
def seg(i, lang, text, t0, dt):
    ws, t = [], t0
    for w in (re.findall(r"[A-Za-z0-9']+", text) if lang == "en" else [c for c in text if c.strip() and c not in "?!，。"]):
        ws.append({"w": w, "start": round(t, 3), "end": round(t + dt, 3)}); t += dt
    return {"id": i, lang: text, "start": t0, "end": round(t, 3), "words": ws}
en = "The quick brown fox jumps over the lazy dog and keeps on running. Version 3.5 is out! Is it fast? It is"
json.dump({"lang": "en", "duration": 30.0, "segments": [seg("e1", "en", en, 0.0, 0.3)]}, open(f"{d}/ce/audio/timeline.en.json", "w"))
json.dump({"lang": "zh", "duration": 25.0, "segments": [seg("h1", "zh", "真的吗?我不信!你再说一遍", 0.0, 0.25), seg("h2", "zh", "这一句在画面结束以后才开始", 20.0, 0.25)]},
          open(f"{d}/ch/audio/timeline.zh.json", "w"), ensure_ascii=False)
