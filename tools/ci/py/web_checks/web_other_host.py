import json, sys
q, a, b, c, d, e, o = sys.argv[1:]; bad = []
rs = [json.loads(x) for x in open(f"{q}/research/web.jsonl")]
if [r["id"] for r in rs] != ["moved", "sel"]: bad.append(f"kept: {[r['id'] for r in rs]}")
if rs[0]["final_url"] != "https://login.example/wall" or rs[0]["title"] != "Just a moment" or "another host" not in " ".join(rs[0]["warnings"]): bad.append(f"moved: {rs[0]}")
if "'Just a moment'" not in a or "another host" not in a or "cite: https://login.example/wall (" not in a: bad.append(f"moved says: {a[-400:]}")
if rs[1]["title"] != "Ajuda & FAQ" or "not found after" not in " ".join(rs[1]["warnings"]) or "not found after" not in b: bad.append(f"selector: {rs[1]} {b[-300:]}")
if "--wait -1: whole seconds" not in c or "--timeout 0: whole seconds" not in c or "the regular expression" not in c or c.count("exit 2") != 4 or c.split()[-1] != "2": bad.append(f"refused before fetching: {c[-500:]}")
w = json.loads(d)["research"]["web"]
if w["records"] != 2 or w["file"] != "research/web.jsonl" or not w["last"]: bad.append(f"status: {w}")
m = next(x for x in json.loads(e)["modules"] if x["name"] == "obscura")
if m.get("found") != o or m.get("version") != "0.2.5": bad.append(f"doctor: {m}")
sys.exit("\n".join(bad) if bad else 0)
