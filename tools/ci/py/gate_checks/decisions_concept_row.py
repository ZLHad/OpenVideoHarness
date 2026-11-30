import sys
from pathlib import Path
p = Path(sys.argv[1])
d = (p / "DECISIONS.md").read_text(encoding="utf-8").replace("| concept 立意 | {own / review / delegate} | 见 REVIEW.md 关卡 ① |", "| concept 立意 | own | 已定（关卡 ①）：B |", 1)
(p / "DECISIONS.md").write_text(d, encoding="utf-8")
