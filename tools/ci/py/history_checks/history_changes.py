import json, sys
a, b, c, e = map(json.loads, sys.argv[1:])
s = a["snapshot"]
ok = s["id"] == "s2" and s["changed"] == ["BRIEF.md"] and s["removed"] == ["audio/script.txt"] and "audio/script.txt" not in s["files"]
ok = ok and [x["id"] for x in b["snapshots"]] == ["s1", "s2"] and b["snapshots"][0]["note"] == "第一次" and b["file"] is None and [x["id"] for x in c["snapshots"]] == ["s1", "s2"] and c["file"] == "BRIEF.md"
ok = ok and e["from"] == "s2" and e["to"] is None and e["files"] == [] and e["diff"] == ""
sys.exit(0 if ok else 1)
