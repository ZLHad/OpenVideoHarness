import os, sys
sys.path.insert(0, "tools")
import activity
t = sys.argv[1]
got = []
rc, err = activity.follow_ffmpeg([f"{t}/ff/fake", "x"], lambda f, s: got.append((f, s)))
bad = []
if not (rc == 3 and "a warning" in err and got == [(1, 0.5), (2, 1.0), (2, 0.0)]):
    bad.append(f"{rc}, {err!r}, {got}")
class Stop(Exception):
    pass
def tick(f, s):
    raise Stop
try:
    activity.follow_ffmpeg([f"{t}/ff/hang"], tick)
    bad.append("no exception")
except Stop:
    pass
print("; ".join(bad) or "ok")
