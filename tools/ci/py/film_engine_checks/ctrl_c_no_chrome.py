import glob, os, signal, subprocess, sys, time
tmp, cmd = sys.argv[1], sys.argv[2:]
p = subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, env=dict(os.environ, TMPDIR=tmp))
for _ in range(120):
    if glob.glob(f"{tmp}/vh-textcheck-*") or p.poll() is not None: break
    time.sleep(0.25)
seen = len(glob.glob(f"{tmp}/vh-textcheck-*")); time.sleep(1)
try: os.killpg(p.pid, signal.SIGINT)
except OSError: pass   # it ended before the Ctrl-C: the exit code below says how
err = p.communicate(timeout=30)[1]; time.sleep(0.5)
print(seen, p.returncode, len(glob.glob(f"{tmp}/vh-textcheck-*")), "Traceback" in err, repr(err.strip()[-200:]))
