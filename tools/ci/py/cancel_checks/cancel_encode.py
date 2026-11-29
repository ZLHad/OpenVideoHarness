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
