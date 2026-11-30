import sys
from pathlib import Path
p = Path(sys.argv[1])
r = (p / "REVIEW.md").read_text(encoding="utf-8").replace('- 原话："……"', '- 原话："选 B"', 1).replace("- 定了：{…}　改了：{…}", "- 定了：{…}　改了：{…}\n- 改了：结尾短一点", 1)
(p / "REVIEW.md").write_text(r, encoding="utf-8")
