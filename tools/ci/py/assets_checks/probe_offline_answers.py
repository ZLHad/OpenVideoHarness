import json, sys
m = {x["name"]: x["probe"] for x in json.loads(sys.argv[1])["modules"]}
ok = (m["nasa-images"]["state"] == "ok" and "no key" in m["nasa-images"]["note"]
      and m["wikimedia-commons"]["state"] == "failed" and "no query.search in the answer" in m["wikimedia-commons"]["note"] and m["internet-archive"] is None and m["gemini"] is None)
sys.exit(0 if ok else 1)
