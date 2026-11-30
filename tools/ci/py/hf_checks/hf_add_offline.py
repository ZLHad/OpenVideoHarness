import json, sys
p, d = sys.argv[1], json.loads(sys.argv[2])
cfg = json.load(open(f"{p}/hyperframes.json", encoding="utf-8"))
recs = {r["path"]: r for r in json.load(open(f"{p}/assets/ledger.json", encoding="utf-8"))["assets"]}
g, b = recs.get("compositions/components/grain-test.html"), recs.get("compositions/title-test.html")
what = sorted({h["what"] for hs in d["scan"].values() for h in hs})
notes = all(hs[0]["what"] in (recs.get(at) or {}).get("note", "") for at, hs in d["scan"].items() if at in recs)
ok = (cfg["registry"].endswith("/v0.0.0-ci/registry") and [x["name"] for x in cfg["registryItems"]] == ["grain-test", "title-test"]
      and d["installed"] == ["grain-test", "title-test"] and g and b and g["license"]["class"] == "free" and g["license"]["name"] == "Apache-2.0"
      and b["license"]["name"] == "MIT" and b["source"]["provider"] == "hyperframes-registry" and b["source"]["file_url"].endswith("/blocks/title-test/title-test.html")
      and what == ["CSS @keyframes", "CSS animation", "Math.random", "loads from the network"] and d["snippet"].startswith('<div data-composition-src="compositions/title-test.html"')
      and "Apache-2.0 presumed" in g.get("note", "") and "presumed" not in b.get("note", "") and notes)
sys.exit(0 if ok else 1)
