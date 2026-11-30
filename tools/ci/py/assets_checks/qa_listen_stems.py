import json, sys, wave
import numpy as np
P = sys.argv[1]; SR = 48000; n = SR * 20; t = np.arange(n) / SR
voice = np.zeros(n); lines = [(1, 4, 0.30), (5, 8, 0.05), (9, 12, 0.25), (13, 17, 0.20)]   # line 2 is the weak one
for a, b, g in lines:
    m = (t >= a) & (t < b); voice[m] = g * np.sin(2 * np.pi * 220 * t[m])
music = 0.05 * np.sin(2 * np.pi * 110 * t); music[t >= 10] *= 4                        # the music turns up at 10 s
sfx = np.zeros(n); i = int(14.5 * SR); sfx[i:i + 2400] = 0.9 * np.exp(-np.arange(2400) / 300)   # the one hit, at 14.5 s
def w(f, x):
    with wave.open(f, "wb") as o:
        o.setnchannels(1); o.setsampwidth(2); o.setframerate(SR); o.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
for name, x in (("stems/voice", voice), ("stems/music", music), ("stems/sfx", sfx), ("mix", voice + music + sfx)):
    w(f"{P}/audio/{name}.wav", x)
json.dump({"lines": [{"id": f"l{k + 1}", "start": a, "end": b, "text": f"line {k + 1}"} for k, (a, b, g) in enumerate(lines)]}, open(f"{P}/audio/timeline.en.json", "w"))
json.dump({"bpm": 120, "beats": [], "sections": [{"name": "a", "start": 0.0, "end": 10.0}, {"name": "b", "start": 10.0, "end": 20.0}]}, open(f"{P}/audio/music.beats.json", "w"))
json.dump([{"t": 14.5, "sfx": "impact"}], open(f"{P}/audio/events.json", "w"))
