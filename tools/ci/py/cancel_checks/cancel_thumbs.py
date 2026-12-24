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
left = [x for x in os.listdir(f"{p}/out/proxy") if ".thumbs." in x and not x.endswith(".thumbs.lock")]   # the lock runs take turns by stays, empty
print("ok" if len(before) > 5 and state() == before and not left and r.returncode == 0 and row.get("state") == "cancelled" and ex in (-2, -15, 130, 143) else [len(before), len(state()), left, r.returncode, row, ex])
