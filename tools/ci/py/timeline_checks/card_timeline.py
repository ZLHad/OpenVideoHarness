import json, sys
def line(i, t0, text):
    cs = [c for c in text if c not in "，。"]; ws, t = [], t0
    for c in cs: ws.append({"w": c, "start": round(t, 3), "end": round(t + 0.2, 3)}); t += 0.2
    return {"id": i, "zh": text, "start": t0, "end": round(t, 3), "words": ws}
segs = [line("c1", 0.0, "今天我们一起来看看这台机器到底是怎么工作的"), line("c2", 6.0, "说到第一张，卡片落下。说到第二张，第二张跟上。")]
json.dump({"lang": "zh", "duration": 12.0, "segments": segs}, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False)
