import json, sys
recs = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
d = next(x for x in recs if x["platform"] == "douyin")
xhs = next(x for x in recs if x["platform"] == "xiaohongshu")
ok = d["via"] == "post" and d["metrics"] == {"likes": 12000, "favorites": 5600} and d["followers"] == 81000 and d["method"] == "built-in browser, read by hand"
ok = ok and xhs["via"] == "add" and xhs["key"] == "xiaohongshu:650000000000000000000001" and xhs["metrics"] == {"likes": 3400}
ok = ok and not any(x.get("platform") == "douyin" and x["url"].endswith("0003") for x in recs)
sys.exit(0 if ok else 1)
