"""bin/vh check --json on a calm opening and a busy one (smoke_checks): the opening's numbers and its finding.

usage: opening_line.py <check.json>    prints "<exit> <events> <warn> <check.opening findings>"
"""
import json, sys

d = json.loads(open(sys.argv[1], encoding="utf-8").read())
op = (d.get("motion") or {}).get("opening") or {}
print(d.get("exit"), op.get("events"), op.get("warn"), sum(f["kind"] == "check.opening" and f["severity"] == "warn" for f in d.get("findings") or []))
