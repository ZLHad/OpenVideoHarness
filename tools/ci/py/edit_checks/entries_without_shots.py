import sys
sys.path.insert(0, "tools")
from pathlib import Path
import project_reader as reader
w = []
s = reader._shots(Path(sys.argv[1]), [], [], w)
print(len(s.get("items", [])), [x["id"] for x in s.get("items", [])][:2], w)
