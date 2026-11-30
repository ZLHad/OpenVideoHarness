import sys
import numpy as np
sys.path.insert(0, "tools"); from audio import beats
SR = 22050; rng = np.random.default_rng(1); n = int(12 * SR); t = np.arange(n) / SR
gain = np.ones(n); gain[(t >= 6.2) & (t < 7.0)] = 0.08; gain[t >= 11.0] = np.linspace(1, 0.05, int((t >= 11.0).sum()))
y = (0.1 * np.sin(2 * np.pi * 110 * t) + 0.03 * rng.standard_normal(n)) * gain; ev = []
for k in range(24):                                   # a hit every 0.5 s, none in the breath or the fade
    b = k * 0.5
    if 6.2 <= b < 7.0 or b >= 11.0: continue
    i, m = int(b * SR), int(0.08 * SR)
    y[i:i + m] += (0.9 if b == 7.0 else 0.4) * np.exp(-np.arange(m) / (0.015 * SR)) * rng.standard_normal(m)
    ev.append({"t": b, "strength": 1.0 if b == 7.0 else 0.6, "on": ["hits"]})
L = beats.lifts(y, SR, ev)
ok = len(L) == 1 and abs(L[0]["t"] - 7.0) <= 2 / 30 and 6.2 <= L[0]["dip"] < 7.0 and L[0]["strength"] > 0.5
merged = beats.accents({"downbeats": [7.01], "hits": [{"t": 7.0, "strength": 0.9}, {"t": 3.0, "strength": 0.2}]})
ok = ok and merged == [{"t": 7.0, "strength": 0.9, "on": ["downbeat", "hits"]}]
print(L, merged); sys.exit(0 if ok else 1)
