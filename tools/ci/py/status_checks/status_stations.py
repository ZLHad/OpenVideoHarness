import json, subprocess, sys
vh, p, want = sys.argv[1:4]
d = json.loads(subprocess.run([*vh.split("|"), "status", p, "--json"], capture_output=True, text=True).stdout)
got = " ".join(f"{s['id']}:{s['state']}" for s in d["stations"]) + f" | {d['waiting_on']}"
print(got if got == want else f"{got}  (want {want})")
for k in sys.argv[4:]:   # extra checks: a python expression over d
    if not eval(k, {"d": d}):
        print(f"not: {k}")
