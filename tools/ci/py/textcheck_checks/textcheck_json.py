"""bin/vh textcheck --json on its fixture (textcheck_checks): the failed reads and the warnings, from the record.

usage: textcheck_json.py <record.json>    exit 0 when the record says what textcheck.json says; else it says what differs
"""
import json, sys

d = json.loads(open(sys.argv[1], encoding="utf-8").read() or "{}")
fails = sorted(f["evidence"]["text"] for f in d.get("findings", []) if f["kind"] == "textcheck.read" and f["severity"] == "fail")
warns = {f["kind"] for f in d.get("findings", []) if f["severity"] == "warn"}
want = (1, "fail", ["COVERED", "FAINT", "GONE", "HIDDEN"], {"textcheck.not_drawn", "textcheck.missing", "textcheck.extra", "textcheck.caption"})
got = (d.get("exit"), d.get("verdict"), fails, warns)
if got != want or d.get("counts", {}).get("fail") != 4:
    sys.exit(f"the record says {got}, counts {d.get('counts')}; wanted {want}")
