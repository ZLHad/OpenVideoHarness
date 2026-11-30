import json, sys
a, b, c, d = (json.loads(x) for x in sys.argv[1:5])
comp = [u for u in a["units"] if u["kind"] == "component"]
ok = a["by_kind"].get("component") == 1 and comp[0]["file"] == "components/page-turn/slots.json" and set(comp[0]["tags"]) >= {"page-turn", "canvas", "ease"}
ok = ok and b["hits"][0]["kind"] == "component" and b["hits"][0]["id"] == "page-turn" and b["hits"][0]["summary"].startswith("A book page")
ok = ok and c["hits"][0]["file"] == "playbook/03-x.md" and c["hits"][0]["title"].endswith("› 6. 转场") and "翻页" in c["hits"][0]["tags"]
ok = ok and d["hits"][0]["file"] in ("playbook/03-motion-design.md", "playbook/09-narrative.md") and {"transition", "seam"} <= set(d["hits"][0]["tags"])
sys.exit(0 if ok else 1)
