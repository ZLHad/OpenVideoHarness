# shellcheck shell=bash

contract_checks() {   # what a client relies on (tools/test_contract.py makes a small project and runs the commands): each --json output
  # against tools/schemas/output/, a field removed fails; each command's failures in tools/jsonerr.py's shape, with the exit status
  # they always had; why a run failed in the activity log, and no key in what it says. No network, no paid call
  local t p a b c rc k m
  t=$(mktemp "${TMPDIR:-/tmp}/vh-contract.XXXXXX")
  python3 tools/test_contract.py "$VH_BASH" > "$t" 2>&1; rc=$?
  while IFS=$'\t' read -r k m; do
    case $k in ok) ok "$m" ;; bad) bad "$m" ;; esac
  done < "$t"
  { grep -q '^end' "$t" && [ "$(grep -c '^ok\|^bad' "$t")" = 3 ]; } || bad "tools/test_contract.py stopped (exit $rc): $(tail -n 4 "$t" | tr '\n' ' ' | tail -c 600)"
  rm -f "$t"
  # the schemas and the real jsonschema, as for tools/schemas/
  if command -v uv >/dev/null 2>&1; then
    if a=$(uv run -q --no-project --with "jsonschema==4.25.1" python - 2>&1 <<'PY'
import json
from pathlib import Path
from jsonschema import Draft202012Validator
n = 0
for f in sorted(Path("tools/schemas/output").glob("*.schema.json")):
    Draft202012Validator.check_schema(json.loads(f.read_text(encoding="utf-8")))
    n += 1
print(n)
PY
    ); then ok "tools/schemas/output: $a schemas, each a valid JSON Schema to the real jsonschema"
    else bad "tools/schemas/output against the real jsonschema: $(printf '%s' "$a" | tail -c 500)"; fi
  else skip "tools/schemas/output against the real jsonschema" "no uv"; fi
  # schemalite.undeclared: a field no schema names is said, a map of data is not, through $ref, items and anyOf
  a=$(python3 - <<'PY' 2>&1
import sys
sys.path.insert(0, "tools")
import schemalite as L
s = {"type": "object", "properties": {"a": {"type": "object", "properties": {"b": {"type": "integer"}}}, "m": {"type": "object"}, "r": {"$ref": "#/$defs/x"}, "l": {"type": "array", "items": {"$ref": "#/$defs/x"}},
                                      "o": {"anyOf": [{"type": "null"}, {"type": "object", "properties": {"y": {}}}]}},
     "$defs": {"x": {"type": "object", "properties": {"z": {}}}}}
v = {"new": 1, "a": {"b": 1, "c": 2}, "m": {"any": 1}, "r": {"z": 1, "w": 2}, "l": [{"z": 1}, {"q": 1}], "o": {"y": 1, "u": 2}}
got, want = sorted(L.undeclared(s, v)), sorted(["$.new", "$.a.c", "$.r.w", "$.l[1].q", "$.o.u"])
print("ok" if got == want and L.undeclared(s, {"a": {"b": 1}, "o": None}) == [] else got)
PY
  )
  [ "$a" = ok ] && ok "tools/schemalite.py undeclared: a key no properties names is said, in \$ref, items and anyOf; a map of data is left alone" || bad "schemalite.undeclared: $a"
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); t=$(cd "$t" && pwd)
  OVH_PROJECTS="$t/projects" vh new math ci-contract >/dev/null 2>&1
  p=$(ls -d "$t"/projects/*-ci-contract)
  # the helper itself: argparse, words in a SystemExit and a traceback each get the shape; what printed its own record does not;
  # exits from a signal say nothing; a mark names the code; with no --json nothing on stdout
  a=$(python3 - "$ROOT" <<'PY' 2>&1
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
PY
  )
  [ "$a" = ok ] && ok "tools/jsonerr.py: a usage error from argparse, words in a SystemExit, a traceback and a marked failure all come out in the shape; a tool's own record and an exit from a signal are left alone; without --json nothing on stdout" \
    || bad "tools/jsonerr.py: $a"
  # why a run failed: the note a tool or bin/vh leaves, read back by bin/vh activity (--json: the run's error; the listing says it; --follow's line)
  rm -f "$p/.ovh/activity.jsonl"
  vh versions compare "$p" v1 v2 --t 1 >/dev/null 2>&1; vh check "$p/out/nofile.mp4" >/dev/null 2>&1; vh edit build "$p" >/dev/null 2>&1
  vh timeline "$p" >/dev/null 2>&1   # (no error note: a tool with no helper yet says nothing, and an exit of its own)
  a=$(python3 - "$p/.ovh/activity.jsonl" <<'PY' 2>&1
import json, sys
recs = [json.loads(x) for x in open(sys.argv[1], encoding="utf-8")]
notes = [r for r in recs if r["event"] == "note" and r.get("level") == "error"]
print("; ".join(f"{r['cmd']}/{r['code']}" for r in notes))
PY
  )
  b=$(vh activity "$p" --json | python3 -c 'import json, sys; print(" | ".join(":".join((r["cmd"], r["state"], str((r["error"] or {}).get("code")))) for r in json.load(sys.stdin)["runs"]))' 2>&1)
  c=$(vh activity "$p" 2>&1)
  if [ "$a" = "versions/not_found; check/not_found; edit/not_found" ] && case "$b" in "versions:failed:not_found | check:failed:not_found | edit:failed:not_found | timeline:"*":None") true ;; *) false ;; esac && case "$c" in *"exit 1"*"v1"*"no such video"*"no edit.json"*) true ;; *) false ;; esac
  then ok "activity: a run that failed says why (a note with level error, from a tool or bin/vh itself; --json: the run's error; the listing shows it)"
  else bad "why a run failed: notes '$a', runs '$b', listing $(printf '%s' "$c" | tail -c 400)"; fi
  # a key typed by mistake, in what a command repeats of its arguments: never in the log, in bin/vh activity or in --json's error; only on the person's own stderr
  rm -f "$p/.ovh/activity.jsonl"
  vh history save "$p" --api-key SECRETVALUE111 --json >"$t/k1" 2>"$t/k1.err"; rc=$?
  vh peaks "$p" --token=SECRETVALUE222 --json >"$t/k2" 2>/dev/null; b=$?
  vh check "$p" --key=SECRETVALUE666 --json >"$t/k3" 2>/dev/null; c=$?
  vh activity "$p" > "$t/k4" 2>&1; vh activity "$p" --json > "$t/k5" 2>&1
  m=$(python3 - "$t" "$p/.ovh/activity.jsonl" <<'PY' 2>&1
import json, sys
t, log = sys.argv[1:]
codes = [json.load(open(f"{t}/k{i}"))["error"]["code"] for i in (1, 2, 3)]
notes = [r for r in map(json.loads, open(log, encoding="utf-8")) if r.get("level") == "error"]
want = ["--api-key …", "--token=…", "--key=…"]
print("ok" if codes == ["usage"] * 3 and len(notes) == 3 and all(w in n["summary"] for w, n in zip(want, notes)) and all(w in json.load(open(f"{t}/k{i}"))["error"]["message"] for w, i in zip(want, (1, 2, 3))) else [codes, notes])
PY
  )
  if [ "$rc:$b:$c:$m" = 2:2:2:ok ] && ! grep -l SECRETVALUE "$p/.ovh/activity.jsonl" "$t/k1" "$t/k2" "$t/k3" "$t/k4" "$t/k5" >/dev/null && grep -q SECRETVALUE111 "$t/k1.err"; then ok "errors: a key typed by mistake is … in the log's note, in bin/vh activity and in --json's error, from a tool (history, peaks) and from bin/vh itself (check)"
  else bad "a key in an error: exit $rc, $b, $c, $m: $(grep -l SECRETVALUE "$p/.ovh/activity.jsonl" "$t"/k? | tr '\n' ' ')"; fi
  # the filter's rules, one table for bash (through what bin/vh new repeats of an option it does not know) and Python
  a=$(python3 - "$VH_BASH" "$ROOT" "$t" <<'PY' 2>&1
import json, os, subprocess, sys
sh, root, t = sys.argv[1:]
sys.path.insert(0, f"{root}/tools")
import activity
table = (("--api-key SECRETVALUE111", "--api-key …"), ("--api-key --json", None), ("--token=SECRETVALUE222", "--token=…"), ("GEMINI_API_KEY=abc123", "GEMINI_API_KEY=…"), ("cred=abc", "cred=…"), ("Authorization: Bearer abc.def", "Authorization: … …"),
         ("Bearer abc.def", "Bearer …"), ("Cookie: abc", "Cookie: …"), ("token sk-ant-api03-SECRETVALUE1234567890abcdefgh", "token …"), ("AQ.Ab8RN6Lxyz_12345678 was refused", "… was refused"), ("AIzaSyA1234567890abcdefghijklmnop", "…"),
         ("ghp_1234567890abcdefghij", "…"), ("{\"api_key\":\"sk-ant-api03-abcdefgh12345678\"}", "{\"api_key\":\"…\"}"), ("没有这个文件：sk-ant-abcdefgh12345678，请看", "没有这个文件：…，请看"), ("(sk-ant-abcdefgh12345678),", "(…),"),
         ("https://u:pw@example.com/a?sig=abc&v=1#frag", "https://…@example.com/a?sig=…&v=…#…"), ("-k shortval", "-k …"), ("-abc", "-a…"), ("a" * 40, "…"), ("Ab3dEf6.hIj9kLm2n-opQ", "…"), ("0123456789abcdef0123", "…"),
         ("\udcffsk-ant-abcdefgh12345678", "\\xff…"), ("no such video: /tmp/a b/nofile.mp4", None), ("two  spaces\nand a line", None), ("edit.json: S01: no such thing", None), ("2026-11-06-ci-contract", None), ("keepme.wav --crf 23 --out=a.wav foo=bar", None), ("FOO_BAR=baz", "FOO_BAR=…"), ("Foo=bar", None), ("--bogus word", None), ("片子.mp4", None), ("-5 and 1.5", None))
bad = []
# the bash a Mac has too, and a UTF-8 locale too: under bash 3.2 a range in a pattern goes by the locale, and there [A-Z] takes b
shells = [sh] + [b for b in ("/bin/bash",) if b != sh and os.path.exists(b)]
for typed, want in table:
    want = typed if want is None else want
    p = activity._text(activity.scrub(typed))
    if p != want:
        bad.append(f"{typed!r}: Python {p!r}, not {want!r}")
    for s in shells:
        for loc in ({}, {"LC_ALL": "en_US.UTF-8"}):
            r = subprocess.run([s, f"{root}/bin/vh", "new", "short", "ci-never-made", typed, "--json"], capture_output=True, text=True, errors="replace", cwd=t, env=dict(os.environ, **loc))
            q = json.loads(r.stdout)["error"]["message"] if r.stdout.strip() else r.stderr
            if q != "unknown option: " + want:
                bad.append(f"{typed!r}: {s} {loc}: {q!r}, not {want!r}")
    if activity.scrub(p) != p:
        bad.append(f"{typed!r}: said twice, {activity.scrub(p)!r}")
print("\n".join(bad) or "ok")
PY
  )
  [ "$a" = ok ] && ok "errors: tools/activity.py's scrub and bin/vh's act_scrub hide the same things: what a start line hides of an argument, URL query values, what looks like a key (AQ. and sk- tokens too), inside quotes and punctuation; a message's other words and its white space stay" \
    || bad "the key filter: $(printf '%s' "$a" | tail -c 900)"
  # a closed pipe is no failure: bin/vh … | head leaves no traceback, no note and the exit it always had
  a=$(python3 - "$ROOT" <<'PY' 2>&1
import subprocess, sys
root = sys.argv[1]
body = "def m():\n    raise BrokenPipeError(32, 'closed')\ntry:\n    sys.exit(jsonerr.guard(m))\nexcept BrokenPipeError:\n    print('raised'); sys.exit(0)"
r = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {root + '/tools'!r}); import jsonerr\n{body}"], capture_output=True, text=True)
print("ok" if r.stdout.strip() == "raised" and "Traceback" not in r.stderr else [r.returncode, r.stdout, r.stderr[-200:]])
PY
  )
  python3 - "$p/.ovh/activity.jsonl" <<'PY'
import json, sys, time
with open(sys.argv[1], "w") as f:
    for i in range(3000):
        f.write(json.dumps({"v": 1, "event": "start", "run": f"1-{i}", "t": time.time() - 9000 + i, "cmd": "x" * 40, "args": ["y" * 30], "pid": 0}) + "\n")
        f.write(json.dumps({"v": 1, "event": "end", "run": f"1-{i}", "t": time.time() - 9000 + i, "cmd": "x" * 40, "exit": 0, "duration": 1}) + "\n")
PY
  b=$({ vh activity "$p" --limit 3000 2>"$t/pipe.err"; echo "$?" >"$t/pipe.rc"; } | head -c 5 | wc -c | tr -d ' ')
  c=$(grep -c Traceback "$t/pipe.err")
  if [ "$a" = ok ] && [ "$b" = 5 ] && [ "$c" = 0 ] && [ "$(wc -l < "$t/pipe.err" | tr -d ' ')" -le 2 ]; then ok "errors: a closed pipe is no failure: tools/jsonerr.py lets it through, with no traceback and no note"
  else bad "a closed pipe: $a, $b bytes, exit $(cat "$t/pipe.rc"), $c tracebacks: $(tail -c 300 "$t/pipe.err")"; fi
  # the page tools: render's and patch's own failures, with a stand-in browser (no drawing: they stop before one starts)
  if command -v node >/dev/null 2>&1; then
    rm -f "$p/.ovh/activity.jsonl"
    CHROME_PATH=/bin/sh vh render "$p" --frames 0:1 >/dev/null 2>&1; rc=$?
    a=$(python3 -c 'import json, sys; print([r["code"] for r in map(json.loads, open(sys.argv[1], encoding="utf-8")) if r.get("level") == "error"])' "$p/.ovh/activity.jsonl" 2>&1)
    [ "$rc" = 2 ] && [ "$a" = "['failed']" ] && ok "activity: bin/vh render's failure before it draws is in the log too" || bad "render's failure in the log: exit $rc, $a"
    rm -f "$t/n.jsonl"
    OVH_ACTIVITY_LOG="$t/n.jsonl" OVH_ACTIVITY_RUN=1-n OVH_ACTIVITY_CMD=render node --input-type=module -e "import { error, note } from '$ROOT/tools/film/activity.mjs'; error('a key sk-ant-abcdefgh12345678 here'); note('made with AQ.Ab8RN6Lxyz_12345678');" >/dev/null 2>&1
    a=$(python3 -c 'import json, sys; print([r["summary"] for r in map(json.loads, open(sys.argv[1], encoding="utf-8"))])' "$t/n.jsonl" 2>&1)
    [ "$a" = "['a key … here', 'made with …']" ] && ok "activity: the page tools' notes drop what looks like a key" || bad "the page tools' notes: $a"
  else skip "render's failure in the log" "needs node"; fi
  rm -rf "$t"
}
