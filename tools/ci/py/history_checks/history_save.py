import hashlib, json, os, sys
a, b, p = json.loads(sys.argv[1]), json.loads(sys.argv[2]), sys.argv[3]
s = a["snapshot"]
ok = a["version"] == 1 and a["saved"] is True and s["id"] == "s1" and s["note"] == "第一次" and b["saved"] is False and b["snapshot"] is None
ok = ok and {"BRIEF.md", "REVIEW.md", "shots.json", "audio/script.txt", "STYLE.md"} <= set(s["files"]) and "NOTES.md" not in s["files"] and "audio/captions.json" not in s["files"] and not any(f.startswith(".ovh") for f in s["files"])
ok = ok and {"path": "NOTES.md", "why": "over 1 MiB"} in a["skipped"] and {"path": "CHARACTER.md", "why": "a link"} in a["skipped"] and "CHARACTER.md" not in s["files"]
for f, h in s["files"].items():
    ok = ok and h == hashlib.sha256(open(f"{p}/{f}", "rb").read()).hexdigest() and open(f"{p}/.ovh/history/objects/{h}", "rb").read() == open(f"{p}/{f}", "rb").read()
lines = [json.loads(x) for x in open(f"{p}/.ovh/history/index.jsonl", encoding="utf-8")]
ok = ok and len(lines) == 1 and lines[0]["version"] == 1 and lines[0]["id"] == "s1"
sys.exit(0 if ok else 1)
