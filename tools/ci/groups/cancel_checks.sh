# shellcheck shell=bash

cancel_checks() {   # bin/vh cancel on commands a stand-in keeps busy (no network, no paid call): Ctrl-C's way, TERM's way when SIGINT is
  # ignored, a tool bin/vh exec'd into, what it must not touch (a pid of another program or another time, a copy of the folder, a forged id), ps that fails; the progress lines
  # of proxy, thumbs, deliver and tts; a real render and patch when there is a Chrome
  local t p a rc b c d pid
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); t=$(cd "$t" && pwd); p="$t/p"
  cp -R tools/fixtures/review/zh "$p"; mkdir -p "$t/stub" "$p/audio"; : > "$p/audio/mix.wav"
  printf '#!/bin/sh\np=""\ntrap '\''kill "$p" 2>/dev/null; exit 130'\'' INT\ntrap '\''kill "$p" 2>/dev/null; exit 143'\'' TERM\nsleep 60 &\np=$!\n: > "$UVMARK"\nwait "$p"\n' > "$t/stub/uv"; chmod +x "$t/stub/uv"
  a=$(python3 - "$VH_BASH" "$ROOT" "$p" "$t" <<'PY' 2>&1
import json, os, re, shutil, signal, subprocess, sys, time
sh, root, p, t = sys.argv[1:]
vh = [sh, f"{root}/bin/vh"]
log = f"{p}/.ovh/activity.jsonl"
mark, env = f"{t}/started", dict(os.environ, PATH=f"{t}/stub:{os.environ['PATH']}", UVMARK=f"{t}/started")
bad = []
def start(*args, until=mark, ignore_int=False):
    if os.path.exists(until): os.remove(until)
    def pre():
        os.setsid()
        if ignore_int: signal.signal(signal.SIGINT, signal.SIG_IGN)   # what & in a script does
    pr = subprocess.Popen([*vh, *args], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, preexec_fn=pre)
    for _ in range(1200):
        if os.path.exists(until) or pr.poll() is not None: break
        time.sleep(0.05)
    return pr
records = []
def cancel(*args, project=None):
    r = subprocess.run([*vh, "cancel", project or p, *args, "--json"], capture_output=True, text=True, env=env)
    rec = json.loads(r.stdout) if r.stdout.strip() else {}
    records.append(rec)
    return r.returncode, rec, r.stderr
def ended(pr):
    try: return pr.wait(10)
    except subprocess.TimeoutExpired:
        os.killpg(pr.pid, signal.SIGKILL); pr.wait(); return "still running"
def stub_alive():
    return subprocess.run(["pgrep", "-f", f"{t}/stub/uv"], capture_output=True).returncode == 0
def runs():
    return json.loads(subprocess.run([*vh, "activity", p, "--json"], capture_output=True, text=True).stdout)["runs"]
def ends(run):
    return [json.loads(x) for x in open(log, encoding="utf-8") if '"end"' in x and json.loads(x).get("run") == run and json.loads(x)["event"] == "end"]
# a command bin/vh waits on, SIGINT reaching it: the tree stops as at a Ctrl-C, bin/vh writes the end, once; it reads as cancelled, not gone
pr = start("qa", f"{p}/audio/mix.wav")
rc, rec, err = cancel()
r = (rec.get("runs") or [{}])[0]
ex = ended(pr)
one = next((x for x in runs() if x["cmd"] == "qa"), {})
if not (rc == 0 and rec.get("cancelled") == 1 and r.get("state") == "cancelled" and r.get("signal") == "SIGINT" and r.get("exit") == 130 and ex in (-2, 130) and not stub_alive()
        and one.get("state") == "failed" and one.get("cancelled") is True and one.get("exit") == 130 and len(ends(one["run"])) == 1 and ends(one["run"])[0].get("cancelled") is True
        and "nothing is kept" in err and not os.path.exists(f"{p}/.ovh/cancel")):
    bad.append(f"under bash, SIGINT: exit {rc}, {r}, ended {ex}, stand-in alive {stub_alive()}, run {one}, stderr {err[-200:]!r}")
# SIGINT ignored, as for a command started with & from a script: SIGTERM after the wait; bash goes at once, so the end line is written here
pr = start("qa", f"{p}/audio/mix.wav", ignore_int=True)
t0 = time.time()
rc, rec, err = cancel("--timeout", "1")
r = (rec.get("runs") or [{}])[0]
ex = ended(pr)
one = [x for x in runs() if x["cmd"] == "qa"][-1]
if not (rc == 0 and r.get("state") == "cancelled" and r.get("signal") == "SIGTERM" and r.get("exit") == 143 and ex == -15 and not stub_alive() and time.time() - t0 < 20
        and one.get("state") == "failed" and one.get("cancelled") is True and one.get("exit") == 143):
    bad.append(f"SIGINT ignored: exit {rc}, {r}, ended {ex}, stand-in alive {stub_alive()}, run {one}")
# a run that is over, named: said, nothing done; part of an id does; an unknown one is an error
rc, rec, err = cancel(one["run"][-6:])
if not (rc == 0 and rec["runs"][0]["state"] == "not_running"):
    bad.append(f"a run that is over: exit {rc}, {rec}")
r2 = subprocess.run([*vh, "cancel", p, "nope-1", "--json"], capture_output=True, text=True)
if r2.returncode != 2 or json.loads(r2.stdout or "{}").get("error", {}).get("code") != "not_found":
    bad.append(f"an unknown run: exit {r2.returncode}, {r2.stdout[:200]}")
# not started by this log: a pid of another time, untouched, and the run reads as gone from then on; a pid of its time that is another program, untouched, and no line: it may be running
sl = subprocess.Popen(["sleep", "30"], start_new_session=True)
real = os.path.realpath(p)
def line(**rec):
    with open(log, "a", encoding="utf-8") as f: f.write(json.dumps(dict({"v": 1}, **rec)) + "\n")
def over(*ids):
    for x in ids: line(event="end", run=x, t=time.time(), cmd="x", exit=0, duration=0)
line(event="start", run="1-a", t=time.time() - 3600, cmd="render", args=[], cwd="/x", pid=sl.pid, project=real)
rc, rec, err = cancel()
r = next((x for x in rec.get("runs", []) if x["run"] == "1-a"), {})
one = next(x for x in runs() if x["run"] == "1-a")
if not (rc == 0 and r.get("state") == "not_that_process" and "another time" in (r.get("why") or "") and sl.poll() is None and one["state"] == "gone"):
    bad.append(f"a pid of another time: exit {rc}, {r}, sleep {sl.poll()}, run {one}")
line(event="start", run="1-o", t=time.time(), cmd="render", args=[], cwd="/x", pid=sl.pid, project=real)
rc, rec, err = cancel()
r = next((x for x in rec.get("runs", []) if x["run"] == "1-o"), {})
one = next(x for x in runs() if x["run"] == "1-o")
if not (rc == 1 and r.get("state") == "not_confirmed" and "command line" in (r.get("why") or "") and sl.poll() is None and one["state"] == "running" and not r.get("signal")):
    bad.append(f"a pid of its time that is another program: exit {rc}, {r}, sleep {sl.poll()}, run {one}")
over("1-o")
sl.kill(); sl.wait()
# a real bin/vh, but another time's: a reused pid; named, the exit status says it was not stopped
pr = start("qa", f"{p}/audio/mix.wav")
own = [x for x in runs() if x["cmd"] == "qa"][-1]
line(event="start", run="1-b", t=time.time() - 3600, cmd="qa", args=[], cwd="/x", pid=pr.pid, project=real)
rc, rec, err = cancel("1-b")
r = (rec.get("runs") or [{}])[0]
if not (rc == 1 and r.get("state") == "not_that_process" and pr.poll() is None and stub_alive()):
    bad.append(f"a pid of another time: exit {rc}, {r}, process {pr.poll()}")
# another bin/vh command at its time; an older start line, which says no project: nothing is sent, and nothing written
line(event="start", run="1-c", t=own["start"], cmd="render", args=[], cwd="/x", pid=pr.pid, project=real)
rc, rec, err = cancel("1-c")
r = (rec.get("runs") or [{}])[0]
if not (rc == 1 and r.get("state") == "not_confirmed" and pr.poll() is None and stub_alive() and next(x for x in runs() if x["run"] == "1-c")["state"] == "running"):
    bad.append(f"another bin/vh command at its time: exit {rc}, {r}, process {pr.poll()}")
over("1-c")
line(event="start", run="1-d", t=own["start"], cmd="qa", args=[], cwd="/x", pid=pr.pid)
rc, rec, err = cancel("1-d")
r = (rec.get("runs") or [{}])[0]
if not (rc == 1 and r.get("state") == "not_confirmed" and "older" in (r.get("why") or "") and pr.poll() is None and stub_alive() and next(x for x in runs() if x["run"] == "1-d")["state"] == "running"):
    bad.append(f"an older start line: exit {rc}, {r}, process {pr.poll()}")
over("1-d")
# a run's id that would name a file elsewhere, relative or absolute: nothing is written or deleted there, nothing is sent
victim, victim2 = f"{t}/victim.txt", f"{t}/victim2.txt"
for v in (victim, victim2):
    with open(v, "w") as f: f.write("precious\n")
for x in (os.path.relpath(victim, f"{p}/.ovh/cancel"), victim2):
    line(event="start", run=x, t=own["start"], cmd="qa", args=[], cwd="/x", pid=pr.pid, project=real)
    rc, rec, err = cancel(x)
    r = (rec.get("runs") or [{}])[0]
    if not (rc == 1 and r.get("state") == "not_confirmed" and pr.poll() is None and stub_alive()):
        bad.append(f"a run's id that is a path: exit {rc}, {r}, process {pr.poll()}")
    over(x)
if open(victim).read() != "precious\n" or open(victim2).read() != "precious\n":
    bad.append("a run's id that is a path: the file it names was touched")
# a copy of the folder, made while the run is on: its log has the run, and cancel there stops nothing and writes nothing about it
copy = f"{t}/p-copy"
shutil.copytree(p, copy)
before = open(f"{copy}/.ovh/activity.jsonl").read()
rc, rec, err = cancel(project=copy)
r = next((x for x in rec.get("runs", []) if x["run"] == own["run"]), {})
written = [json.loads(x) for x in open(f"{copy}/.ovh/activity.jsonl").read()[len(before):].splitlines() if json.loads(x).get("run") == own["run"]]
rc2, rec2, _ = cancel(own["run"], project=copy)
if not (rc == 0 and rc2 == 1 and r.get("state") == "not_that_process" and "copy" in (r.get("why") or "") and pr.poll() is None and stub_alive() and not written):
    bad.append(f"a copy of the folder: exit {rc}, {rc2}, {r}, process {pr.poll()}, written {written}")
# the mark is not written through a link: a link in its place stays a link's worth, the file it leads to as it was
os.makedirs(f"{p}/.ovh/cancel"); os.symlink(victim, f"{p}/.ovh/cancel/{own['run']}")
rc, rec, err = cancel()   # (the real one goes)
if ended(pr) not in (-2, 130) or stub_alive() or open(victim).read() != "precious\n":
    bad.append(f"after it, the real run: {rec}, {open(victim).read()!r}")
# ./vh, from bin/: bin/vh all the same
if os.path.exists(mark): os.remove(mark)
pr = subprocess.Popen([sh, "./vh", "qa", f"{p}/audio/mix.wav"], cwd=f"{root}/bin", env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
for _ in range(1200):
    if os.path.exists(mark) or pr.poll() is not None: break
    time.sleep(0.05)
rc, rec, err = cancel()
r = (rec.get("runs") or [{}])[0]
if not (rc == 0 and r.get("state") == "cancelled" and ended(pr) in (-2, 130) and not stub_alive()):
    bad.append(f"./vh: exit {rc}, {r}, process {pr.poll()}")
# a tool bin/vh exec's into that is not named after its command: music's lyria.py (a stand-in: no paid call)
os.makedirs(f"{t}/fake/tools/audio")
with open(f"{t}/fake/tools/audio/lyria.py", "w") as f: f.write("import sys, time\nopen(sys.argv[1], 'w').close()\ntime.sleep(60)\n")
for cmd, argv in (("music", [sys.executable, f"{t}/fake/tools/audio/lyria.py", mark, "--provider", "lyria"]),):
    if os.path.exists(mark): os.remove(mark)
    pr = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(600):
        if os.path.exists(mark) or pr.poll() is not None: break
        time.sleep(0.05)
    line(event="start", run=f"1-{cmd}", t=time.time(), cmd=cmd, args=[], cwd="/x", pid=pr.pid, project=real)
    rc, rec, err = cancel()
    r = next((x for x in rec.get("runs", []) if x["run"] == f"1-{cmd}"), {})
    ex = ended(pr)
    one = next(x for x in runs() if x["run"] == f"1-{cmd}")
    if not (rc == 0 and r.get("state") == "cancelled" and r.get("signal") == "SIGINT" and ex != "still running" and one["state"] == "failed" and one["cancelled"] is True):
        bad.append(f"{cmd}'s tool: exit {rc}, {r}, ended {ex}, run {one}")
# ps that fails: at the first look nothing is sent and nothing written; in the middle of the wait, no end line for what is alive, and it ends as still_running
sys.path.insert(0, f"{root}/tools")
import cancel as C
ps_real = shutil.which("ps")
os.makedirs(f"{t}/psshim"); os.makedirs(f"{t}/stub2")
with open(f"{t}/psshim/ps", "w") as f:
    f.write(f'#!/bin/sh\nn=$(cat "$PSCOUNT"); echo $((n + 1)) > "$PSCOUNT"\nif [ "$n" -ge "$PSOK" ] || [ -e "$GOTINT" ]; then exit 1; fi\nexec {ps_real} "$@"\n')
with open(f"{t}/stub2/uv", "w") as f:
    f.write("#!/bin/sh\ntrap ': > \"$GOTINT\"' INT\n: > \"$UVMARK\"\nwhile :; do sleep 0.05; done\n")
os.chmod(f"{t}/psshim/ps", 0o755); os.chmod(f"{t}/stub2/uv", 0o755)
def quick(ok, *args, path=None):
    """bin/vh cancel with 0.5 s after SIGTERM, under a ps that fails after `ok` calls, or once GOTINT is there."""
    open(f"{t}/ps-count", "w").write("0")
    code = f"import sys; sys.path.insert(0, {root + '/tools'!r}); import cancel, jsonerr; cancel.AFTER_TERM = 0.5; sys.exit(jsonerr.guard(lambda: cancel.main(sys.argv[1:])))"
    r = subprocess.run([sys.executable, "-c", code, p, "--json", *args], capture_output=True, text=True, env=dict(env, PATH=f"{t}/psshim:{os.environ['PATH']}", PSCOUNT=f"{t}/ps-count", PSOK=str(ok), GOTINT=f"{t}/got-int"))
    rec = json.loads(r.stdout) if r.stdout.strip() else {}
    records.append(rec)
    return r.returncode, rec, r.stderr
pr = start("qa", f"{p}/audio/mix.wav")
own = [x for x in runs() if x["cmd"] == "qa"][-1]
rc, rec, err = quick(1, "--timeout", "1")
r = (rec.get("runs") or [{}])[0]
one = next(x for x in runs() if x["run"] == own["run"])
if not (rc == 1 and r.get("state") == "still_running" and r.get("signal") is None and pr.poll() is None and stub_alive() and one["state"] == "running" and not os.path.exists(f"{p}/.ovh/cancel")):
    bad.append(f"ps that fails at the first look: exit {rc}, {r}, process {pr.poll()}, run {one}")
rc, rec, err = cancel()
if rc != 0 or ended(pr) not in (-2, 130) or stub_alive():
    bad.append(f"after ps that failed at the first look: exit {rc}, {rec}")
env2 = dict(env, PATH=f"{t}/stub2:{os.environ['PATH']}", GOTINT=f"{t}/got-int")
if os.path.exists(mark): os.remove(mark)
pr = subprocess.Popen([*vh, "qa", f"{p}/audio/mix.wav"], env=env2, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
for _ in range(1200):
    if os.path.exists(mark) or pr.poll() is not None: break
    time.sleep(0.05)
own = [x for x in runs() if x["cmd"] == "qa"][-1]
rc, rec, err = quick(100000, "--timeout", "1")
r = (rec.get("runs") or [{}])[0]
one = next(x for x in runs() if x["run"] == own["run"])
if not (rc == 1 and r.get("state") == "still_running" and r.get("signal") == "SIGINT" and pr.poll() is None and one["state"] == "running" and not ends(own["run"]) and os.path.exists(f"{p}/.ovh/cancel/{own['run']}")):
    bad.append(f"ps that fails in the middle of the wait: exit {rc}, {r}, process {pr.poll()}, run {one}, ends {ends(own['run'])}")
os.killpg(pr.pid, signal.SIGKILL); pr.wait()
subprocess.run(["pkill", "-9", "-f", f"{t}/stub2/uv"], capture_output=True)
os.remove(f"{t}/got-int")
one = next(x for x in runs() if x["run"] == own["run"])
rc, rec, err = cancel()
if one["state"] != "gone" or os.path.exists(f"{p}/.ovh/cancel"):
    bad.append(f"the mark of a run that is over: {one}, {os.listdir(p + '/.ovh')}")
# a tool in a step that takes no signal: still_running, the mark stays; it ends by itself, and its end line says cancelled
with open(f"{t}/fake/tools/slow.py", "w") as f:
    f.write(f"import os, signal, sys, time\nsys.path.insert(0, {root + '/tools'!r})\nimport activity\nsignal.signal(signal.SIGINT, signal.SIG_IGN); signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
            f"os.environ['OVH_ACTIVITY_PID'] = str(os.getpid())\nopen(sys.argv[1], 'w').close()\ndef main():\n    while not os.path.exists(sys.argv[2]): time.sleep(0.05)\n    return 130\nsys.exit(activity.exiting(main))\n")
if os.path.exists(mark): os.remove(mark)
pr = subprocess.Popen([sys.executable, f"{t}/fake/tools/slow.py", mark, f"{t}/slow-may-end"], env=dict(env, OVH_ACTIVITY_LOG=log, OVH_ACTIVITY_RUN="1-slow", OVH_ACTIVITY_CMD="slow", OVH_ACTIVITY_T0=str(time.time())), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
for _ in range(600):
    if os.path.exists(mark) or pr.poll() is not None: break
    time.sleep(0.05)
line(event="start", run="1-slow", t=time.time(), cmd="slow", args=[], cwd="/x", pid=pr.pid, project=real)
rc, rec, err = quick(100000, "--timeout", "0.5")
r = (rec.get("runs") or [{}])[0]
if not (rc == 1 and r.get("state") == "still_running" and r.get("signal") == "SIGTERM" and pr.poll() is None and os.path.exists(f"{p}/.ovh/cancel/1-slow") and "kill -9" in (r.get("why") or "")):
    bad.append(f"a tool in a step that takes no signal: exit {rc}, {r}, process {pr.poll()}")
open(f"{t}/slow-may-end", "w").close()
ex = ended(pr)
one = next(x for x in runs() if x["run"] == "1-slow")
if not (ex == 130 and one["state"] == "failed" and one["cancelled"] is True and one["exit"] == 130):
    bad.append(f"a tool in a step that takes no signal, after it: ended {ex}, run {one}")
cancel()
# each command bin/vh exec's into is known: the table of what its pid's command line looks like, and bin/vh's exec lines against it
for cmd, cl in (("render", "node /r/tools/film/render.mjs --browser b p"), ("frames", "node /r/tools/film/frames.mjs p"), ("patch", "node /r/tools/film/patch.mjs f"), ("determinism", "node /r/tools/film/determinism.mjs p"), ("cues", "node /r/tools/film/cues.mjs p"), ("fonts", "node /r/tools/film/fonts.mjs p"),
                ("textcheck", "node /r/tools/textcheck/textcheck.mjs p"), ("gate", "/usr/bin/python3 /r/tools/gate.py p 1"), ("desk", "python3 /r/tools/desk/desk.py p"), ("studio", "python3 /r/tools/desk/studio.py demo"), ("music", "/opt/x/Python /r/tools/audio/lyria.py p --provider lyria"), ("music", "bash /r/bin/vh music p"),
                ("style", "/bin/bash /r/bin/vh style x"), ("qa", "/bin/bash /r/bin/vh qa x"), ("qa", "/bin/bash ./vh qa x"), ("qa", "bash vh qa x")):
    if not C.is_ours(cmd, cl):
        bad.append(f"is_ours: {cmd}, {cl}")
for cmd, cl in (("render", "bash /r/bin/vh qa /p/render/x"), ("qa", "sleep 30"), ("", "bash /r/bin/vh qa"), ("music", "python3 /r/tools/audio/music.py p"), ("style", "bash /r/bin/vh qa x"), ("render", "node /elsewhere/render.mjs")):
    if C.is_ours(cmd, cl):
        bad.append(f"is_ours, not: {cmd}, {cl}")
known = {"doctor.py", "settings.py", "textcheck.mjs", "$tool.mjs", "activity.py", "know.py", "status.py", "projects.py", "gate.py", "desk.py", "studio.py", "render.sh", "resolved.py", "lyria.py", "tts.py", "pace.py", "$1.mjs", "commands.py", "artifacts.py", "words.py", "version.py", "studio_link.py"}   # (studio and version are not logged: no run of theirs to cancel)
for m in re.finditer(r'\bexec\s+(?:python3|node)?\s*"?\$(?:ROOT|sw)/([^"\s]+)', open(f"{root}/bin/vh", encoding="utf-8").read()):
    if m.group(1).rsplit("/", 1)[-1] not in known:
        bad.append(f"bin/vh exec's into {m.group(1)}: say in tools/cancel.py's EXEC what its pid's command line is (a command not named after its tool), and add it here")
# a process that goes before anything is sent, and says nothing: no cancel of it, and it reads as gone
real_process = C.process
answers = iter([("S", 1000.0, "bash /r/bin/vh qa x")])
C.process = lambda pid: next(answers, None)
r = C.stop(p, {"run": "1-x", "pid": 99999, "cmd": "qa", "start": 1000.0, "project": real}, 0.1)
C.process = real_process
one = next((x for x in runs() if x["run"] == "1-x"), {})
if not (r["state"] == "not_that_process" and r["signal"] is None and one.get("state") == "gone" and not one.get("cancelled")):
    bad.append(f"a process that went first: {r}, {one}")
# the mark as a class: only an id bin/vh writes names a file; a folder that is a link is not written through
try:
    C.Mark(p, "../x"); bad.append("Mark took ../x")
except ValueError:
    pass
os.makedirs(f"{t}/lm/.ovh"); os.makedirs(f"{t}/elsewhere"); os.symlink(f"{t}/elsewhere", f"{t}/lm/.ovh/cancel")
C.Mark(f"{t}/lm", "1-1").set(130)
if os.listdir(f"{t}/elsewhere"):
    bad.append(f"the mark went through a folder that is a link: {os.listdir(f'{t}/elsewhere')}")
# a tool that failed on its way out under the mark, and one that ended well: the writers' rule
sys.path.insert(0, f"{root}/tools")
import activity, schemalite
sch = schemalite.load(f"{root}/tools/schemas/output/cancel.schema.json")
for said in records:
    wrong = schemalite.problems(sch, said) + schemalite.undeclared(sch, said)
    if wrong:
        bad.append(f"the record against its schema: {wrong[:4]}")
os.makedirs(f"{p}/.ovh/cancel", exist_ok=True); open(f"{p}/.ovh/cancel/9-z", "w").write("143\n")
got = [activity.cancelling(log, "9-z", 1), activity.cancelling(log, "9-z", 130), activity.cancelling(log, "9-z", 0), activity.cancelling(log, "9-y", 1)]
if got != [(143, True), (130, True), (0, False), (1, False)]:
    bad.append(f"cancelling: {got}")
os.remove(f"{p}/.ovh/cancel/9-z"); os.rmdir(f"{p}/.ovh/cancel")
print("; ".join(bad) or "ok")
PY
  )
  [ "$a" = ok ] && ok "cancel: a command under bash stops as at a Ctrl-C, or by SIGTERM when SIGINT is ignored (the end line written for it); a tool bin/vh exec'd into writes its own, not-named-after-it ones too; each end line says cancelled, 130 or 143, not gone; a desk only by name. Not touched: a pid of another time (gone), another command at its time, an older start line and a run's id that is a path (not confirmed), a copy of the folder; ps that fails writes nothing, and a tool that takes no signal keeps its mark" \
    || bad "bin/vh cancel: $(printf '%s' "$a" | tail -c 1500)"
  # no project, no film: the error's shape; with nothing running, exit 0
  a=$(vh cancel nope --json 2>/dev/null); rc=$?
  b=$(vh cancel "$p" 2>&1); c=$?
  case "$rc:$c:$a:$b" in 2:0:*'"code": "no_project"'*:*"nothing is running"*) ok "cancel: no project is exit 2 in the error's shape; nothing running is exit 0, and said" ;;
    *) bad "bin/vh cancel with nothing to do: exit $rc, $c: $a | $b" ;; esac
  # the progress lines: at a low rate, the first and the last always; proxy, thumbs and deliver on a real film; tts through a stand-in provider, and what a stop keeps
  a=$(python3 - <<'PY' 2>&1
import json, os, sys, tempfile
sys.path.insert(0, "tools")
os.environ.update(OVH_ACTIVITY_RUN="1-1", OVH_ACTIVITY_CMD="x")
d = tempfile.mkdtemp(); log = os.environ["OVH_ACTIVITY_LOG"] = f"{d}/a.jsonl"
import activity
now = [0.0]
tick = activity.Progress(100, "frames", every=5, clock=lambda: now[0], **{"pass": 1})
said = []
for t, done in ((0, 0), (1, 1), (2, 2), (5.1, 3), (5.2, 3), (6, 4), (6.1, 100)):
    now[0] = t
    tick(done)
rows = [json.loads(x) for x in open(log)]
ok = [r["done"] for r in rows] == [0, 3, 100] and all(r["total"] == 100 and r["unit"] == "frames" and r["pass"] == 1 and len(json.dumps(r)) < 200 for r in rows)
print("ok" if ok else rows)
PY
  )
  [ "$a" = ok ] && ok "activity.Progress: a line at most every several seconds, the first and the one that reaches the total always, each small" || bad "activity.Progress: $a"
  # what ffmpeg's -progress says, report by report (a stand-in): frame and out_time_us or out_time_ms in microseconds, a report at each progress= line; its stderr kept; stopped by an exception, it goes too
  mkdir -p "$t/ff"
  printf '#!/bin/sh\nprintf "frame=1\\nout_time_us=500000\\nprogress=continue\\nframe=2\\nout_time_ms=1000000\\ndrop_frames=0\\nprogress=continue\\nframe=N/A\\nout_time_us=-5\\nprogress=end\\n"\necho "a warning" >&2\nexit 3\n' > "$t/ff/fake"; chmod +x "$t/ff/fake"
  printf '#!/bin/sh\nprintf "frame=1\\nprogress=continue\\n"\nexec sleep 30\n' > "$t/ff/hang"; chmod +x "$t/ff/hang"
  a=$(python3 - "$t" <<'PY' 2>&1
import os, sys
sys.path.insert(0, "tools")
import activity
t = sys.argv[1]
got = []
rc, err = activity.follow_ffmpeg([f"{t}/ff/fake", "x"], lambda f, s: got.append((f, s)))
bad = []
if not (rc == 3 and "a warning" in err and got == [(1, 0.5), (2, 1.0), (2, 0.0)]):
    bad.append(f"{rc}, {err!r}, {got}")
class Stop(Exception):
    pass
def tick(f, s):
    raise Stop
try:
    activity.follow_ffmpeg([f"{t}/ff/hang"], tick)
    bad.append("no exception")
except Stop:
    pass
print("; ".join(bad) or "ok")
PY
  )
  [ "$a" = ok ] && ok "activity.follow_ffmpeg: every report of -progress reaches the tick, with its frame and seconds; what ffmpeg says on stderr and its exit come back; stopped by an exception, it goes too" || bad "activity.follow_ffmpeg: $a"
  if command -v ffmpeg >/dev/null; then
    ffmpeg -nostdin -v error -f lavfi -i testsrc=s=160x90:r=10:d=2 -f lavfi -i sine=d=2 -pix_fmt yuv420p -c:a aac -shortest "$p/out/film.mp4"
    rm -f "$p/.ovh/activity.jsonl"
    vh proxy "$p/out/film.mp4" >/dev/null 2>&1; rc=$?
    vh thumbs "$p/out/film.mp4" --every 0.5 >/dev/null 2>&1; b=$?
    vh deliver "$p/out/film.mp4" --matrix bt709 --psnr off >/dev/null 2>"$t/deliver.err"; c=$?
    ffmpeg -nostdin -v error -f lavfi -i testsrc2=s=640x360:r=10:d=2 -f lavfi -i sine=d=2 -crf 1 -pix_fmt yuv420p -c:a aac -shortest "$p/out/hi.mp4"   # (over the ceiling: two passes)
    vh deliver "$p/out/hi.mp4" --matrix bt709 --max-gb 0.0002 --psnr off --out "$p/out/two.mp4" >/dev/null 2>>"$t/deliver.err"; d=$?
    a=$(python3 - "$p/.ovh/activity.jsonl" <<'PY' 2>&1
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
PY
    )
    if [ "$rc:$b:$c" = 0:0:0 ] && { [ "$d" = 0 ] || [ "$d" = 1 ]; } && [ "$a" = ok ]; then ok "progress: proxy (frames), thumbs (pictures) and deliver (percent, of its pass of passes) leave progress lines, from 0 to the whole"
    else bad "progress lines: exit $rc, $b, $c, $d: $(printf '%s' "$a" | tail -c 800) | $(tail -c 300 "$t/deliver.err")"; fi
    a=$(python3 - "$p" <<'PY' 2>&1
import importlib.util, json, os, signal, sys, wave
p = sys.argv[1]
sys.path.insert(0, "tools")
log = os.environ["OVH_ACTIVITY_LOG"] = f"{p}/.ovh/tts.jsonl"
os.environ.update(OVH_ACTIVITY_RUN="2-1", OVH_ACTIVITY_CMD="tts")
os.makedirs(f"{p}/.ovh", exist_ok=True)
with open(f"{p}/audio/script.txt", "w", encoding="utf-8") as f:
    f.write("@a 第一句话在这里。\n@b 第二句话也在。\n@c 第三句话。\n")
spec = importlib.util.spec_from_file_location("tts", "tools/audio/tts.py"); tts = importlib.util.module_from_spec(spec); spec.loader.exec_module(tts)
said = []
def fake(text, voice, out, tmp, lang, style):
    said.append(text)
    if len(said) == 3 and os.environ.get("STOP"):
        os.kill(os.getpid(), signal.SIGTERM)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"\1\0" * 4800)
    return None
tts.PROVIDERS["edge"] = fake
sys.argv = ["tts.py", p, "--provider", "edge", "--voice", "x", "--lang", "zh"]
try:
    tts.main()
except SystemExit as e:
    print("first run", e.code)
rows = [json.loads(x) for x in open(log, encoding="utf-8")]
done = [r["done"] for r in rows if r["event"] == "progress"]
os.environ["STOP"] = "1"; said.clear(); open(log, "w").close()
try:
    tts.entry()
except SystemExit as e:
    code = e.code
rows = [json.loads(x) for x in open(log, encoding="utf-8")]
kept = [r.get("kept") for r in rows if r["event"] == "note" and r.get("kept")]
# a stop in the middle of writing a line (a stand-in provider that leaves half a file): it does not pass for done, and --resume makes it again, whole
half = []
def half_then_stop(text, voice, out, tmp, lang, style):
    half.append(text)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"\1\0" * (480 if len(half) == 2 else 4800))
    if len(half) == 2 and os.environ.get("STOP2"):
        raise KeyboardInterrupt
    return None
tts.PROVIDERS["edge"] = half_then_stop
for f in os.listdir(f"{p}/audio/vo/zh"):
    os.remove(f"{p}/audio/vo/zh/{f}")
os.environ["STOP2"] = "1"; sys.argv = ["tts.py", p, "--provider", "edge", "--voice", "x", "--lang", "zh"]
try:
    tts.entry()
except SystemExit as e:
    code2 = e.code
line2 = os.path.exists(f"{p}/audio/vo/zh/02.wav")
left = [f for f in os.listdir(f"{p}/audio/vo/zh") if f.startswith(".")]
del os.environ["STOP2"]; half.clear(); sys.argv = ["tts.py", p, "--provider", "edge", "--voice", "x", "--lang", "zh", "--resume"]
try:
    tts.main()
except SystemExit as e:
    pass
resumed = list(half)
if code2 != 130 or line2 or left or len(resumed) != 2 or "第二句" not in resumed[0]:
    print("half a line:", code2, line2, left, resumed)
print("ok" if done and done[0] == 0 and done[-1] == 3 and code == 130 and kept and "2 of 3 line(s)" in kept[0] and "--resume" in kept[0] else [done, code, rows])
PY
    )
    case "$a" in *"half a line"*) bad "tts: half a line under --resume: $(printf '%s' "$a" | tail -c 500)" ;; *ok) ok "progress: tts says its lines done; stopped, it says what a resume has, and a line cut short does not pass for done" ;; *) bad "tts's progress and stop: $(printf '%s' "$a" | tail -c 800)" ;; esac
    # proxy and deliver stopped in the middle of an encode (a stand-in ffmpeg that starts its output and never ends): what they began goes, what was there stays
    mkdir -p "$t/hang"
    printf '#!/bin/sh\nfor a in "$@"; do last=$a; done\n: > "$last"\n: > "$HANGMARK"\nwhile :; do sleep 0.05; done\n' > "$t/hang/ffmpeg"; chmod +x "$t/hang/ffmpeg"
    a=$(python3 - "$VH_BASH" "$ROOT" "$p" "$t" <<'PY' 2>&1
import glob, json, os, signal, subprocess, sys, time
sh, root, p, t = sys.argv[1:]
vh = [sh, f"{root}/bin/vh"]
mark, env = f"{t}/hanging", dict(os.environ, PATH=f"{t}/hang:{os.environ['PATH']}", HANGMARK=f"{t}/hanging")
bad = []
film = f"{p}/out/film.mp4"
before = open(film, "rb").read()
for cmd, args, left in (("proxy", [film, "--crf", "27"], f"{p}/out/proxy/.film.mp4.tmp.mp4"), ("deliver", [film, "--matrix", "bt709", "--psnr", "off", "--out", f"{p}/out/copy.mp4"], f"{p}/out/.copy.mp4.*")):
    if os.path.exists(mark): os.remove(mark)
    pr = subprocess.Popen([*vh, cmd, *args], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    for _ in range(1200):
        if os.path.exists(mark) or pr.poll() is not None: break
        time.sleep(0.05)
    r = subprocess.run([*vh, "cancel", p, "--json"], capture_output=True, text=True)
    rec = json.loads(r.stdout) if r.stdout.strip() else {}
    row = (rec.get("runs") or [{}])[0]
    try: ex = pr.wait(10)
    except subprocess.TimeoutExpired:
        os.killpg(pr.pid, signal.SIGKILL); pr.wait(); ex = "still running"
    hung = subprocess.run(["pgrep", "-f", f"{t}/hang/ffmpeg"], capture_output=True).returncode == 0
    if not (r.returncode == 0 and row.get("cmd") == cmd and row.get("state") == "cancelled" and row.get("exit") in (130, 143) and ex in (-2, -15, 130, 143) and not hung and not glob.glob(left) and open(film, "rb").read() == before):
        bad.append(f"{cmd}: exit {r.returncode}, {row}, ended {ex}, stand-in left {hung}, files left {glob.glob(left)}")
print("; ".join(bad) or "ok")
PY
    )
    [ "$a" = ok ] && ok "cancel: proxy and deliver stopped in the middle of an encode: ffmpeg goes, what they began goes, the film is as it was" || bad "cancel of proxy and deliver: $(printf '%s' "$a" | tail -c 800)"
    # thumbs --full stopped in the middle: the pictures that were there are all there, the record as it was, nothing left beside them
    vh thumbs "$p/out/film.mp4" --every 0.5 >/dev/null 2>&1
    a=$(python3 - "$VH_BASH" "$ROOT" "$p" "$t" <<'PY' 2>&1
import glob, hashlib, json, os, signal, subprocess, sys, time
sh, root, p, t = sys.argv[1:]
d = f"{p}/out/proxy/film.thumbs"
state = lambda: {f: hashlib.sha256(open(f, "rb").read()).hexdigest() for f in glob.glob(f"{d}/**", recursive=True) if os.path.isfile(f)}
before = state()
mark = f"{t}/hanging"
if os.path.exists(mark): os.remove(mark)
pr = subprocess.Popen([sh, f"{root}/bin/vh", "thumbs", f"{p}/out/film.mp4", "--every", "0.5", "--full"], env=dict(os.environ, PATH=f"{t}/hang:{os.environ['PATH']}", HANGMARK=mark), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
for _ in range(1200):
    if os.path.exists(mark) or pr.poll() is not None: break
    time.sleep(0.05)
r = subprocess.run([sh, f"{root}/bin/vh", "cancel", p, "--json"], capture_output=True, text=True)
rec = json.loads(r.stdout) if r.stdout.strip() else {}
row = (rec.get("runs") or [{}])[0]
try: ex = pr.wait(10)
except subprocess.TimeoutExpired:
    os.killpg(pr.pid, signal.SIGKILL); pr.wait(); ex = "still running"
left = [x for x in os.listdir(f"{p}/out/proxy") if ".thumbs." in x]
print("ok" if len(before) > 5 and state() == before and not left and r.returncode == 0 and row.get("state") == "cancelled" and ex in (-2, -15, 130, 143) else [len(before), len(state()), left, r.returncode, row, ex])
PY
    )
    [ "$a" = ok ] && ok "cancel: thumbs --full stopped in the middle: the pictures that were there are all there, the record as it was, nothing left beside them" || bad "cancel of thumbs --full: $(printf '%s' "$a" | tail -c 800)"
  else skip "progress lines of proxy, thumbs, deliver and tts" "needs ffmpeg"; fi
  # a real render, cancelled with chunks kept (its page hangs after half a second), and a real patch's progress
  if ! command -v ffmpeg >/dev/null; then skip "cancel of a real render, patch's progress" "needs ffmpeg"
  else
    mkdir -p "$t/r/out"; printf '# BRIEF\n- Effort: quick\n' > "$t/r/BRIEF.md"
    sed 's|frame(t) {|frame(t) { if (t > 0.2) return new Promise(() => {});|' tools/film/fixture/blur.html > "$t/r/film.html"
    "$VH_BASH" "$ROOT/bin/vh" render "$t/r/film.html" --gop 2 --workers 1 --frame-timeout 120 --no-estimate --out "$t/r/out/film.mp4" >/dev/null 2>"$t/r/err" & pid=$!
    for _ in $(seq 1 1800); do [ -s "$t/r/out/.film.mp4.parts/part0000.mp4" ] && break; kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done   # a chunk finished, the next ones on their way to the hang
    sleep 1
    if grep -q "needs a headless Chrome" "$t/r/err"; then no_chrome "cancel of a real render, patch's progress"; rm -rf "$t"; return; fi
    a=$(vh cancel "$t/r" --json 2>/dev/null); rc=$?
    wait "$pid" 2>/dev/null; c=$?
    for _ in $(seq 1 50); do b=$(pgrep -f "$t/r" | wc -l | tr -d ' '); [ "$b" = 0 ] && break; sleep 0.1; done
    if [ "$rc" = 0 ] && [ "$c" = 130 ] && [ "$b" = 0 ] && python3 - "$a" "$t/r/.ovh/activity.jsonl" <<'PY'
import json, sys
rec = json.loads(sys.argv[1])
r = rec["runs"][0]
end = [json.loads(x) for x in open(sys.argv[2], encoding="utf-8") if '"end"' in x][-2]   # (the last: this cancel's own)
sys.exit(0 if r["state"] == "cancelled" and r["exit"] == 130 and "chunks are kept" in (r["kept"] or "") and end["cmd"] == "render" and end["cancelled"] is True and end["exit"] == 130 else 1)
PY
    then ok "cancel: a real render stops by its own SIGINT, browser and encoder gone; its end line says cancelled, and it says the chunks it kept for a resume"
    else bad "cancel of a real render: exit $rc, render $c, left $b: $(printf '%s' "$a" | tail -c 600) | $(tail -c 300 "$t/r/err")"; fi
    cp tools/film/fixture/blur.html "$t/r/film.html"; rm -rf "$t/r/out" "$t/r/.ovh"; mkdir -p "$t/r/out"
    vh render "$t/r/film.html" --gop 3 --workers 1 --no-estimate --out "$t/r/out/film.mp4" >/dev/null 2>&1; rc=$?
    rm -f "$t/r/.ovh/activity.jsonl"
    vh patch "$t/r/out/film.mp4" --frames 2-2 --workers 1 >/dev/null 2>"$t/r/err"; c=$?
    a=$(python3 -c 'import json, sys; print([(r["done"], r["total"], r["unit"]) for r in map(json.loads, open(sys.argv[1], encoding="utf-8")) if r["event"] == "progress"])' "$t/r/.ovh/activity.jsonl" 2>&1)
    case "$rc:$c:$a" in "0:0:[(0, "[0-9]*", 'frames'), ("[0-9]*", "[0-9]*", 'frames')]") ok "progress: patch says the frames drawn again, from 0 to the whole" ;;
      *) bad "patch's progress: exit $rc, $c, $a: $(tail -c 300 "$t/r/err")" ;; esac
    # a signal while the new film goes in place (a python3 that sends it as versions.py starts): patch does not say the film is as it was
    mkdir -p "$t/pyshim"; printf '#!/bin/sh\ncase "$*" in *_commit*) kill -INT "$PPID"; sleep 0.2 ;; esac\nexec "%s" "$@"\n' "$(command -v python3)" > "$t/pyshim/python3"; chmod +x "$t/pyshim/python3"
    PATH="$t/pyshim:$PATH" vh patch "$t/r/out/film.mp4" --frames 3-3 --workers 1 >"$t/r/out.txt" 2>"$t/r/err"; c=$?
    if [ "$c" = 0 ] && ! grep -q 'the film is as it was' "$t/r/err" && grep -q 'patch: done' "$t/r/out.txt"; then ok "patch: a signal while the new film goes in place does not say the film is as it was"
    else bad "patch, a signal as the film goes in place: exit $c: $(tail -c 300 "$t/r/err")"; fi
  fi
  rm -rf "$t"
}
