import hashlib, json, os, sys
p, a, b, c, d, e = sys.argv[1:]; bad = []
rs = [json.loads(x) for x in open(f"{p}/research/web.jsonl")]
ids = [r["id"] for r in rs]
if len(rs) != 4 or len(set(ids)) != 4 or [r["kind"] for r in rs] != ["page", "page", "page", "shot"]: bad.append(f"the index: {ids}")
r = rs[0]
page = f"{p}/research/web/{r['id']}/page.md"
if r["why"] != "the 2 GB limit" or r["obscura"] != "0.2.5" or not r["retrieved"].endswith("Z") or r["files"]["page.md"]["sha256"] != hashlib.sha256(open(page, "rb").read()).hexdigest():
    bad.append(f"the record: {r}")
if json.load(open(f"{p}/research/web/{r['id']}/meta.json")) != r: bad.append("meta.json is not the index's line")
if r["id"] != "first" or f"cite: https://faq.example/help (retrieved {r['retrieved'][:10]}, research/web/{r['id']}/page.md, sha256 {r['files']['page.md']['sha256'][:12]})" not in a: bad.append(f"the cite line: {a}")
if "only 0 visible characters" not in b or "--dump html" not in b or rs[1]["warnings"] == []: bad.append(f"a thin text dump: {b[-300:]}")
if "1 hit(s)" not in b or "Você pode enviar arquivos de até 2 GB" not in b or rs[2]["title"] != "Ajuda & FAQ": bad.append(f"grep in the JSON: {b[-400:]} {rs[2]['title']}")
if sorted(rs[3]["files"]) != ["page.html", "shot.png"] or "bin/vh ref add proj research/web/" not in c: bad.append(f"shot: {rs[3]['files']} {c[-300:]}")
if "2 hit(s) in 4 page(s)" not in c: bad.append(f"grep all: {c[-300:]}")
if "obscura exit 1: Error: Failed to navigate" not in d or os.listdir(f"{p}/research/web") and any("fail" in x for x in os.listdir(f"{p}/research/web")): bad.append(f"a failed page: {d[:300]}")
for want in ("an http(s) URL is needed", "is taken in", "no capture nope", "the following arguments are required", "invalid choice: 'nope'"):
    if want not in d: bad.append(f"usage: no {want!r} in {d[-500:]}")
ex = [x for x in d.splitlines() if x.startswith("exit ")]
if ex != ["exit 1"] + ["exit 2"] * 5: bad.append(f"exits: {ex}")
if [x["id"] for x in json.loads(e)["captures"]] != ids: bad.append("list --json")
sys.exit("\n".join(bad) if bad else 0)
