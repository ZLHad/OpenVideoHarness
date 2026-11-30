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
    if a=$(uv run -q --no-project --with "jsonschema==4.25.1" python "$ROOT/tools/ci/py/contract_checks/output_schemas_valid.py" 2>&1 </dev/null); then ok "tools/schemas/output: $a schemas, each a valid JSON Schema to the real jsonschema"
    else bad "tools/schemas/output against the real jsonschema: $(printf '%s' "$a" | tail -c 500)"; fi
  else skip "tools/schemas/output against the real jsonschema" "no uv"; fi
  # schemalite.undeclared: a field no schema names is said, a map of data is not, through $ref, items and anyOf
  a=$(python3 "$ROOT/tools/ci/py/contract_checks/schemalite_undeclared.py" </dev/null 2>&1)
  [ "$a" = ok ] && ok "tools/schemalite.py undeclared: a key no properties names is said, in \$ref, items and anyOf; a map of data is left alone" || bad "schemalite.undeclared: $a"
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); t=$(cd "$t" && pwd)
  OVH_PROJECTS="$t/projects" vh new math ci-contract >/dev/null 2>&1
  p=$(ls -d "$t"/projects/*-ci-contract)
  # the helper itself: argparse, words in a SystemExit and a traceback each get the shape; what printed its own record does not;
  # exits from a signal say nothing; a mark names the code; with no --json nothing on stdout
  a=$(python3 "$ROOT/tools/ci/py/contract_checks/jsonerr_shapes.py" "$ROOT" </dev/null 2>&1)
  [ "$a" = ok ] && ok "tools/jsonerr.py: a usage error from argparse, words in a SystemExit, a traceback and a marked failure all come out in the shape; a tool's own record and an exit from a signal are left alone; without --json nothing on stdout" \
    || bad "tools/jsonerr.py: $a"
  # why a run failed: the note a tool or bin/vh leaves, read back by bin/vh activity (--json: the run's error; the listing says it; --follow's line)
  rm -f "$p/.ovh/activity.jsonl"
  vh versions compare "$p" v1 v2 --t 1 >/dev/null 2>&1; vh check "$p/out/nofile.mp4" >/dev/null 2>&1; vh edit build "$p" >/dev/null 2>&1
  vh timeline "$p" >/dev/null 2>&1   # (no error note: a tool with no helper yet says nothing, and an exit of its own)
  a=$(python3 "$ROOT/tools/ci/py/contract_checks/failed_run_note.py" "$p/.ovh/activity.jsonl" </dev/null 2>&1)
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
  m=$(python3 "$ROOT/tools/ci/py/contract_checks/mistyped_key.py" "$t" "$p/.ovh/activity.jsonl" </dev/null 2>&1)
  if [ "$rc:$b:$c:$m" = 2:2:2:ok ] && ! grep -l SECRETVALUE "$p/.ovh/activity.jsonl" "$t/k1" "$t/k2" "$t/k3" "$t/k4" "$t/k5" >/dev/null && grep -q SECRETVALUE111 "$t/k1.err"; then ok "errors: a key typed by mistake is … in the log's note, in bin/vh activity and in --json's error, from a tool (history, peaks) and from bin/vh itself (check)"
  else bad "a key in an error: exit $rc, $b, $c, $m: $(grep -l SECRETVALUE "$p/.ovh/activity.jsonl" "$t"/k? | tr '\n' ' ')"; fi
  # the filter's rules, one table for bash (through what bin/vh new repeats of an option it does not know) and Python
  a=$(python3 "$ROOT/tools/ci/py/contract_checks/scrub_rules.py" "$VH_BASH" "$ROOT" "$t" </dev/null 2>&1)
  [ "$a" = ok ] && ok "errors: tools/activity.py's scrub and bin/vh's act_scrub hide the same things: what a start line hides of an argument, URL query values, what looks like a key (AQ. and sk- tokens too), inside quotes and punctuation; a message's other words and its white space stay" \
    || bad "the key filter: $(printf '%s' "$a" | tail -c 900)"
  # a closed pipe is no failure: bin/vh … | head leaves no traceback, no note and the exit it always had
  a=$(python3 "$ROOT/tools/ci/py/contract_checks/closed_pipe_guard.py" "$ROOT" </dev/null 2>&1)
  python3 "$ROOT/tools/ci/py/contract_checks/closed_pipe_log.py" "$p/.ovh/activity.jsonl" </dev/null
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
