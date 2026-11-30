"""bin/vh determinism --json (film_checks): the record's verdict and the kinds of its findings.

usage: determinism_json.py <record.json>    prints "<exit> <verdict> <kinds, sorted, comma-separated> <frames>", or why not
"""
import json, sys

d = json.loads(open(sys.argv[1], encoding="utf-8").read() or "{}")
if d.get("tool") != "bin/vh determinism":
    sys.exit(f"not a determinism record: {str(d)[:200]}")
kinds = sorted({f["kind"] for f in d["findings"]})
print(d["exit"], d["verdict"], ",".join(kinds) or "-", len(d["frames"]))
