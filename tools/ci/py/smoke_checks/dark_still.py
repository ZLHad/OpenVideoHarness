"""bin/vh check --json on three still stretches, black, dark and grey (smoke_checks): each said by one detector.

usage: dark_still.py <check.json>    prints "<black starts> | <freeze starts> | <static starts> | <still share %>"
"""
import json, sys

d = json.loads(open(sys.argv[1], encoding="utf-8").read())
at = lambda kind: ",".join(f"{f['t']:.1f}" for f in d["findings"] if f["kind"] == kind and f.get("t") is not None) or "-"   # noqa: E731
print(at("check.black"), "|", at("check.freeze"), "|", at("check.static"), "|", round(100 * (d.get("motion") or {}).get("still_share", 0)))
