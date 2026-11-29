import json, os, sys, time
q, what, a, b = sys.argv[1:5]
film, rec = q + "/out/final.mp4", q + "/out/check/final.check.json"
if what == "film":   # film <bytes> <modified: seconds from now | rec: the recorded mtime_ns>
    open(film, "wb").write(a.encode())
    ns = json.load(open(rec))["mtime_ns"] if b == "rec" else int((time.time() + float(b)) * 1e9)
    os.utime(film, ns=(ns, ns))
else:                # record <fields | none> <made: seconds from now>
    r = {"version": 1, "video": "out/final.mp4", "t": time.time() + float(b), "verdict": "pass", "exit": 0, "counts": {"fail": 0, "warn": 0, "info": 0}, "findings": []}
    if a == "fields":
        s = os.stat(film); r.update(size=s.st_size, mtime_ns=s.st_mtime_ns)
    json.dump(r, open(rec, "w"))
