import json, sys
recs = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
post = {x["platform"]: x for x in recs if x["via"] == "post"}
b, x, y = post["bilibili"], post["x"], post["youtube"]
ok = set(post) == {"bilibili", "x", "youtube"} and all(r["topic"] == "T05" and r["score"] == 72 for r in post.values())
ok = ok and b["metrics"] == {"views": 128000, "likes": 9400, "comments": 640, "shares": 950, "favorites": 3100, "coins": 1800, "danmaku": 210}
ok = ok and b["followers"] == 41000 and b["copyright"] == "original" and "license" not in b and b["method"] == "bilibili view endpoint"
ok = ok and y["date"] == "2024-04-10" and "date_approx" not in y and y["metrics"]["likes"] == 81200 and y["license"].startswith("Creative Commons")
ok = ok and x["metrics"]["views"] == 410000 and x["age_days"] >= 0 and x["per_follower"] == 16.4
sys.exit(0 if ok else 1)
