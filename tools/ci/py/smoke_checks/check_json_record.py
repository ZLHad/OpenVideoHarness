import json, sys
b, c, d = (json.loads(x) for x in sys.argv[1:4])
iso = [f for f in b["findings"] if f["kind"] == "check.iso"]
spec = [f for f in c["findings"] if f["kind"] == "check.spec"]
sys.exit(0 if iso and iso[0]["confirmed"] is True and iso[0]["severity"] == "info" and iso[0]["evidence"]["entry"]["why"] == "the red flash"
         and b["verdict"] == "pass" and spec and spec[0]["severity"] == "fail" and "25.000 fps" in spec[0]["message"]
         and spec[0]["evidence"]["measured"]["fps"] == 25 and d["record"] is None and d["verdict"] == "pass" else 1)
