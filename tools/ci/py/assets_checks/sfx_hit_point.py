"""An effect with 300 ms of silence before it, added to the library, picked and placed (library_checks): where it hits.

usage: sfx_hit_point.py <project> <library>    exit 0 when the library's record and the project's say where it hits
       (300–360 ms: the middle of its loudest 50 ms), its peak placed at t = 1 s lands within a frame of 1 s, and the
       one placed with "hit": 0 starts on its t (2 s); else it says what it found
"""
import array, json, sys, wave
from pathlib import Path

p, lib = Path(sys.argv[1]), Path(sys.argv[2])
recs = [json.loads(x) for x in (lib / "ledger.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
libhit = [(r.get("sound") or {}).get("hit_ms") for r in recs if r.get("id") == "own-late_hit"]
prj = [(a.get("sound") or {}).get("hit_ms") for a in json.loads((p / "assets" / "ledger.json").read_text(encoding="utf-8"))["assets"] if a.get("path") == "audio/sfx/late.wav"]
with wave.open(str(p / "out.wav"), "rb") as w:
    sr, n, ch = w.getframerate(), w.getnframes(), w.getnchannels()
    a = array.array("h", w.readframes(n))
if sys.byteorder != "little":
    a.byteswap()
mono = [abs(a[i]) for i in range(0, len(a), ch)]
first = max(range(int(1.5 * sr)), key=lambda i: mono[i]) / sr   # the first event's peak (the second starts at 2 s)
starts = [e["start"] for e in json.loads((p / "out.events.json").read_text(encoding="utf-8"))["events"]]
ok = libhit and libhit[-1] is not None and 300 <= libhit[-1] <= 360 and prj == [libhit[-1]] and abs(first - 1.0) <= 1 / 30 and abs(starts[1] - 2.0) < 1e-6
if not ok:
    sys.exit(f"library hit_ms {libhit}, project {prj}, the first peak at {first:.4f} s, starts {starts}")
