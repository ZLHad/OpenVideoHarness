import json, sys
from pathlib import Path
d = Path(sys.argv[1]); said = json.loads((d / "said.json").read_text(encoding="utf-8"))["cues"]
tr = (d / "transcript.md").read_text(encoding="utf-8")
ok = [c["text"] for c in said] == [f"line {i} of the talk" for i in range(30)]
ok = ok and "- [00:00](https://www.youtube.com/watch?v=AAAAAAAAAA1&t=0s) **口播** line 0 of the talk line 1 of the talk" in tr
ok = ok and "](https://www.youtube.com/watch?v=AAAAAAAAAA1&t=75s) **看帧** 5 帧" in tr
psnr = sys.argv[2]
ok = ok and (psnr == "inf" or float(psnr) > 30)
sys.exit(0 if ok else 1)
