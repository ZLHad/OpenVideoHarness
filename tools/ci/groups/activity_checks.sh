# shellcheck shell=bash
# SC2034 is off in this file: a loop of activity_checks runs a command 16 times and never reads its i.
# tools/ci.sh as one file read an i elsewhere, so shellcheck never said; the code moved as it was. The next step of the
# split takes the unused i out, and this line with it
# shellcheck disable=SC2034

# the activity log (<project>/.ovh/activity.jsonl, tools/activity.py): a command on a project adds a start, its tool's note
# and an end with the exit status; commands without a project, and the read-only views, add nothing; keys and the
# environment never reach it; 16 commands at once leave 32 whole lines; TERM ends a command at once (no end line), a tool
# that handles it logs 128 + n, a Ctrl-C logs 130 and ends bin/vh by SIGINT; a project that cannot be written to changes
# nothing in what the command does or says; bin/vh activity reads it back (and --follow as it grows). The page tools' lines
# (render's progress, patch) are checked in film_checks
activity_checks() {
  local t p a b c rc rc2 i pid want la lp n
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); p="$t/p q"   # a space in the path
  cp -R tools/fixtures/review/zh "$p"
  vh review "$p" 1 >/dev/null 2>&1; rc=$?
  vh review "$p" 9 >/dev/null 2>&1; rc2=$?
  (cd "$p" && vh effort quick >/dev/null && vh status . >/dev/null && vh activity . >/dev/null)
  OVH_CI_SECRET=topsecret-env vh timeline "$p" --token abc123 API_KEY=sk-123456 --api-key=xyz AIzaFAKEFAKE "$(printf 'a%.0s' $(seq 40))" >/dev/null 2>&1
  vh timeline "$p" "https://user:hunter2pw@example.com/x?sig=s3cr3tsig&v=1#frag=fragval1" -k shortflagval "Authorization: Bearer bearertok1" \
    --auth=authval1 MY_VAR=envval1 cred=credval1 Ab3dEf6.hIj9kLm2n-opQ 0123456789abcdef0123 --out=keynote.wav keepme.wav >/dev/null 2>&1
  a=$(python3 - "$p/.ovh/activity.jsonl" <<'PY'
import json, sys
recs = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
text = open(sys.argv[1], encoding="utf-8").read()
runs = {}
for r in recs:
    runs.setdefault(r.get("run"), []).append(r)
seq = [[r["event"] for r in rs] for rs in runs.values()]
want = [["start", "note", "end"], ["start", "end"], ["start", "end"], ["start", "end"]]
review = list(runs.values())[0]
bad = []
if seq != want: bad.append(f"events {seq}")
if review[0]["cmd"] != "review" or review[0]["args"][-1] != "1" or review[2]["exit"] != 0 or not review[1]["outputs"] == ["out/review/gate-1.html"]: bad.append(f"review run {review}")
if list(runs.values())[1][-1]["exit"] != 2: bad.append("review 9 should end with exit 2")
for s in ("abc123", "sk-123456", "xyz", "AIzaFAKE", "a" * 40, "topsecret", "OVH_CI_SECRET", "hunter2pw", "s3cr3tsig", "fragval1", "shortflagval",
          "bearertok1", "authval1", "envval1", "credval1", "Ab3dEf6", "0123456789abcdef0123"):
    if s in text: bad.append(f"{s} is in the log")
shown = list(runs.values())[3][0]["args"][1:]
if shown != ["https://…@example.com/x?sig=…&v=…#…", "-k", "…", "Authorization: …", "--auth=…", "MY_VAR=…", "cred=…", "…", "…", "--out=keynote.wav", "keepme.wav"]:
    bad.append(f"shown as {shown}")
print("; ".join(bad)); sys.exit(1 if bad else 0)
PY
  )
  if [ $rc = 0 ] && [ $rc2 = 2 ] && [ -z "$a" ]; then ok "activity: a command on a project logs its start, its tool's note and its end with the exit status; effort, status and activity log nothing; keys, passwords, URL secrets, tokens and the environment never reach the log, option names and file names stay"
  else bad "activity: review exit $rc/$rc2: $a"; fi
  # 16 at once: every line whole (one write each), also when the arguments would fill 2 KiB (3 bytes a character)
  rm -f "$p/.ovh/activity.jsonl"
  for i in $(seq 16); do vh timeline "$p" >/dev/null 2>&1 & done; wait
  a=$(python3 -c 'import json, sys; ls = open(sys.argv[1], encoding="utf-8").read().splitlines(); [json.loads(l) for l in ls]; print(len(ls))' "$p/.ovh/activity.jsonl" 2>&1)
  rm -f "$p/.ovh/activity.jsonl"; la=(); for i in $(seq 30); do la+=("$(printf '片%.0s' $(seq 100))"); done
  for i in $(seq 16); do vh timeline "$p" "${la[@]}" >/dev/null 2>&1 & done; wait
  c=$(python3 -c 'import json, sys; ls = open(sys.argv[1], "rb").read().splitlines(); r = [json.loads(l) for l in ls]; print(len(ls), max(map(len, ls)) < 1024, r[0]["args"][-1])' "$p/.ovh/activity.jsonl" 2>&1)
  [ "$a" = 32 ] && [ "$c" = "32 True …" ] && ok "activity: 16 commands at once leave 32 whole lines, also with long arguments (cut to stay under 1 KiB)" || bad "activity: 16 concurrent commands left: $a / $c"
  # arguments that are not UTF-8 (a Latin-1 name, a surrogate's bytes, a cut character), and a tool's output path that is
  # not either, are written as \xNN: every line is UTF-8 JSON, a Chinese argument stays as it is; a line an older bin/vh
  # wrote with the raw byte still reads, with the byte as \xNN
  rm -f "$p/.ovh/activity.jsonl"
  vh timeline "$p" $'caf\xe9.wav' "片子" $'\xed\xa0\x80' $'a\xe7\x89' >/dev/null 2>&1
  OVH_ACTIVITY_LOG="$p/.ovh/activity.jsonl" OVH_ACTIVITY_RUN=ci-1 OVH_ACTIVITY_CMD=qa python3 -c 'import os, sys; sys.path.insert(0, "tools"); import activity
activity.note("made", [os.fsdecode(os.fsencode(sys.argv[1]) + b"/out/x\xff.wav")])' "$p"
  printf '{"v":1,"event":"note","run":"old-1","t":1,"cmd":"qa","summary":"raw \351 byte"}\n' >> "$p/.ovh/activity.jsonl"
  a=$(python3 - "$p/.ovh/activity.jsonl" <<'PY' 2>&1
import json, sys
ls = open(sys.argv[1], "rb").read().splitlines(); bad = []
for n, l in enumerate(ls[:-1], 1):   # the last: the older bin/vh's own line
    try: json.loads(l.decode("utf-8"))
    except ValueError as e: bad.append(f"line {n} is not UTF-8 JSON: {e}")
r = [json.loads(l.decode("utf-8")) for l in ls[:3]] if not bad else []
if r and (r[0]["args"][1:] != ["caf\\xe9.wav", "片子", "\\xed\\xa0\\x80", "a\\xe7\\x89"] or r[2]["outputs"] != ["out/x\\xff.wav"]): bad.append(f"written as {r[0]['args'][1:]} {r[2]['outputs']}")
print("; ".join(bad))
PY
  )
  b=$(vh activity "$p" 2>&1); rb=$?
  case "$a|$rb:$b" in "|0:"*'caf\xe9.wav 片子 \xed\xa0\x80 a\xe7\x89'*'out/x\xff.wav'*'raw \xe9 byte'*)
      ok "activity: arguments and paths that are not UTF-8 are written as \\xNN (every line UTF-8 JSON); an older raw line still reads" ;;
    *) bad "activity with bytes that are not UTF-8: $a | exit $rb: $(printf '%s' "$b" | tail -c 400)" ;; esac
  # signals: a command bash waits on (a stand-in uv that never ends): TERM ends bin/vh at once, with no end line (the run reads as gone), and a
  # Ctrl-C (SIGINT to the process group) writes the end with 130 and then ends bin/vh by SIGINT (the caller sees -2). The
  # stand-in traps INT: a loop of sleeps without it can miss a Ctrl-C that lands as a sleep ends (sh takes the sleep's
  # normal exit for a child that handled it), and then it never ends, and bin/vh waits on it. The whole check takes about
  # 1.5 s. Each command has 60 s to start; it has 10 s to end, as before, but is waited on for 60: one that ends later
  # fails with how long it took, and one still running then fails with the processes of its group. Once (GitHub's macOS
  # runner, 2026-10-28) a Ctrl-C to qa had no answer within 10 s, with the steps before it on time; that ended in a
  # traceback that said nothing more
  rm -f "$p/.ovh/activity.jsonl"; mkdir -p "$t/stub"
  printf '#!/bin/sh\np=""\ntrap '\''kill "$p" 2>/dev/null; exit 130'\'' INT\ntrap '\''kill "$p" 2>/dev/null; exit 143'\'' TERM\nsleep 60 &\np=$!\n: > "$UVMARK"\nwait "$p"\n' > "$t/stub/uv"; chmod +x "$t/stub/uv"
  : > "$p/audio/mix.wav"
  a=$(python3 - "$VH_BASH" "$ROOT" "$p" "$t" <<'PY'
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
PY
)
  want="qa -15 at once · qa -2 · qa:130 · qa:gone qa:failed"
  [ "$a" = "$want" ] && ok "activity: TERM ends a command at once (no end line: gone); Ctrl-C logs 130 and ends bin/vh by SIGINT" \
    || bad "activity on signals: '$a' (want '$want')"
  # a closed pipe (bin/vh check … | head): check's scratch folder still goes, nothing stale lands in the log, and the EXIT
  # trap says nothing of its own (bash 5 runs it on SIGPIPE; bash 3.2 wrote the failed output into the next redirect, and
  # into $(date))
  if command -v ffmpeg >/dev/null; then
    mkdir -p "$t/pipetmp" "$p/out"; rm -f "$p/.ovh/activity.jsonl"
    ffmpeg -nostdin -v error -f lavfi -i testsrc=s=160x90:r=10:d=1 -pix_fmt yuv420p "$p/out/pipe.mp4"
    TMPDIR="$t/pipetmp" "$VH_BASH" "$ROOT/bin/vh" check "$p/out/pipe.mp4" 2>"$t/pipe.err" | head -1 >/dev/null
    a=$(python3 -c 'import json, sys; [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]; print("ok")' "$p/.ovh/activity.jsonl" 2>&1)
    if [ "$a" = ok ] && [ -z "$(ls -A "$t/pipetmp")" ] && ! grep -q "arithmetic\|syntax error\|Traceback" "$t/pipe.err"
    then ok "activity: under a closed pipe (check | head) the scratch folder goes, the log stays whole JSON, the trap says nothing"
    else bad "check | head: log $a, left in TMPDIR: $(ls -A "$t/pipetmp"), stderr: $(tail -c 300 "$t/pipe.err")"; fi
    rm -f "$p/out/pipe.mp4" "$p/out/check/pipe.check.json"
  else skip "check under a closed pipe" "needs ffmpeg"; fi
  # a project that cannot be written to: the same exit and the same words
  a=$(vh timeline "$p" 2>&1); rc=$?
  rm -rf "$p/.ovh"; chmod 555 "$p"
  b=$(vh timeline "$p" 2>&1); rc2=$?
  chmod 755 "$p"
  [ $rc = $rc2 ] && [ "$a" = "$b" ] && ok "activity: a project that cannot be written to changes nothing in what the command does or says" || bad "activity on a read-only project: exit $rc/$rc2, '$a' / '$b'"
  # the reader: the human lines, --json, and --follow as the log grows; bin/vh new logs into the project it made
  vh review "$p" 1 >/dev/null 2>&1; vh review "$p" 9 >/dev/null 2>&1
  a=$(vh activity "$p"); b=$(vh activity "$p" --json)
  # (it waits for output, not for time, but for one window: the follower prints what the log held and only then reads
  # the log's size, so a line written between the two is never printed (tools/activity.py's follow). The review starts
  # 0.2 s after the first lines; a machine that stalls the follower longer than that between the two can still fail it)
  "$VH_BASH" "$ROOT/bin/vh" activity "$p" --follow --json > "$t/follow.out" 2>&1 & pid=$!
  for _ in $(seq 1 300); do [ -s "$t/follow.out" ] && break; kill -0 $pid 2>/dev/null || break; sleep 0.1; done; sleep 0.2
  n=$(grep -c '"event": "start"' "$t/follow.out"); vh review "$p" 1 >/dev/null 2>&1
  for _ in $(seq 1 300); do [ "$(grep -c '"event": "start"' "$t/follow.out")" -gt "$n" ] && tail -n 1 "$t/follow.out" | grep -q '"event": "end"' && break; sleep 0.1; done
  kill $pid 2>/dev/null; wait $pid 2>/dev/null
  if case "$a" in *"review . 1"*"✓"*"gate-1.html"*"review . 9"*"✗ exit 2"*) true ;; *) false ;; esac && python3 - "$b" "$t/follow.out" <<'PY'
import json, sys
d = json.loads(sys.argv[1]); f = [json.loads(l) for l in open(sys.argv[2], encoding="utf-8") if l.strip()]
st = [r["state"] for r in d["runs"]]
sys.exit(0 if d["version"] == 1 and st[-2:] == ["ok", "failed"] and d["runs"][-2]["outputs"] == ["out/review/gate-1.html"]
         and [r["event"] for r in f][-3:] == ["start", "note", "end"] else 1)
PY
  then ok "activity: bin/vh activity lists the runs (paths relative to the project), --json gives each run's state and outputs, --follow prints the lines as they come"
  else bad "bin/vh activity: $(printf '%s' "$a" | tail -c 400) | $(tail -c 300 "$t/follow.out")"; fi
  # a project whose path is over 120 characters (a long TMPDIR, a deep folder): the path stays whole in the log, so the
  # reader still shows it as . (cut at 120, it showed the cut path, and the arguments after it fell off the line)
  lp="$t/$(printf 'd%.0s' $(seq 130))/p"; mkdir -p "${lp%/p}"; cp -R tools/fixtures/review/zh "$lp"
  vh review "$lp" 1 >/dev/null 2>&1; a=$(vh activity "$lp" 2>&1)
  case "$a" in *"review . 1"*) ok "activity: a project path over 120 characters stays whole in the log, the reader shows it as ." ;;
    *) bad "activity on a project path of ${#lp} characters: $(printf '%s' "$a" | tail -c 300)" ;; esac
  OVH_PROJECTS="$t/new" vh new math ci-act >/dev/null 2>&1
  a=$(cat "$t"/new/*-ci-act/.ovh/activity.jsonl 2>&1)
  case "$a" in *'"event":"start"'*'"cmd":"new"'*'"event":"end"'*'"exit":0'*'"summary":"created '*'-ci-act · math · standard"'*) ok "activity: bin/vh new logs itself into the project it made" ;;
    *) bad "activity of bin/vh new: $a" ;; esac
  # bin/vh waits on the swatch renderer: style on a scene in a project ends with an end line and the renderer's exit. -h and an
  # unknown option end before anything is drawn; a scene of swatch.py alone has no HyperFrames to install
  mkdir "$p/scene"; : > "$p/scene/swatch.py"
  vh style "$p/scene" -h >/dev/null 2>&1; rc=$?
  vh style "$p/scene" --no-such-option >/dev/null 2>&1; rc2=$?
  a=$(vh activity "$p" --json | python3 -c 'import json, sys; print(sorted((r["state"], r["exit"]) for r in json.load(sys.stdin)["runs"] if r["cmd"] == "style"))')
  case "$rc:$rc2:$a" in "0:1:[('failed', 1), ('ok', 0)]") ok "activity: bin/vh style on a scene in a project ends with its end line and the renderer's exit, ok and failed, not gone" ;;
    *) bad "activity of bin/vh style: exit $rc, $rc2; $a" ;; esac
  rm -rf "$t"
}
