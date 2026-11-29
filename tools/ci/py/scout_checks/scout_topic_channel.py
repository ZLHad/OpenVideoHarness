import csv, json, sys
recs = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
topic = [x for x in recs if x["via"] == "topic"]
by = {x["key"]: x for x in topic}
ok = len(topic) == 5 and all(x["v"] == 1 and x["fetched_at"] and x["method"].startswith("yt-dlp") and x["date_approx"] for x in topic)
ok = ok and by["youtube:AAAAAAAAAA1"]["multiple"] == 23.41 and by["youtube:AAAAAAAAAA1"]["baseline"] == {"of": "views", "over": "the channel's latest 15", "n": 8, "median": 102500.0}
ok = ok and by["youtube:AAAAAAAAAA2"]["multiple"] == 3.46 and "multiple" not in by["youtube:AAAAAAAAAA3"]   # only the first 2 channels
ok = ok and by["youtube:AAAAAAAAAA1"]["followers"] == 512000 and all(isinstance(x.get("z"), float) for x in topic)
ok = ok and by["youtube:AAAAAAAAAA3"]["z"] < -1 < by["youtube:AAAAAAAAAA1"]["z"] - 1
ch = [x for x in recs if x["via"] == "channel" and x["platform"] == "youtube"]
ok = ok and len(ch) == 8 and next(x for x in ch if x["metrics"]["views"] == 400000)["multiple"] == 3.9
xs = [x for x in recs if x["via"] == "channel" and x["platform"] == "x"]
ok = ok and len(xs) == 5 and xs[0]["multiple"] == 18.64 and xs[0]["followers"] == 25000 and xs[0]["metrics"]["shares"] == 650
rows = list(csv.DictReader(open(sys.argv[2], encoding="utf-8")))
ok = ok and len(rows) == 5 and rows[0]["platform"] == "youtube" and rows[0]["views"] == "2400000" and rows[0]["multiple"] == "23.41"
sys.exit(0 if ok else 1)
