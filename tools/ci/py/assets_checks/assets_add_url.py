import json, sys
r = {x["id"]: x for x in json.load(open(f"{sys.argv[1]}/assets/ledger.json", encoding="utf-8"))["assets"]}["tone"]
s = r["source"]
sys.exit(0 if r["path"] == "assets/sfx/tone.wav" and r["license"]["class"] == "cc0" and s["origin"] == "download"
         and s["file_url"] == "https://example.org/files/tone.wav" and s.get("retrieved") and r["kind"] == "audio" else 1)
