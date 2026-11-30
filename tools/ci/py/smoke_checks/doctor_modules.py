import json, os, shutil, subprocess, sys
sh, t = sys.argv[1:3]
stub, rec = os.path.join(t, "stub"), os.path.join(t, "rec")
os.makedirs(stub); os.makedirs(rec)
for name, body in (("node", "echo v18.19.0"), ("ffmpeg", "echo 'ffmpeg version 7.1 Copyright (c) the FFmpeg developers'"),
                   ("yt-dlp", "echo 2020.01.01"), ("uv", 'case "$1" in run) exit 1 ;; esac; echo "uv 0.9.0"')):
    with open(os.path.join(stub, name), "w") as f:
        f.write("#!/bin/sh\n" + body + "\n")
    os.chmod(os.path.join(stub, name), 0o755)
keys = {"GEMINI_API_KEY": "ciK7Hq2Zt9Lm4Wp8Rs3Vb6Xy0Jg", "MINIMAX_API_KEY": "ciQ1Wz5Nx8Pc3Kd7Lf2Hm6Gy4Tq",
        "DASHSCOPE_API_KEY": "ciT4Yb9Rg2Vs6Jn1Uk5Ep8Dw3Zc"}
env = {"PATH": stub, "HOME": t, "HF_HOME": os.path.join(t, "hf"), **keys}
doc = lambda *a: subprocess.run([sys.executable, "tools/doctor.py", *a], capture_output=True, text=True, encoding="utf-8", env=env)
bad, outs = [], []
j = doc("--json"); outs += [j.stdout, j.stderr]
d = json.loads(j.stdout)
m = {x["name"]: x for x in d["modules"]}
if list(m) != [x["name"] for x in json.load(open("tools/modules.json", encoding="utf-8"))["modules"]]:
    bad.append("doctor --json does not list the table's modules in its order")
want = {"node": "outdated", "ffmpeg": "incomplete", "yt-dlp": "outdated", "python-packages": "missing", "gemini": "ok",
        "minimax": "ok", "elevenlabs": "no_key", "chrome": "missing"}
got = {k: m[k]["state"] for k in want}
if got != want:
    bad.append(f"doctor's states: {got}")
if "22 or newer" not in m["node"]["note"] or "libx264" not in m["ffmpeg"]["note"] or "ffprobe" not in m["ffmpeg"]["note"] \
        or "days old" not in m["yt-dlp"]["note"] or m["yt-dlp"]["status"] != "used":
    bad.append(f"doctor's notes: {m['node']['note']!r}, {m['ffmpeg']['note']!r}, {m['yt-dlp']['note']!r}")
if m["gemini"]["keys"] != {"GEMINI_API_KEY": True} or m["elevenlabs"]["keys"] != {"ELEVENLABS_API_KEY": False} \
        or m["minimax"]["keys"] != {"MINIMAX_TOKEN_PLAN_KEY": False, "MINIMAX_API_KEY": True}:
    bad.append("doctor's keys are not set / not set as given")
if next(c for c in d["checks"] if c["name"] == "browser")["state"] != "missing" or any(x["probe"] for x in d["modules"]):
    bad.append("no browser was found, and nothing is probed without --probe")
txt = doc(); outs += [txt.stdout, txt.stderr]
if txt.returncode or "\033[31m✗\033[0m node  18.19.0" not in txt.stdout:
    bad.append(f"doctor's text: exit {txt.returncode}, no ✗ for the old node")
bodies = {"gemini.json": {"models": [{"name": "models/" + n} for n in ("gemini-3.8-flash-tts", "gemini-3.8-flash-lite-tts", "gemini-3.5-transcribe",
                                                                       "gemini-nano-banana-2.1", "gemini-3-pro-image", "lyria-3.5")]},
          "minimax.json": {"base_resp": {"status_code": 1004, "status_msg": "login fail"}},
          "dashscope.json": {"error": {"message": "Incorrect API key provided: " + keys["DASHSCOPE_API_KEY"][:9] + "**********"
                                       + keys["DASHSCOPE_API_KEY"][-6:], "code": "invalid_api_key"}}}
for n, b in bodies.items():
    json.dump(b, open(os.path.join(rec, n), "w"))
json.dump({"v": 1, "responses": [
    {"url": "https://generativelanguage.googleapis.com/v1beta/models?pageSize=1000", "status": 200, "headers": {}, "body": "gemini.json"},
    {"url": "https://api.minimax.io/v1/get_voice", "status": 200, "headers": {}, "body": "minimax.json"},
    {"url": "https://dashscope.aliyuncs.com/compatible-mode/v1/models", "status": 401, "headers": {}, "body": "dashscope.json"}]},
    open(os.path.join(rec, "responses.json"), "w"))
p = doc("--json", "--probe", "--offline", rec); outs += [p.stdout, p.stderr]
pr = {x["name"]: x["probe"] for x in json.loads(p.stdout)["modules"] if x["probe"]}
if pr.get("gemini", {}).get("state") != "ok" or "6 models" not in pr["gemini"]["note"] \
        or pr.get("minimax", {}).get("state") != "failed" or "1004" not in pr["minimax"]["note"] or "MINIMAX_BASE_URL" not in pr["minimax"]["note"] \
        or pr.get("dashscope", {}).get("state") != "failed" or "HTTP 401 with DASHSCOPE_API_KEY (invalid_api_key)" != pr["dashscope"]["note"] \
        or pr.get("elevenlabs", {}).get("state") != "skipped":
    bad.append(f"doctor --probe from recordings: {pr}")
pt = doc("--probe", "--offline", rec); outs += [pt.stdout, pt.stderr]
import http.server, threading
sys.path.insert(0, "tools/assets")
from fetch import LocalServer   # (http.server's own bind, which asks socket.getfqdn, stalled 35 s on GitHub's macOS runners)
heard = []
class Next(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        heard.append(dict(self.headers)); self.send_response(200); self.end_headers(); self.wfile.write(b"{}")
    do_GET = do_POST
    def log_message(self, *a):
        pass
class First(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        self.send_response(302); self.send_header("Location", f"http://127.0.0.1:{nxt.server_address[1]}/v1/get_voice"); self.end_headers()
    do_GET = do_POST
    def log_message(self, *a):
        pass
nxt, first = LocalServer(("127.0.0.1", 0), Next), LocalServer(("127.0.0.1", 0), First)
for srv in (nxt, first):
    threading.Thread(target=srv.serve_forever, daemon=True).start()
live = subprocess.run([sys.executable, "tools/doctor.py", "--json", "--probe", "--only", "minimax,dashscope"], capture_output=True, text=True, encoding="utf-8",
                      env={"PATH": stub, "HOME": t, "OVH_KEYSTORE": "none", "HF_HOME": os.path.join(t, "hf"), "MINIMAX_API_KEY": keys["MINIMAX_API_KEY"],
                           "MINIMAX_BASE_URL": f"http://127.0.0.1:{first.server_address[1]}", "DASHSCOPE_API_KEY": keys["DASHSCOPE_API_KEY"],
                           "DASHSCOPE_BASE_URL": "http://example.invalid/api/v1"})
outs += [live.stdout, live.stderr]
for srv in (nxt, first):
    srv.shutdown()
lp = {x["name"]: x["probe"] for x in json.loads(live.stdout)["modules"] if x["probe"]}
if lp["minimax"]["state"] != "failed" or f"127.0.0.1:{nxt.server_address[1]}" not in lp["minimax"]["note"] or "not followed" not in lp["minimax"]["note"] or heard:
    bad.append(f"a redirect: {lp['minimax']}, the next host heard {len(heard)} request(s)")
if lp["dashscope"]["state"] != "failed" or "not an https address" not in lp["dashscope"]["note"]:
    bad.append(f"an http base address: {lp['dashscope']}")
if any(v[i:i + 6] in o for v in keys.values() for i in range(len(v) - 5) for o in outs):
    bad.append("six or more of a key's characters are in doctor's output")
sys.path.insert(0, "tools")
import datetime, doctor
table = json.load(open("tools/modules.json", encoding="utf-8"))
mod = {x["name"]: x for x in table["modules"]}
doctor.this_platform = lambda: "linux-x86_64"
q = doctor.check_module(mod["qwen3-tts"], {}, datetime.date.today())
if q["state"] != "unsupported" or "edge, gemini, minimax, dashscope or elevenlabs" not in q["note"]:
    bad.append(f"qwen3-tts off Apple Silicon: {q}")
fake = [{"name": "a"}, {"name": "b", "needs": {"programs": ["a"]}}, {"name": "c", "needs": {"programs": ["b"]}}]
res = doctor.apply_needs(fake, [{"state": "outdated", "note": ""}, {"state": "ok", "note": ""}, {"state": "ok", "note": "x"}])
if [r["state"] for r in res] != ["outdated", "incomplete", "incomplete"] or res[1]["note"] != "needs a (outdated)" or res[2]["note"] != "x · needs b (incomplete)":
    bad.append(f"needs.programs: {res}")
mod["hyperframes"]["needs"]["programs"].append("no-such-module")
if not any("no-such-module" in b for b in doctor.problems(table)):
    bad.append("the table's rules take a needs.programs that names no module")
bare = os.path.join(t, "bare")
os.makedirs(bare)
for d in ("/bin", "/usr/bin"):
    for n in sorted(os.listdir(d)):
        if not n.startswith("python") and not os.path.lexists(os.path.join(bare, n)):
            os.symlink(os.path.join(d, n), os.path.join(bare, n))
shell = shutil.which(sh) if os.sep not in sh else sh
for args in ([], ["--json"]):
    r = subprocess.run([shell, "bin/vh", "doctor", *args], capture_output=True, text=True, encoding="utf-8", env={"PATH": stub + os.pathsep + bare, "HOME": t, "OVH_KEYSTORE": "none"})
    ok_ = r.returncode == 0 and (json.loads(r.stdout)["modules"][1] == {"name": "node", "state": "outdated", "note": "v18.19.0 (22 or newer needed)"} if args
                                 else all(w in r.stdout for w in ("python3  not found", "node  v18.19.0 (22 or newer needed)", "ffmpeg", "uv  uv 0.9.0", "git", "chrome", "needs python3")))
    if not ok_:
        bad.append(f"doctor {' '.join(args)} without python3: exit {r.returncode}, {r.stdout[:300]!r} {r.stderr[-200:]!r}")
for args, via in ((["--bogus"], "bin/vh"), (["--offline", rec], "bin/vh"), (["--probe", "--offline", os.path.join(t, "none")], "doctor.py")):
    r = subprocess.run([sh, "bin/vh", "doctor", *args] if via == "bin/vh" else [sys.executable, "tools/doctor.py", *args],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 2 or r.stdout or not r.stderr:
        bad.append(f"doctor {' '.join(args)}: exit {r.returncode}")
r = subprocess.run([sh, "bin/vh", "doctor", "--json"], capture_output=True, text=True, encoding="utf-8")
try:
    here = [x["name"] for x in json.loads(r.stdout)["modules"]]
except ValueError:
    here = None
if r.returncode or here != list(m):
    bad.append(f"bin/vh doctor --json on this machine: exit {r.returncode}, {r.stderr[-200:]!r}")
print("\n".join(bad))
sys.exit(1 if bad else 0)
