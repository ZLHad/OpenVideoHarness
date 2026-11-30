import json, os, subprocess, sys, time
v = sys.argv[1]; rec = v + "/out/check/film.check.json"; film = v + "/out/film.mp4"
listing = lambda: {x["id"]: x for x in json.loads(subprocess.run([sys.executable, "tools/versions.py", v, "--json"], capture_output=True, text=True).stdout)["versions"]}
def write(**f):   # a passing record of the film at its path, made after it, with the fields given
    json.dump({"version": 1, "tool": "bin/vh check", "video": "out/film.mp4", "t": time.time() + 2, "at": "now", "exit": 0, "verdict": "pass",
               "counts": {"fail": 0, "warn": 0, "info": 0}, "findings": [], **f}, open(rec, "w"))
st = os.stat(film)
got = []
for f in ({"size": st.st_size, "mtime_ns": st.st_mtime_ns}, {"size": st.st_size + 1, "mtime_ns": st.st_mtime_ns},
          {"size": st.st_size, "mtime_ns": st.st_mtime_ns + 1}, {}):
    write(**f); got.append(listing()["v2"]["check"] is not None)
write(size=st.st_size, mtime_ns=st.st_mtime_ns)
subprocess.run([sys.executable, "tools/versions.py", "use", v, "v1"], capture_output=True)   # v2 is kept, its record with it
kept = listing()["v2"]
got.append(kept["state"] == "kept" and kept["check"] is not None)
kr = os.path.join(v, kept["check"]["record"]); j = json.load(open(kr)); j["size"] += 1; json.dump(j, open(kr, "w"))
got.append(listing()["v2"]["check"] is None)
subprocess.run([sys.executable, "tools/versions.py", "use", v, "v2"], capture_output=True)   # as it was
sys.exit(0 if got == [True, False, False, True, True, True] else 1)
