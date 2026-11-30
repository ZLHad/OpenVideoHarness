import json, sys
d = json.loads(sys.argv[1])
ids = {x["id"]: x for x in d["artifacts"]}
ok = d["version"] == 1 and d["reached"] == {"new": True, "gate-1": False, "gate-2": False, "gate-3": False, "narration": False, "delivery": False} and not d["missing"]
ok = ok and {"brief", "review-doc", "lessons-doc", "activity-log"} <= set(ids) and ids["brief"]["files"][0]["placeholders"] > 0 and ids["activity-log"]["files"][0]["version"] == 1 and ids["activity-log"]["files"][0]["schema"]["ok"]
ok = ok and [b["key"] for b in d["blanks"]] == ["Output"] and not d["blanks"][0]["required"] and d["counts"]["missing"] == 0
sys.exit(0 if ok else 1)
