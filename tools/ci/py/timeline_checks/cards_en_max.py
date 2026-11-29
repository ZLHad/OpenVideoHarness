import json, sys
d = sys.argv[1]
en = [c["en"][0] for c in json.load(open(f"{d}/ce/audio/captions.json"))]
zh = json.load(open(f"{d}/ch/audio/captions.json", encoding="utf-8"))
ok = all(len(c) <= 42 for c in en) and not any(". " in c or "! " in c or "? " in c for c in en) and "Version 3.5 is out!" in en
ok = ok and [c["zh"][0] for c in zh][:2] == ["真的吗?", "我不信!"] and all(c["id"] == "h1" and c["end"] > c["start"] for c in zh)
sys.exit(0 if ok else 1)
