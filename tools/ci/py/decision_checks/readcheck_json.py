"""bin/vh readcheck --json (decision_checks): the record of a run with a WARN and of one with FAILs.

usage: readcheck_json.py <warn record.json> <fail record.json>    prints "<exit> <verdict> <counts> <kinds>" for each, " | " between
"""
import json, sys

out = []
for f in sys.argv[1:]:
    d = json.loads(open(f, encoding="utf-8").read() or "{}")
    kinds = ",".join(sorted({x["kind"] for x in d.get("findings", [])})) or "-"
    out.append(f"{d.get('exit')} {d.get('verdict')} {d.get('counts', {}).get('fail')}/{d.get('counts', {}).get('warn')} {kinds} {len(d.get('texts', []))}")
print(" | ".join(out))
