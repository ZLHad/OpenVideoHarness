import json, sys
d = sys.argv[1]; good = json.load(open(d + "/c3.json"))["items"][0]
json.dump({"items": [json.load(open(d + "/c2.json"))["items"][0], dict(good, why=" "), dict(good, tool="check.static"),
                     dict(good, evidence="audio/"), dict(good, evidence="../outside.md"), dict(good, evidence="link.md S01")]}, open(d + "/confirmed.json", "w"))
