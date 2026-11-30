import sys
import numpy as np
sys.path.insert(0, "tools"); from audio import music; ins = music.ins   # music adds its own voices to ins.INSTR as it loads
R = lambda *k: np.random.default_rng([7, *k]); bad = []
for name, sp in sorted(ins.INSTR.items()):
    for d in (0.12, 0.5):
        for art in ("", "o"):
            if sp.kind == "note": x = sp.fn(60, d, 0.8, R(1), dict(sp.defaults))
            elif sp.kind == "drum": x = sp.fn(0.8, art, d, R(1), dict(sp.defaults), None)
            else: continue
            x = np.asarray(x)
            if np.abs(x[..., -1]).max() > 1e-3 * np.abs(x).max(): bad.append(f"{name} ({d} s{', ' + art if art else ''})")
print(", ".join(sorted(set(bad)))); sys.exit(1 if bad else 0)
