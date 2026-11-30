import sys
sys.path.insert(0, "tools")
from audio import beats as B
grid = [0.5 * k for k in range(33)]
on, off = [0.5 * k + 0.004 for k in range(32)], [0.5 * k + 0.25 for k in range(32)]
bad = []
for kicks, want_off, words in ((on, False, "on the beat"), (off, True, "locked to the off-beat"), ([0.5 * k + 0.1 for k in range(32)], True, "+0.20 of a beat"),
                               (on[:5], False, "too few"), ([0.5 * k + (0.25 if k % 2 else 0.0) for k in range(32)], False, "too few or too scattered")):
    got = B.verdict(*B.offbeat(kicks, grid), 120)
    if got[0] != want_off or words not in got[1]:
        bad.append(f"{words}: {got}")
if "0.250 s" not in B.verdict(*B.offbeat(off, grid), 120)[1]:
    bad.append("the shift for half a beat at 120 BPM")
print("\n".join(bad)); sys.exit(1 if bad else 0)
