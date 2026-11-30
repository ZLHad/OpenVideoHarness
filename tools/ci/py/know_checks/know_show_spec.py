import sys
sys.path.insert(0, "tools")
import know, readpath
sec = know.show("playbook/01-pipeline.md#..规格")[1]
head = readpath.upto("playbook/01-pipeline.md", "## 努力程度")
print("" if sec and sec["text"].rstrip() == head.rstrip() and sec["line"] == 1 and "## 规格" in sec["text"] else f"not what readpath counts: {sec and sec['chars']} against {len(head)}")
