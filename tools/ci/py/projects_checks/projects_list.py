import json, re, sys
new, rec, base = json.loads(sys.argv[1]), json.loads(sys.argv[2]), sys.argv[3]
one = json.load(open(new["project"] + "/.ovh/project.json"))
rows = {r["name"]: r for r in rec["projects"]}
ok = one["version"] == 1 and re.fullmatch(r"[0-9a-f]{32}", one["id"]) and re.match(r"\d{4}-\d\d-\d\dT", one["created"]) and new["id"] == one["id"]
ok = ok and sorted(rows) == sorted([new["project"].split("/")[-1], "old-one", "group/docs"]) and rec["count"] == 3
r = rows["old-one"]
ok = ok and r["id"] is None and r["effort"] == "quick" and r["title"] == "旧项目" and r["error"] is None and r["path"] == base + "/old-one"
r = rows[new["project"].split("/")[-1]]
ok = ok and r["id"] == one["id"] and r["type"] == "01-math-science-explainer" and r["waiting_on"] == "agent" and r["state"] == "in_progress" and r["station"]["id"] == "1" \
    and r["next_step"]["who"] == "agent" and r["last_activity"]["cmd"] == "new" and r["last_activity"]["state"] == "ok" and r["film"] is None
sys.exit(0 if ok else 1)
