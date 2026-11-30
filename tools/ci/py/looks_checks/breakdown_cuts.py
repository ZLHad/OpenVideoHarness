import json, sys
from pathlib import Path
d, out = json.loads(sys.argv[1]), Path(sys.argv[2])
tr = [(t["t"], t["kind"]) for t in d["transitions"]]
ok = d["v"] == 1 and len(tr) == 2 and tr[0] == (1.0, "cut") and tr[1][1] == "soft" and 1.95 <= tr[1][0] <= 2.05
ok = ok and [s["i"] for s in d["segments"]] == [1, 2, 3] and d["segments"][0]["length"] == 1.0 and d["stats"]["cuts"] == 1 and d["stats"]["soft"] == 1
ok = ok and d["beats"]["on_beat"] == 2 and d["beats"]["of"] == 2 and d["beats"]["on_downbeat"] == 1 and d["beats"]["bpm"] == 120
ok = ok and json.loads((out / "breakdown.json").read_text(encoding="utf-8"))["transitions"] == d["transitions"]
swap = (out / "swap.md").read_text(encoding="utf-8")
ok = ok and "| 1 | 0.00–1.00 | 1.00 s | cut |" in swap and swap.count("{…}") == 9
sys.exit(0 if ok else 1)
