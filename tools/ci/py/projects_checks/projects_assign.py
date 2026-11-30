import json, sys
t, base = sys.argv[1:]
a1, a2, a3, a4 = (json.load(open(f"{t}/a{i}")) for i in (1, 2, 3, 4))
ids = lambda rec: {r["name"]: r["id"] for r in rec["projects"]}   # noqa: E731
one = ids(a1)
ok = all(one.values()) and sorted(a1["assigned"]) == sorted([base + "/old-one", base + "/group/docs"]) and a2["assigned"] == [] and ids(a2) == one
ok = ok and ids(a3)["moved-one"] == one["old-one"]
rows = {r["name"]: r for r in a4["projects"]}
ok = ok and rows["copied-one"]["same_id_as"] == [base + "/moved-one"] and rows["moved-one"]["same_id_as"] == [base + "/copied-one"]
sys.exit(0 if ok else 1)
