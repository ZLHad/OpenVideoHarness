import json, logging, sys, jieba
jieba.setLogLevel(logging.ERROR)
cards = json.load(open(sys.argv[1], encoding="utf-8"))
c1 = [c["zh"][0] for c in cards if c["id"] == "c1"]; c2 = [c["zh"][0] for c in cards if c["id"] == "c2"]
text = "今天我们一起来看看这台机器到底是怎么工作的"
bounds, pos = set(), 0
for w in jieba.lcut(text): pos += len(w); bounds.add(pos)
cuts, pos = [], 0
for c in c1[:-1]: pos += len(c); cuts.append(pos)
ok = len(c1) >= 2 and "".join(c1) == text and all(x in bounds for x in cuts)
ok = ok and not any("落下" in c and "第二张" in c for c in c2) and any(c.startswith("卡片落下") for c in c2)
sys.exit(0 if ok else 1)
