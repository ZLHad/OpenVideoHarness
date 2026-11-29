import json, sys
a, b = json.loads(sys.argv[1]), json.loads(sys.argv[2])
h = a["hits"][0]
ok = h["file"] == "playbook/05-hybrid-genvideo.md" and h["title"].endswith("给生图写镜头卡")
docs = [x for x in b["hits"] if x["kind"] == "doc"]; comps = [x for x in b["hits"] if x["kind"] == "component"]
ok = ok and docs and docs[0]["file"] == "playbook/08-vfx-and-motion-sources.md" and "成片的收尾" in docs[0]["title"] and comps and comps[0]["id"] == "film-finish"
sys.exit(0 if ok else 1)
