import json, subprocess, sys
solve, spec, d = sys.argv[1:]
s = json.load(open(spec, encoding="utf-8"))
e = next(e for e in s["events"] if e["id"] == "d0505"); e["text"] += "，比去年同期高出一截"
json.dump(s, open(f"{d}/b.json", "w", encoding="utf-8"), ensure_ascii=False)
subprocess.run([sys.executable, solve, f"{d}/b.json", f"{d}/b.map.json"], check=True, stdout=subprocess.DEVNULL)
A, B = (json.load(open(f"{d}/{n}.map.json", encoding="utf-8")) for n in "ab")
out = lambda m: [k for k in m["knots"] if not 15 < k[0] < 32]
pins = lambda m: [(e["id"], e["t"]) for e in m["events"] if e["id"] in ("d0412", "d1010")]
sys.exit(0 if out(A) == out(B) and A["knots"] != B["knots"] and pins(A) == pins(B) == [("d0412", 15), ("d1010", 48)] else 1)
