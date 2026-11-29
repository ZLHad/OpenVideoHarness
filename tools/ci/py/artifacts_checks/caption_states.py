import json, sys
rec = json.load(sys.stdin)
got = {f["path"]: f["stale"] for x in rec["artifacts"] for f in x["files"] if x["id"] in ("captions", "captions-srt")}
print(*sorted({s["state"] for s in got.values()}) if got else "none")
