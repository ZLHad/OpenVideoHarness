import json, sys
pr = {m["name"]: m["probe"] for m in json.loads(sys.argv[1])["modules"] if m["probe"]}
ok = set(pr) == {"fxtwitter", "google-trends", "baidu-top", "toutiao-hot", "bilibili-view"}
ok = ok and pr["fxtwitter"] == {"state": "ok", "note": "answers (HTTP 200, no key)"} and pr["google-trends"]["state"] == "ok"
ok = ok and pr["baidu-top"]["state"] == "failed" and "no data.cards" in pr["baidu-top"]["note"]
ok = ok and pr["toutiao-hot"] == {"state": "failed", "note": "HTTP 403"} and pr["bilibili-view"] == {"state": "failed", "note": "api.bilibili.com refused: status_code -352"}
sys.exit(0 if ok else 1)
