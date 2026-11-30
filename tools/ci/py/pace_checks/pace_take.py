import json, math, struct, sys, wave
from pathlib import Path
a = Path(sys.argv[1]); a.mkdir(parents=True); SR = 22050
lines = [("a1", "一二三四五六七八，", 4.0, None, 0.05), ("a2", "九十百千万亿兆京。", 7.0, None, 1.6),    # id, text, per second,
         ("b1", "甲乙丙丁戊己庚辛壬癸。", 5.5, (5, 0.7), 0.4), ("b2", "好。", 3.0, None, 0.3),         # (after unit k, pause),
         ("b3", "子丑寅卯辰巳午未。", 5.0, (4, 0.6), 0.5), ("b4", "东南西北中发白。", 5.6, None, 0.0)]   # gap after the line
(a / "script.txt").write_text("@a1 一二三四五六七八，\n@a2 九十百千万亿兆京。\n\n@b1 甲乙丙丁戊己庚辛壬癸。\n@b2 好。\n"
                              "@b3 子丑寅卯<long pause>辰巳午未。\n@b3x ……\n@b4 东南西北中发白。\n", encoding="utf-8")
x, segs = [0.0] * int(0.4 * SR), []
for k, (sid, text, rate, pause, gap) in enumerate(lines):
    chars = [c for c in text if c not in "，。"]; burst = 0.75 / rate; words = []
    for j, c in enumerate(chars):
        t0, n, f0 = len(x) / SR, int(burst * SR), 140 + 15 * ((j * 7 + k * 3) % 5)
        x += [0.25 * math.sin(math.pi * i / n) ** 0.5 * (math.sin(2 * math.pi * f0 * i / SR) + 0.5 * math.sin(4 * math.pi * f0 * i / SR)) for i in range(n)]
        words.append({"w": c + (text[-1] if j == len(chars) - 1 else ""), "start": round(t0, 3), "end": round(len(x) / SR, 3)})
        if j + 1 < len(chars):
            x += [0.0] * int((1 / rate - burst + (pause[1] if pause and j + 1 == pause[0] else 0)) * SR)
    if sid == "a1":
        words[0]["start"] += 0.12                     # the ASR heard the first syllable late
    if sid == "b2":                                   # b1 ends and b2 starts at the same instant, 20 ms before b1's voice ends
        segs[-1]["words"][-1]["end"] = words[0]["start"] = segs[-1]["end"] = round(segs[-1]["end"] - 0.02, 3)
    if sid == "b4":                                   # "……": no words, its span is the pause
        segs.append({"id": "b3x", "zh": "……", "en": "", "text": "……", "start": segs[-1]["end"], "end": words[0]["start"]})
    segs.append({"id": sid, "zh": text, "en": "", "text": text, "start": words[0]["start"], "end": words[-1]["end"], "words": words})
    x += [0.0] * int(gap * SR)
x += [0.0] * int(0.5 * SR)
with wave.open(str(a / "voiceover.zh.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(struct.pack(f"<{len(x)}h", *(int(round(v * 32767)) for v in x)))
tl = json.dumps({"provider": "say", "lang": "zh", "duration": round(len(x) / SR, 3), "segments": segs}, ensure_ascii=False)
for f in ("timeline.zh.json", "timeline.json"):
    (a / f).write_text(tl, encoding="utf-8")
(a / "voiceover.wav").write_bytes((a / "voiceover.zh.wav").read_bytes())
