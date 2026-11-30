import json, sys
from pathlib import Path
sys.path.insert(0, "tools")
from assets import ledger
p = Path(sys.argv[1])
d = json.loads((p / "research/refs.json").read_text(encoding="utf-8"))
by = {r["id"]: r for r in d["assets"]}
ok = list(by) == ["yt-AAAAAAAAAA1", "bili-BV1Ab4y1C7De", "example.com-a", "frame"] and not any(ledger.validate(r) for r in d["assets"])
ok = ok and [e["event"] for e in d["events"]] == ["add"] * 4
y, b, w, f = by["yt-AAAAAAAAAA1"], by["bili-BV1Ab4y1C7De"], by["example.com-a"], by["frame"]
ok = ok and y["license"] == {"class": "cc-by", "name": "Creative Commons Attribution license (reuse allowed)", "by": "classifier"}
ok = ok and y["path"] == "research/refs/yt-AAAAAAAAAA1/" and y["ref"]["why"] == "慢放的开场" and y["ref"]["metrics"]["views"] == 2400311
ok = ok and b["license"]["class"] == "unknown" and b["source"]["provider_id"] == "BV1Ab4y1C7De" and b["ref"]["followers"] == 41000
ok = ok and w["source"]["url"] == "https://example.com/a?id=…" and w["ref"]["type"] == "page" and w["license"]["class"] == "unknown"
ok = ok and f["path"] == "frame.jpg" and f["kind"] == "image" and f["source"]["origin"] == "user"
meta = json.loads((p / "research/refs/yt-AAAAAAAAAA1/meta.json").read_text(encoding="utf-8"))
ok = ok and meta["title"] == "The Doppler effect, slowed down" and meta["description"].startswith("A siren")
sys.exit(0 if ok else 1)
