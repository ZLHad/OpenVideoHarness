import json, math, struct, sys, wave
from pathlib import Path
a = Path(sys.argv[1]); a.mkdir(parents=True); SR = 22050
# id, text, syllable period (s), {after unit k: silence s}, gap after the line: p1 has a 0.04 s comma, p2 a 0.5 s pause
# (no mark), p3 runs straight through its comma (no silence there at all), then a full stop with 0.1 s to the next line
lines = [("q1", "一二三，四五六七八。", 0.2, {3: 0.04}, 0.5), ("q2", "甲乙丙丁戊己庚辛。", 0.16, {4: 0.5}, 0.1),
         ("q3", "东南西，北中发白。", 0.18, {}, 0.6)]
x, segs = [0.0] * int(0.4 * SR), []
for k, (sid, text, per, pauses, gap) in enumerate(lines):
    chars = [c for c in text if c not in "，。"]; words = []; burst = per * 0.8
    for j, c in enumerate(chars):
        t0, n, f0 = len(x) / SR, int(burst * SR), 150 + 12 * ((j * 5 + k) % 4)
        x += [0.25 * math.sin(math.pi * i / n) ** 0.5 * (math.sin(2 * math.pi * f0 * i / SR) + 0.5 * math.sin(4 * math.pi * f0 * i / SR)) for i in range(n)]
        mark = "，" if j + 1 == 3 and "，" in text else ""
        words.append({"w": c + mark + ("。" if j == len(chars) - 1 else ""), "start": round(t0, 3), "end": round(len(x) / SR, 3)})
        if j + 1 < len(chars):
            if sid == "q3" and j + 1 == 3:
                x += [0.0] * 0  # straight on into the next syllable
            else:
                x += [0.0] * int((per - burst) * SR)
            x += [0.0] * int(pauses.get(j + 1, 0) * SR)
    segs.append({"id": sid, "zh": text, "en": "", "text": text, "start": words[0]["start"], "end": words[-1]["end"], "words": words})
    x += [0.0] * int(gap * SR)
x += [0.0] * int(0.5 * SR)
with wave.open(str(a / "voiceover.zh.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(struct.pack(f"<{len(x)}h", *(int(round(v * 32767)) for v in x)))
(a / "timeline.zh.json").write_text(json.dumps({"provider": "say", "lang": "zh", "duration": round(len(x) / SR, 3), "segments": segs}, ensure_ascii=False), encoding="utf-8")
(a / "script.txt").write_text("".join(f"@{s['id']} {s['text']}\n" for s in segs), encoding="utf-8")
