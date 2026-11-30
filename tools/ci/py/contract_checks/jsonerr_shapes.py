import json, subprocess, sys
root = sys.argv[1]
def go(body, *args):
    r = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {root + '/tools'!r}); import jsonerr\n{body}", *args], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr
bad = []
for name, body, want, code in (
    ("argparse", "import argparse\ndef m():\n    ap = argparse.ArgumentParser(); ap.add_argument('--json', action='store_true'); ap.add_argument('x'); ap.parse_args()\nsys.exit(jsonerr.guard(m))", 2, "usage"),
    ("words", "def m():\n    sys.exit('it went wrong')\nsys.exit(jsonerr.guard(m))", 1, "failed"),
    ("traceback", "def m():\n    raise ValueError('broke')\nsys.exit(jsonerr.guard(m))", 1, "failed"),
    ("a mark", "def m():\n    print('a line', file=sys.stderr); jsonerr.mark('no_project', 'look there'); return 2\nsys.exit(jsonerr.guard(m))", 2, "no_project"),
    ("nothing said", "def m():\n    return 3\nsys.exit(jsonerr.guard(m))", 3, "failed")):
    rc, out, err = go(body, "--json")
    try:
        e = json.loads(out)["error"]
    except (ValueError, KeyError):
        e = {}
    if rc != want or e.get("code") != code or not e.get("message"):
        bad.append(f"{name}: exit {rc}, {out!r}, {err[-120:]!r}")
for name, body, want in (("its own record", "def m():\n    print(json.dumps({'version': 1, 'verdict': 'fail'})); return 1\nimport json\nsys.exit(jsonerr.guard(m))", 1),
                         ("a signal", "def m():\n    print('stopped', file=sys.stderr); return 143\nsys.exit(jsonerr.guard(m))", 143)):
    rc, out, err = go(body, "--json")
    if rc != want or '"error"' in out:
        bad.append(f"{name}: exit {rc}, {out!r}")
rc, out, err = go("def m():\n    return jsonerr.fail('not_found', 'no such thing', rc=1)\nsys.exit(jsonerr.guard(m))")
if rc != 1 or out or "no such thing" not in err:
    bad.append(f"no --json: exit {rc}, {out!r}, {err!r}")
print("\n".join(bad) or "ok")
