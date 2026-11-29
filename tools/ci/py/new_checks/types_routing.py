import re, sys
from pathlib import Path
docs = sorted(p.stem for p in Path("video-types").glob("[0-9][0-9]-*.md"))
listed = re.findall(r"video-types/(\d\d-[\w-]+)\.md", sys.argv[1])
route = Path("CLAUDE.md").read_text(encoding="utf-8")
route = route[route.index("## 路由表"):route.index("## 硬规则")]
bad = [f"{d}: not in bin/vh types" for d in docs if d not in listed] + [f"{d}: no doc" for d in listed if d not in docs] + [f"{d}: not in CLAUDE.md's routing table" for d in docs if f"video-types/{d}.md" not in route]
print("; ".join(bad))
