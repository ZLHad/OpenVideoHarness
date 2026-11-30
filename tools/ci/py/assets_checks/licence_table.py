import sys
sys.path.insert(0, "tools")
from assets import licenses
bad, n = [], 0
for k, line in enumerate(open("tools/assets/fixtures/licenses.tsv", encoding="utf-8"), 1):
    if line.startswith("#") or not line.strip("\n"):
        continue
    text, url, want = line.rstrip("\n").split("\t")
    got, n = licenses.classify(text, url or None)[0], n + 1
    if got != want:
        bad.append(f"line {k}: {text!r} {url!r} is {got}, not {want}")
ok = [licenses.risks(c) for c in ("cc-by-nc-nd", "cc-by-sa", "unknown", "cc0")] == [["nc", "nd"], ["sa"], ["unknown"], []] \
    and [licenses.accepted(c, "strict") for c in ("cc-by", "cc-by-sa", "generated", "unknown")] == [True, False, True, False] \
    and licenses.accepted("cc-by-nc", "record")
print("\n".join(bad + ([] if ok else ["risks or accepted"])) or n); sys.exit(1 if bad or not ok or n < 40 else 0)
