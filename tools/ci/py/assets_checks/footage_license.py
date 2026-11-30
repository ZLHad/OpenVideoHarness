import json, sys
sys.path.insert(0, "tools")
from assets import footage
r = {x["id"]: x for x in json.load(open(f"{sys.argv[1]}/assets/ledger.json", encoding="utf-8"))["assets"]}["cam-z"]
ids = {footage.default_id({"site": "commons", "id": t}) for t in ("File:嫦娥六号.webm", "File:嫦娥五号.webm")}
ok = (r["license"]["by"] == "given" and r["license"]["class"] == "cc-by" and "licence given with --license" in (r.get("note") or "")
      and footage.judge("archive", {"license": "Public Domain", "license_url": ""})[0] == "unknown"
      and footage.judge("archive", {"license": "", "license_url": "http://creativecommons.org/licenses/publicdomain/"})[0] == "pd"
      and len(ids) == 2 and all(len(x) > 3 for x in ids) and footage.default_id({"site": "archive", "id": "Apollo 11"}) == "ia-apollo-11")
sys.exit(0 if ok else 1)
