import json, os, subprocess, sys
t = sys.argv[1]
stub = os.path.join(t, "stub"); os.makedirs(stub)
def gx():
    r = subprocess.run([sys.executable, "tools/doctor.py", "--json"], capture_output=True, text=True, encoding="utf-8", env={"PATH": stub, "HOME": t, "OVH_KEYSTORE": "none"})
    return {m["name"]: m for m in json.loads(r.stdout)["modules"]}["manimgx"]
def put(name, body):
    f = os.path.join(stub, name)
    open(f, "w").write("#!/bin/sh\n" + body + "\n"); os.chmod(f, 0o755)
m = gx()
ok = m["state"] == "missing" and not m["required"] and "uv tool install --python 3.13 manimgx==0.1.1" in (m["install"] or "")
put("manimgx", "echo 'manimgx 0.1.1'"); m1 = gx()   # no uv, no ffmpeg
put("uv", "echo 'uv 0.9.0'"); put("ffprobe", "echo 'ffprobe version 7.1'")
put("ffmpeg", 'case "$1" in -version) echo "ffmpeg version 7.1" ;; *) echo " V....D libx264  libx264 H.264" ;; esac')
put("manimgx", "echo 'manimgx 0.1.0'"); m2 = gx()
put("manimgx", "echo 'manimgx 0.1.1'"); m3 = gx()
ok = ok and m1["state"] == "incomplete" and "needs uv" in m1["note"] and "needs ffmpeg" in m1["note"]
ok = ok and m2["state"] == "outdated" and "0.1.1" in m2["note"] and m3["state"] == "ok" and m3["version"] == "0.1.1"
sys.exit(0 if ok else 1)
