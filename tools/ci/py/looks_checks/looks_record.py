import json, sys
sys.path.insert(0, "tools")
from assets import ledger
r = json.loads(sys.argv[1])["record"]
lk = r["look"]
ok = not ledger.validate(r) and r["id"] == "lk-one-film" and r["license"]["class"] == "own" and r["source"]["origin"] == "self"
ok = ok and lk["transitions"] == ["black-card", "flash-cut"] and 20 <= lk["frames"] <= 24 and len(lk["layout"]) == 80 and lk["measured_from"] == "film"
ok = ok and all(p["hex"].startswith("#") and 0 < p["share"] <= 1 for p in lk["palette"]) and lk["bg"].startswith("#")
sys.exit(0 if ok else 1)
