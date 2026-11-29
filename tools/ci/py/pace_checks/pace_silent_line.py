import hashlib, json, math, struct, sys, wave
from pathlib import Path
t = sys.argv[1]; F = "audio/timeline.zh.json"
tl = json.load(open(f"{t}/orig/timeline.zh.json", encoding="utf-8")); S = {s["id"]: s for s in tl["segments"]}
b1 = S["b1"]                                          # b1's syllables zeroed (its timeline end sits 0.02 s before its voice ends)
with wave.open(f"{t}/orig/voiceover.zh.wav") as r:
    sr, pcm = r.getframerate(), bytearray(r.readframes(r.getnframes()))
z0, z1 = int((b1["words"][0]["start"] - 0.005) * sr), int((b1["words"][-1]["end"] + 0.025) * sr)
pcm[2 * z0: 2 * z1] = bytes(2 * (z1 - z0))
with wave.open(f"{t}/u/audio/voiceover.zh.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(bytes(pcm))
o = json.loads(json.dumps(tl)); a, b = o["segments"][2], o["segments"][3]
a["start"], a["end"], b["start"], b["end"] = b["start"], b["end"], a["start"], a["end"]
json.dump(o, open(f"{t}/o/{F}", "w", encoding="utf-8"), ensure_ascii=False)
for v in ("c", "c2"):                                 # word times removed; for c they are in the cache under the take's sha256
    c = json.loads(json.dumps(tl))
    for s in c["segments"]:
        s.pop("words", None)
    Path(f"{t}/{v}/{F}").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
sha = hashlib.sha256(open(f"{t}/orig/voiceover.zh.wav", "rb").read()).hexdigest()
Path(f"{t}/c/audio/pace.zh.asr.json").write_text(json.dumps({"sha256": sha, "engine": "whisper", "segments": [
    {"start": s["start"], "end": s["end"], **({"words": s["words"]} if s.get("words") else {})} for s in tl["segments"]]}), encoding="utf-8")
Path(f"{t}/n/audio/script.txt").unlink()
SR, x, segs, A = 22050, [0.0] * int(0.4 * 22050), [], Path(f"{t}/t/audio")
A.mkdir(parents=True)
def burst(dur, amp, f0):
    n = int(dur * SR); return [amp * math.sin(math.pi * i / n) ** 0.5 * (math.sin(2 * math.pi * f0 * i / SR) + 0.5 * math.sin(4 * math.pi * f0 * i / SR)) for i in range(n)]
for sid, text, plan in (("t1", "甲乙丙丁戊己庚辛。", [("breath",)] + [(0.15, 0.05)] * 8), ("t2", "子丑寅卯辰巳午未申酉戌亥。", [(0.09, 0.09)] * 3 + [(0.15, 0.05)] * 9),
                        ("t3", "东南西北中发白甲。", [(0.15, 0.05)] * 8)):
    words, chars = [], iter(text[:-1])
    for k, step in enumerate(plan):
        if step == ("breath",):
            x += burst(0.08, 0.0095, 300) + [0.0] * int(0.12 * SR); continue
        t0 = len(x) / SR; x += burst(step[0], 0.25, 150 + 10 * (k % 4))
        words.append({"w": next(chars), "start": round(t0, 3), "end": round(len(x) / SR, 3)}); x += [0.0] * int(step[1] * SR)
    words[-1]["w"] += "。"; segs.append({"id": sid, "zh": text, "en": "", "text": text, "start": words[0]["start"], "end": words[-1]["end"], "words": words})
    x += [0.0] * int(0.45 * SR)
with wave.open(str(A / "voiceover.zh.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(struct.pack(f"<{len(x)}h", *(int(round(v * 32767)) for v in x)))
(A / "timeline.zh.json").write_text(json.dumps({"provider": "say", "lang": "zh", "segments": segs}, ensure_ascii=False), encoding="utf-8")
(A / "script.txt").write_text("".join(f"@{s['id']} {s['text']}\n" for s in segs), encoding="utf-8")
