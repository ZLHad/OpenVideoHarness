import sys
from pathlib import Path
sys.path.insert(0, "tools")
import status
p = Path(sys.argv[1]); f = p / "STYLE.md"; was = f.read_text(encoding="utf-8"); n = status.unfilled(p)["STYLE.md"]
f.write_text(was + "\n```css\n.bar { fill: #e33 }\n.x { color: red }\n```\nInline `{a}` and .y {fill: #111}, {\"a\": 1}, {}, ${HOME}, {none}.\n", encoding="utf-8")
m = status.unfilled(p)["STYLE.md"]
f.write_text(was + "\n- {what goes here}\n", encoding="utf-8")
k = status.unfilled(p)["STYLE.md"]
f.write_text(was, encoding="utf-8")
print("" if m == n and k == n + 1 else f"unfilled: {n}, with code and values {m}, with a blank {k}")
