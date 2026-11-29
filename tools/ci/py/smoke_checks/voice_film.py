import hashlib, json, os, sys, wave
import numpy as np
root, kind = sys.argv[1], sys.argv[2]; sr = 48000; gain = 10 ** (-55 / 20) if kind == "quiet" else 1.0
def syllables(n, k):   # n of 0.22 s, a harmonic voice at 180 Hz; between them it dips 14 dB, never to zero
    t = np.arange(int(.22 * sr * n)) / sr; f0 = 180 * (1 + .02 * np.sin(2 * np.pi * 5 * t + k))
    ph = 2 * np.pi * np.cumsum(f0) / sr; x = sum(.3 / h * np.sin(h * ph) for h in range(1, 7))
    env = .2 + .8 * np.sin(np.pi * (t % .22) / .22) ** 2; return x * env
def line(k):   # four syllables, a comma's pause (40 ms down to zero, 300 ms of it, back up), four more
    a, b = syllables(4, k), syllables(4, k + 1); f = int(.04 * sr)
    a[-f:] *= np.linspace(1, 0, f); b[:f] *= np.linspace(0, 1, f); return np.concatenate([a, np.zeros(int(.3 * sr)), b]) * gain
def wav(p, x):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with wave.open(p, "wb") as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(np.round(np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
sha = lambda f: hashlib.sha256(open(os.path.join(root, f), "rb").read()).hexdigest()   # noqa: E731
parts, segs, at, joined = [np.zeros(int(.3 * sr))], [], .3, [{"silence": int(.3 * sr)}]   # what tts joins, and records it joined
for i in range(4):
    x = line(i); f = f"audio/vo/zh/{i + 1:02d}.wav"; wav(os.path.join(root, f), x)
    segs.append({"id": f"s{i + 1}", "text": "一二三四，五六七八。", "start": round(at, 3), "end": round(at + len(x) / sr, 3), "file": f})
    parts += [x, np.zeros(int(.5 * sr))]; at += len(x) / sr + .5; joined += [{"file": f, "sha256": sha(f)}, {"silence": int(.5 * sr)}]
v = np.concatenate(parts); c = int(round((segs[1]["start"] + .55) * sr)); h, L = int(.03 * sr), int(.3 * sr)   # line 2, its second syllable
if kind == "fade": v[c:c + L] = 0; v[c - h:c] *= np.linspace(1, 0, h); v[c + L:c + L + h] *= np.linspace(0, 1, h)
if kind == "hard": v[c:c + L] *= 10 ** (-30 / 20)
if kind == "gap":   # 0.45 s of line 1's speech with a faded 0.15 s hole in it, put into the silence after line 1
    g0, n = int(round(segs[0]["end"] * sr)) + int(.02 * sr), int(.45 * sr); src = v[int(segs[0]["start"] * sr):][:n].copy()
    src[int(.15 * sr):int(.3 * sr)] = 0; src[int(.12 * sr):int(.15 * sr)] *= np.linspace(1, 0, int(.03 * sr)); v[g0:g0 + n] = src; c = g0
if kind == "take":   # a hole punched into line 2's take after tts made it, and the voice joined again from it (tts --resume)
    t2 = os.path.join(root, segs[1]["file"]); y = line(1); k = int(.55 * sr); y[k:k + L] = 0; y[k - h:k] *= np.linspace(1, 0, h); wav(t2, y)
    v[c - h:c + L] = (v[c - h:c + L] * np.concatenate([np.linspace(1, 0, h), np.zeros(L)]))
if kind == "quiet":   # the mix of this quiet voice, made by hand at +55 dB with a cut mid-word the voice does not have
    m = v / gain * .5; m[c:c + L] *= 10 ** (-30 / 20)   # and a floor under it, as a mix with room tone has (no digital silence)
    wav(os.path.join(root, "cut-mix.wav"), m + .003 * np.random.default_rng(7).standard_normal(len(m)))
if kind in ("fx", "fxgap"):   # an effect bus: a beep over line 2's comma pause (fxgap: the effect itself drops out for 0.25 s)
    t_ = np.arange(len(v)) / sr; s2 = segs[1]["start"]; fx = .3 * np.sin(2 * np.pi * 900 * t_) * ((t_ > s2 + .75) & (t_ < s2 + 1.35))
    if kind == "fxgap": fx[(t_ > s2 + .93) & (t_ < s2 + 1.18)] = 0
    wav(os.path.join(root, "audio/fx.wav"), fx)
wav(os.path.join(root, "audio/voiceover.zh.wav"), v)
doc = {"provider": "stand-in", "lang": "zh", "duration": round(len(v) / sr, 3), "segments": segs, "joined": joined}
if kind == "paced": doc.pop("joined"); doc["pace"] = {"from": "audio/voiceover.zh.raw.wav"}; [x.pop("file") for x in segs]   # what bin/vh pace writes
json.dump(doc, open(os.path.join(root, "audio/timeline.zh.json"), "w"), ensure_ascii=False)
print(f"{c / sr:.2f}")
