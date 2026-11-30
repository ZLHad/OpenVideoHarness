import subprocess, sys
root = sys.argv[1]
body = "def m():\n    raise BrokenPipeError(32, 'closed')\ntry:\n    sys.exit(jsonerr.guard(m))\nexcept BrokenPipeError:\n    print('raised'); sys.exit(0)"
r = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {root + '/tools'!r}); import jsonerr\n{body}"], capture_output=True, text=True)
print("ok" if r.stdout.strip() == "raised" and "Traceback" not in r.stderr else [r.returncode, r.stdout, r.stderr[-200:]])
