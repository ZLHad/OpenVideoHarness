import os, signal, subprocess, sys, time
t, sh, vh = sys.argv[1:]
open(f"{t}/x.mp4", "wb").close()   # sheet looks for its video before it runs uv
os.makedirs(f"{t}/audio", exist_ok=True); open(f"{t}/audio/timeline.json", "w").close()   # and captions for its timeline
mark, env = f"{t}/started", dict(os.environ, PATH=f"{t}:{os.environ['PATH']}", UVMARK=f"{t}/started")
runs = [["music", "x"], ["sfx", "x"], ["beats", "x"], ["qa", "x"], ["mix", "profile=x"], ["tts", t], ["pace", "x"],
        ["cover-preview", "x"], ["style", "compare", "a,b"], ["sheet", f"{t}/x.mp4"], ["fonts", "list", "x"], ["captions", t],
        ["voices", "audition", "--voices", "x", "--text", "x"]]
bad = []
for r in runs:
    if os.path.exists(mark): os.remove(mark)
    p = subprocess.Popen([sh, vh, *r], start_new_session=True, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(3000):   # up to 60 s for uv to start: a slow runner took over 10 s
        if os.path.exists(mark) or p.poll() is not None: break
        time.sleep(0.02)
    if not os.path.exists(mark) and p.poll() is None:
        os.killpg(p.pid, signal.SIGKILL); p.wait(); bad.append(f"{' '.join(r[:2])} never reached uv in 60 s"); continue
    try: os.killpg(p.pid, signal.SIGINT)
    except OSError: pass
    try: rc = p.wait(timeout=20)
    except subprocess.TimeoutExpired: os.killpg(p.pid, signal.SIGKILL); rc = "hung"
    if rc != -signal.SIGINT: bad.append(f"{' '.join(r[:2])} {rc}")
print(", ".join(bad)); sys.exit(1 if bad else 0)
