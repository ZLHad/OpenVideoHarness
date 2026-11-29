import json, os, signal, subprocess, sys, time
sh, root, p, t = sys.argv[1:]
env, mark = dict(os.environ, PATH=f"{t}/stub:{os.environ['PATH']}", UVMARK=f"{t}/started"), f"{t}/started"
def start(*args, until):   # up to 60 s to get there (it takes a fraction of one): a slow start is not what this tests
    if os.path.exists(mark): os.remove(mark)
    pr = subprocess.Popen([sh, f"{root}/bin/vh", *args], start_new_session=True, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(1200):
        if os.path.exists(until) or pr.poll() is not None: break
        time.sleep(0.05)
    return pr
def stub():
    return subprocess.run(["pgrep", "-f", f"{t}/stub/uv"], capture_output=True).returncode == 0
def ended(pr):   # the exit status within 10 s of the signal; later, with how long it took ("143 after 23 s"); still
    t0 = time.time()   # running at 60 s, what of its process group ran then (and it is killed)
    try:
        rc = pr.wait(60); d = time.time() - t0
        return rc if d <= 10 else f"{rc} after {d:.0f} s"
    except subprocess.TimeoutExpired: pass
    ps = subprocess.run(["ps", "-A", "-o", "pid=,ppid=,pgid=,stat=,command="], capture_output=True, text=True).stdout.splitlines()
    left = [" ".join(l.split()[:4] + l.split()[4:7]) for l in ps if len(l.split()) > 4 and l.split()[2] == str(pr.pid)]
    os.killpg(pr.pid, signal.SIGKILL); pr.wait()
    return "still running 60 s on: " + " | ".join(left)
out = []
pr = start("qa", f"{p}/audio/mix.wav", until=mark)
t0 = time.time(); pr.send_signal(signal.SIGTERM)   # to bin/vh alone, as kill <pid> does: it must not wait for the stand-in
try: rc = pr.wait(5)
except subprocess.TimeoutExpired: rc = "waited"
out.append(f"qa {rc} " + ("at once" if time.time() - t0 < 2 and stub() else "late"))
subprocess.run(["pkill", "-f", f"{t}/stub/uv"])
pr = start("qa", f"{p}/audio/mix.wav", until=mark)
os.killpg(pr.pid, signal.SIGINT); out.append(f"qa {ended(pr)}")
subprocess.run(["pkill", "-f", f"{t}/stub/uv"])
recs = [json.loads(x) for x in open(f"{p}/.ovh/activity.jsonl", encoding="utf-8")]
out.append(" ".join(f"{r['cmd']}:{r['exit']}" for r in recs if r["event"] == "end"))
j = json.loads(subprocess.run([sys.executable, f"{root}/tools/activity.py", p, "--json"], capture_output=True, text=True).stdout)
out.append(" ".join(f"{r['cmd']}:{r['state']}" for r in j["runs"]))
print(" · ".join(out))
