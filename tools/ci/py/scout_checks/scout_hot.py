import json, sys
from pathlib import Path
fs = sorted(Path(sys.argv[1]).glob("*.json"))
doc = json.loads(fs[-1].read_text(encoding="utf-8")) if fs else {}
srcs = [s["source"] for s in doc.get("snapshots", [])]
b = [s for s in doc["snapshots"] if s["source"] == "baidu"][0]["items"]
g = [s for s in doc["snapshots"] if s["source"] == "google"][0]["items"]
ok = len(fs) == 1 and srcs == ["baidu", "toutiao", "google", "x", "baidu"] and b[0]["pinned"] and b[1] == {"rank": 1, "title": "救护车为什么变调", "score": 4920000, "url": "https://www.baidu.com/s?wd=b", "desc": "一个合成的热搜"}
ok = ok and g[0]["score"] == 2000 and g[0]["news"][0]["url"] == "https://example.com/radar" and json.loads(sys.argv[2])["snapshots"][0]["source"] == "baidu"
sys.exit(0 if ok else 1)
