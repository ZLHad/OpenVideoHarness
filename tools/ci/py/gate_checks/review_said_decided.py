import sys
from pathlib import Path
p, said, decided = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
r = (p / "REVIEW.md").read_text(encoding="utf-8")
if said: r = r.replace('- 原话："……"', f'- 原话："{said}"', 1)
if decided: r = r.replace("- 定了：{…}　改了：{…}", f"- 定了：{decided}　改了：无", 1)
(p / "REVIEW.md").write_text(r, encoding="utf-8")
