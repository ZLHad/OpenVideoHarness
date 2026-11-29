import json, sys
recs = [json.loads(x) for x in open(sys.argv[1], encoding="utf-8")]
bad = []
def prog(cmd):
    runs = {}
    for r in recs:
        if r["event"] == "progress" and r["cmd"] == cmd:
            runs.setdefault(r["run"], []).append(r)
    return list(runs.values())
p = prog("proxy")[0]
if not (p[0]["done"] == 0 and p[-1]["done"] == 20 and p[-1]["total"] == 20 and p[-1]["unit"] == "frames"): bad.append(f"proxy {p}")
p = prog("thumbs")[0]
if not (p[0]["done"] == 0 and p[-1]["done"] == p[-1]["total"] >= 4 and p[-1]["unit"] == "pictures"): bad.append(f"thumbs {p}")
d = prog("deliver")
if not (len(d) == 2 and d[0][-1]["done"] == 100 and d[0][-1]["unit"] == "percent" and d[0][-1]["passes"] == 1 and d[0][-1]["pass"] == 1): bad.append(f"deliver one pass {d[:1]}")
two = sorted({(r["pass"], r["passes"]) for r in d[1]}) if len(d) == 2 else []
if two != [(1, 2), (2, 2)]: bad.append(f"deliver two passes {two}")
print("; ".join(bad) or "ok")
