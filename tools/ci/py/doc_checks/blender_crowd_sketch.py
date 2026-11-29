import re, sys
import numpy as np
s = open(sys.argv[1], encoding="utf-8").read()
m = re.search(r"### 一大群东西沿路线飞.*?```python\n(.*?)```", s, re.S)
ns = {}
exec(m.group(1), ns)
P = ns["positions"]
a, b = P(4.0), P(4.0)
six = P(6.0)   # the route runs left to right: the head of the queue is further right than its tail
lead = np.array([P(t)[0] for t in np.arange(0, 40, 1 / 30)])
s1 = np.linalg.norm(np.diff(lead, axis=0), axis=1)
near = np.stack([P(t) for t in np.arange(12.3, 12.8, 1 / 30)])   # the leader reaches u = 1 at 12.5 s
s2 = np.linalg.norm(np.diff(near, axis=0), axis=2)
jump, jump_all, width = s1.max() / np.median(s1), s2.max() / np.median(s2), P(40.0)[:, 1].std()
ok = a.shape == (ns["N"], 3) and np.isfinite(a).all() and np.array_equal(a, b) and six[0, 0] > six[-1, 0] + 1 and jump < 1.5 and jump_all < 2 and width > 0.5
print("ok" if ok else f"shape {a.shape}, same {np.array_equal(a, b)}, head x {six[0, 0]:.2f} tail x {six[-1, 0]:.2f}, step ratio {jump:.2f} / {jump_all:.2f}, width {width:.2f}")
sys.exit(0 if ok else 1)
