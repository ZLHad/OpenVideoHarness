# shellcheck shell=bash
# SC2034 is off in this file: history_checks declares an n0 it never uses. tools/ci.sh as one file read
# an n0 elsewhere, so shellcheck never said; the code moved as it was. The next step of the split takes the unused n0
# out, and this line with it
# shellcheck disable=SC2034

history_checks() {   # bin/vh history: what it keeps and leaves out, a save with nothing changed, list and diff, restore and its undo, what cannot be found; bin/vh
  # gate saves on a page that went out and is never stopped by a save that fails; bin/vh clean leaves it
  local t p g a b c d e f n0 n1 rc rc2
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); t=$(cd "$t" && pwd -P)
  OVH_PROJECTS="$t/projects" vh new math ci-history >/dev/null 2>&1
  p=$(ls -d "$t"/projects/*-ci-history)
  printf '{"shots": [{"id": "A", "start": 0, "end": 1}]}\n' > "$p/shots.json"; mkdir -p "$p/audio"; printf '@a 一句\n' > "$p/audio/script.txt"; printf '[]\n' > "$p/audio/captions.json"
  python3 -c 'import sys; open(sys.argv[1], "w").write("x" * (1 << 21))' "$p/NOTES.md"
  ln -s BRIEF.md "$p/CHARACTER.md"
  a=$(vh history save "$p" --note 第一次 --json 2>&1); rc=$?
  find "$p/.ovh/history" -type f | sort > "$t/before"
  b=$(vh history save "$p" --json 2>&1); rc2=$?
  find "$p/.ovh/history" -type f | sort > "$t/after"
  if [ $rc = 0 ] && [ $rc2 = 0 ] && cmp -s "$t/before" "$t/after" && python3 - "$a" "$b" "$p" <<'PY'
import hashlib, json, os, sys
a, b, p = json.loads(sys.argv[1]), json.loads(sys.argv[2]), sys.argv[3]
s = a["snapshot"]
ok = a["version"] == 1 and a["saved"] is True and s["id"] == "s1" and s["note"] == "第一次" and b["saved"] is False and b["snapshot"] is None
ok = ok and {"BRIEF.md", "REVIEW.md", "shots.json", "audio/script.txt", "STYLE.md"} <= set(s["files"]) and "NOTES.md" not in s["files"] and "audio/captions.json" not in s["files"] and not any(f.startswith(".ovh") for f in s["files"])
ok = ok and {"path": "NOTES.md", "why": "over 1 MiB"} in a["skipped"] and {"path": "CHARACTER.md", "why": "a link"} in a["skipped"] and "CHARACTER.md" not in s["files"]
for f, h in s["files"].items():
    ok = ok and h == hashlib.sha256(open(f"{p}/{f}", "rb").read()).hexdigest() and open(f"{p}/.ovh/history/objects/{h}", "rb").read() == open(f"{p}/{f}", "rb").read()
lines = [json.loads(x) for x in open(f"{p}/.ovh/history/index.jsonl", encoding="utf-8")]
ok = ok and len(lines) == 1 and lines[0]["version"] == 1 and lines[0]["id"] == "s1"
sys.exit(0 if ok else 1)
PY
  then ok "history save: the small text files a person or an agent writes, by content, a line in the index; a tool's file, one over the limit, a link and .ovh left out; nothing changed, nothing written"
  else bad "bin/vh history save (exit $rc, $rc2): $(printf '%s' "$a$b" | tail -c 500) $(diff "$t/before" "$t/after" | head -3)"; fi
  # a change: only it is stored again; list, with a file; diff; a file gone
  rm -f "$p/NOTES.md"
  printf '# 改过的\n' > "$p/BRIEF.md"; rm "$p/audio/script.txt"
  a=$(vh history save "$p" --json 2>&1); rc=$?
  b=$(vh history list "$p" --json 2>&1); c=$(vh history list "$p" BRIEF.md --json 2>&1)
  d=$(vh history diff "$p" BRIEF.md --at s1 --to s2 2>&1); e=$(vh history diff "$p" --json 2>&1); printf '再改\n' >> "$p/BRIEF.md"; f=$(vh history diff "$p/BRIEF.md" 2>&1)
  if [ $rc = 0 ] && python3 - "$a" "$b" "$c" "$e" <<'PY' && case "$d" in *'-'*'+# 改过的'*) true ;; *) false ;; esac && case "$f" in *'BRIEF.md (s2)'*'BRIEF.md (now)'*'+再改'*) true ;; *) false ;; esac
import json, sys
a, b, c, e = map(json.loads, sys.argv[1:])
s = a["snapshot"]
ok = s["id"] == "s2" and s["changed"] == ["BRIEF.md"] and s["removed"] == ["audio/script.txt"] and "audio/script.txt" not in s["files"]
ok = ok and [x["id"] for x in b["snapshots"]] == ["s1", "s2"] and b["snapshots"][0]["note"] == "第一次" and b["file"] is None and [x["id"] for x in c["snapshots"]] == ["s1", "s2"] and c["file"] == "BRIEF.md"
ok = ok and e["from"] == "s2" and e["to"] is None and e["files"] == [] and e["diff"] == ""
sys.exit(0 if ok else 1)
PY
  then ok "history: a change stores only what changed, a file gone is said; list and list <file>; diff between two snapshots and from the last to now, a unified diff"
  else bad "bin/vh history list and diff (exit $rc): $(printf '%s' "$a$b$c$e" | tail -c 400) | $d | $f"; fi
  # restore: an overwrite undone; the state before it saved first, so the restore can be undone; a file already so; a deleted one back
  cp "$p/BRIEF.md" "$t/good"; vh history save "$p" >/dev/null 2>&1
  printf 'overwritten by mistake\n' > "$p/BRIEF.md"
  a=$(vh history restore "$p" BRIEF.md --json 2>&1); rc=$?
  cmp -s "$p/BRIEF.md" "$t/good" || rc=9
  b=$(python3 -c 'import json, sys; print(json.loads(sys.argv[1])["undo"])' "$a" 2>&1)
  c=$(python3 -c 'import json, sys; print(json.loads(sys.argv[1])["saved_first"])' "$a" 2>&1)
  vh history restore "$p" BRIEF.md --at "$c" >/dev/null 2>&1; rc2=$?
  d=$(cat "$p/BRIEF.md")
  e=$(vh history restore "$p" BRIEF.md --at "$c" --json 2>&1)
  rm "$p/shots.json"; vh history restore "$p/shots.json" --at s1 >/dev/null 2>&1 || vh history restore "$p" shots.json >/dev/null 2>&1; [ -f "$p/shots.json" ] || rc=8
  if [ $rc = 0 ] && [ $rc2 = 0 ] && [ "$d" = "overwritten by mistake" ] && case "$b" in "bin/vh history restore "*" BRIEF.md --at "*) true ;; *) false ;; esac && python3 - "$a" "$e" <<'PY'
import json, sys
a, e = map(json.loads, sys.argv[1:])
sys.exit(0 if a["restored"] is True and a["file"] == "BRIEF.md" and a["from"] == "s3" and a["saved_first"] == "s4" and e["restored"] is False else 1)
PY
  then ok "history restore: an overwrite undone from the newest snapshot that differs; what was there saved first, and that restored in turn; a file already so left alone; a deleted file back"
  else bad "bin/vh history restore (exit $rc, $rc2): $(printf '%s' "$a" | tail -c 300) | '$d' | $e"; fi
  # what cannot be found, and what is refused; a bad line in the index; reading writes nothing and is not logged; save and restore are logged
  printf 'not json\n' >> "$p/.ovh/history/index.jsonl"
  rm -f "$p/.ovh/activity.jsonl"
  find "$p" -type f | sort > "$t/before"
  a=$(vh history list "$p" --json 2>&1); vh history diff "$p" --json >/dev/null 2>&1
  find "$p" -type f | sort > "$t/after"
  vh history restore "$p" BRIEF.md --at s99 --json >"$t/o1" 2>/dev/null; rc=$?
  vh history restore "$p" LESSONS.nope --json >"$t/o2" 2>/dev/null; rc2=$?
  vh history restore "$p" ../../x --at s1 --json >"$t/o3" 2>/dev/null; c=$?
  vh history diff "$p" nope.md --json >"$t/o4" 2>/dev/null; d=$?
  vh history save nope --json >"$t/o5" 2>/dev/null; e=$?
  if cmp -s "$t/before" "$t/after" && [ "$rc:$rc2:$c:$d:$e" = 1:1:2:1:2 ] && python3 - "$a" "$t" "$p" <<'PY'
import json, os, sys
a, t, p = sys.argv[1:]
codes = [json.load(open(f"{t}/o{i}"))["error"]["code"] for i in range(1, 6)]
ok = codes == ["not_found", "not_found", "usage", "not_found", "no_project"] and len(json.loads(a)["snapshots"]) >= 4 and not os.path.exists(f"{t}/x")
sys.exit(0 if ok else 1)
PY
  then ok "history: no such snapshot or file is exit 1, a way out of the project and no project exit 2, each in the error's shape; a bad index line is skipped; list and diff write nothing and log nothing"
  else bad "bin/vh history's failures (exit $rc, $rc2, $c, $d, $e): $(cat "$t"/o? | tail -c 500)"; fi
  # bin/vh gate saves on a page that went out; a save that fails does not stop it; a page refused is no save
  g="$t/g"; cp -R tools/fixtures/review/zh "$g"
  vh gate "$g" 1 --page >"$t/gate1" 2>&1; rc=$?
  n1=$(wc -l < "$g/.ovh/history/index.jsonl" | tr -d ' ')
  a=$(tail -n 1 "$g/.ovh/history/index.jsonl" | python3 -c 'import json, sys; d = json.loads(sys.stdin.read()); print(d["note"], "out/review/gate-1.json" in d["files"])' 2>&1)
  mv "$g/.ovh/history" "$t/kept-history"; printf 'not a folder\n' > "$g/.ovh/history"
  printf '# 又改\n' >> "$g/BRIEF.md"
  vh gate "$g" 1 --page >"$t/gate2" 2>&1; rc2=$?
  rm -f "$g/.ovh/history"; mkdir -p "$g/out/review"; printf 'not json' > "$g/out/review/gate-1.json"
  vh gate "$g" 1 --page >/dev/null 2>&1; c=$?
  if [ "$rc:$rc2:$c" = 0:0:2 ] && [ "$n1" = 1 ] && [ ! -e "$g/.ovh/history" ] && case "$a" in "gate 1: the page went out True") true ;; *) false ;; esac; then ok "gate: a page that went out is a snapshot of the text; a save that fails stops nothing; a page refused is no snapshot"
  else bad "gate's save (exit $rc, $rc2, $c, $n1 lines, '$a'): $(tail -c 300 "$t/gate1") | $(tail -c 300 "$t/gate2")"; fi
  # what a restore must never do: lose what is there now, say it saved what it did not, write outside the project or through a link; and what the store must never hold
  a=$(python3 - "$VH_BASH" "$ROOT" "$t" <<'PY' 2>&1
import glob, json, os, shlex, shutil, subprocess, sys, time
sh, root, t = sys.argv[1:]
vh = [sh, f"{root}/bin/vh"]
base = f"{t}/hp"
os.makedirs(base)
env = dict(os.environ, OVH_PROJECTS=base, PYTHONDONTWRITEBYTECODE="1")
bad = []
def V(*a):
    return subprocess.run([*vh, *a], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)
def J(r):
    try: return json.loads(r.stdout)
    except ValueError: return {}
def read(f):
    return open(f, encoding="utf-8").read()
def write(f, text):
    with open(f, "w", encoding="utf-8") as o: o.write(text)
def stored(p, word):
    return any(word.encode() in open(x, "rb").read() for x in glob.glob(f"{p}/.ovh/**", recursive=True) + glob.glob(f"{p}/.ovh/history/.*") if os.path.isfile(x))
n = [0]
def mk(name=None):
    n[0] += 1
    p = f"{base}/{name or 'h%d' % n[0]}"
    os.makedirs(f"{p}/audio"); os.makedirs(f"{p}/data")
    for f, x in (("BRIEF.md", "# BRIEF\n"), ("NOTES.md", "first text\n"), ("STYLE.md", "style one\n"), ("audio/script.txt", "script one\n")):
        write(f"{p}/{f}", x)
    V("history", "save", p, "--note", "s1")
    return p
def refused(p, what, f, *args):
    r = V("history", "restore", p, f, *args, "--json")
    e = J(r).get("error") or {}
    if r.returncode != 1 or e.get("code") != "refused":
        bad.append(f"{what}: exit {r.returncode}, {r.stdout[:300]}")
    return e.get("message") or ""
def undo_of(d):
    return subprocess.run([sh, *shlex.split(d["undo"].replace("bin/vh", f"{root}/bin/vh", 1))], capture_output=True, text=True, env=env, stdin=subprocess.DEVNULL)
# a file now over the limit, which save leaves out: refused, the file as it is, and what to do said; moved aside, the restore goes
p = mk(); big = "UNIQUE-CURRENT-TEXT\n" + "x" * (1 << 21)
write(f"{p}/NOTES.md", big)
m = refused(p, "a file over the limit", "NOTES.md", "--at", "s1")
if read(f"{p}/NOTES.md") != big or "over 1 MiB" not in m or not [x for x in os.listdir(p) if x == "NOTES.md"]:
    bad.append(f"a file over the limit was touched: {m}")
# a parent folder that is a link out of the project: nothing written through it; and a file that is a link: still the link, its target as it was
p = mk(); oa = f"{t}/outside-audio"; shutil.move(f"{p}/audio", oa); os.symlink(oa, f"{p}/audio"); write(f"{oa}/script.txt", "OUTSIDE current\n")
m = refused(p, "a parent that is a link", "audio/script.txt", "--at", "s1")
if read(f"{oa}/script.txt") != "OUTSIDE current\n" or "audio is a link" not in m:
    bad.append(f"a parent that is a link: {read(f'{oa}/script.txt')!r}, {m}")
p = mk(); out = f"{t}/shared-style.md"; write(out, "the shared style\n"); os.remove(f"{p}/STYLE.md"); os.symlink(out, f"{p}/STYLE.md")
m = refused(p, "a file that is a link", "STYLE.md", "--at", "s1")
if not os.path.islink(f"{p}/STYLE.md") or read(out) != "the shared style\n" or "STYLE.md is a link" not in m:
    bad.append(f"a file that is a link: link {os.path.islink(f'{p}/STYLE.md')}, {m}")
# a folder where the file was: refused, and nothing left beside it
p = mk(); os.remove(f"{p}/STYLE.md"); os.makedirs(f"{p}/STYLE.md")
refused(p, "a folder there", "STYLE.md", "--at", "s1")
if [x for x in os.listdir(p) if x.startswith(".STYLE")]:
    bad.append(f"a folder there: left {os.listdir(p)}")
# the index with a torn last line: what restore says it saved first is in list, and undo brings it back
p = mk(); idx = f"{p}/.ovh/history/index.jsonl"
write(f"{p}/NOTES.md", "second text\n"); V("history", "save", p)
b = open(idx, "rb").read(); open(idx, "wb").write(b[:-20])
write(f"{p}/NOTES.md", "TORN-CURRENT\n")
r = V("history", "restore", p, "NOTES.md", "--at", "s1", "--json"); d = J(r)
ids = [x["id"] for x in J(V("history", "list", p, "--json"))["snapshots"]]
if r.returncode != 0 or d.get("saved_first") not in ids:
    bad.append(f"a torn index: exit {r.returncode}, saved first {d.get('saved_first')}, list {ids}")
else:
    u = undo_of(d)
    if u.returncode != 0 or read(f"{p}/NOTES.md") != "TORN-CURRENT\n":
        bad.append(f"a torn index, undo: exit {u.returncode}, {u.stderr[-200:]}, {read(f'{p}/NOTES.md')!r}")
# a full disk (only part of the index's next line goes in): the save fails, the file is as it was; with room again the restore goes, and can be undone
p = mk(); idx = f"{p}/.ovh/history/index.jsonl"
write(f"{p}/NOTES.md", "FULL-CURRENT\n")
size = os.path.getsize(idx)
short = f"import os, sys\nsys.path.insert(0, {root + '/tools'!r})\nimport history\nreal = os.write\nos.write = lambda fd, b: real(fd, b[:40])\nsys.exit(history.main(sys.argv[1:]))"
r = subprocess.run([sys.executable, "-c", short, "restore", p, "NOTES.md", "--at", "s1", "--json"], capture_output=True, text=True, env=env)
if r.returncode != 1 or read(f"{p}/NOTES.md") != "FULL-CURRENT\n" or os.path.getsize(idx) != size + 40 or "40 of the" not in r.stderr:
    bad.append(f"a full disk: exit {r.returncode}, file {read(f'{p}/NOTES.md')!r}, index {os.path.getsize(idx)} from {size}, {r.stdout[:200]} {r.stderr[-200:]}")
r = V("history", "restore", p, "NOTES.md", "--at", "s1", "--json"); d = J(r)
if r.returncode != 0 or read(f"{p}/NOTES.md") != "first text\n" or undo_of(d).returncode != 0 or read(f"{p}/NOTES.md") != "FULL-CURRENT\n":
    bad.append(f"after the full disk: exit {r.returncode}, {d}")
# an object that is not what it was stored as: said, and the file as it is; the same text saved again heals it
p = mk(); sha = json.loads(open(f"{p}/.ovh/history/index.jsonl").readline())["files"]["NOTES.md"]; o = f"{p}/.ovh/history/objects/{sha}"; write(o, "rotted\n")
write(f"{p}/NOTES.md", "current\n")
r = V("history", "restore", p, "NOTES.md", "--at", "s1", "--json")
if r.returncode != 1 or (J(r).get("error") or {}).get("code") != "not_found" or read(f"{p}/NOTES.md") != "current\n":
    bad.append(f"a rotten object: exit {r.returncode}, {r.stdout[:200]}, {read(f'{p}/NOTES.md')!r}")
write(f"{p}/NOTES.md", "first text\n"); write(f"{p}/STYLE.md", "style one\n")
r = V("history", "save", p, "--json")
if read(o) != "first text\n":
    bad.append(f"a rotten object, saved again: {read(o)!r}")
# a hand-made index: no way into .git or the store, nor to a path the table does not keep; nothing is made
p = mk(); idx = f"{p}/.ovh/history/index.jsonl"; sha = json.loads(open(idx).readline())["files"]["NOTES.md"]; os.makedirs(f"{p}/.git/hooks")
with open(idx, "a") as f:
    f.write(json.dumps({"version": 1, "id": "s9", "t": 1, "at": "x", "note": None, "files": {w: sha for w in (".git/hooks/post-commit", ".ovh/evil.md", "film.html", "../evil.md", f"{t}/evil.md")}, "changed": [], "removed": []}) + "\n")
for w, there in ((".git/hooks/post-commit", f"{p}/.git/hooks/post-commit"), (".ovh/evil.md", f"{p}/.ovh/evil.md"), ("film.html", f"{p}/film.html"), ("../evil.md", f"{base}/evil.md"), (f"{t}/evil.md", f"{t}/evil.md")):
    r = V("history", "restore", p, w, "--at", "s9", "--json")
    if r.returncode != 2 or (J(r).get("error") or {}).get("code") != "usage" or os.path.exists(there):
        bad.append(f"a hand-made index, {w}: exit {r.returncode}, made {os.path.exists(there)}, {r.stdout[:160]}")
# spaces in the undo; the store out of a project's git
p = mk("有 空格 é"); f = "data/中 文 é.map.json"; write(f"{p}/{f}", "{\"a\": 1}\n"); V("history", "save", p); write(f"{p}/{f}", "{\"a\": 2}\n")
r = V("history", "restore", p, f, "--json"); d = J(r)
if r.returncode != 0 or read(f"{p}/{f}") != "{\"a\": 1}\n" or undo_of(d).returncode != 0 or read(f"{p}/{f}") != "{\"a\": 2}\n":
    bad.append(f"spaces in the undo: exit {r.returncode}, {d.get('undo')}")
g = subprocess.run(["git", "-C", p, "init", "-q"], capture_output=True)
if g.returncode == 0:
    c = subprocess.run(["git", "-C", p, "check-ignore", "-q", ".ovh/history/objects/x"], capture_output=True)
    if c.returncode != 0 or read(f"{p}/.ovh/history/.gitignore") != "*\n":
        bad.append(f"the store in a project's git: {c.returncode}")
# what looks like a key: the file left out by name, its text nowhere in the store; a --note filtered in the index, the log's note and its start line
key = "sk-ant-api03-SECRETVALUE1234567890abcdefgh"
p = mk(); write(f"{p}/NOTES.md", f"the key {key}\n"); write(f"{p}/STYLE.md", f"GEMINI_API_KEY=AQ1234567890abcdefgh12\n"); write(f"{p}/BRIEF.md", "# BRIEF\nsk-learn and hf_cache_dir are no keys, nor is 0123456789abcdef0123456789abcdef\n")
r = V("history", "save", p, "--note", f"token {key}", "--json"); d = J(r)
why = {x["path"]: x["why"] for x in d.get("skipped", [])}
if r.returncode != 0 or "holds what looks like a key" not in why.get("NOTES.md", "") or "holds what looks like a key" not in why.get("STYLE.md", "") or "BRIEF.md" in why or "BRIEF.md" not in d["snapshot"]["changed"] or d["snapshot"]["note"] != "token …":
    bad.append(f"a key in a file: exit {r.returncode}, {r.stdout[:400]}")
if stored(p, "SECRETVALUE") or stored(p, "AQ1234567890") or "SECRETVALUE" in r.stdout:
    bad.append(f"a key is in the store or the log: {[x for x in glob.glob(f'{p}/.ovh/**', recursive=True) if os.path.isfile(x) and b'SECRETVALUE' in open(x, 'rb').read()]}")
m = refused(p, "a key in what is there now", "NOTES.md", "--at", "s1")
if "SECRETVALUE" in m or "NOTES.md" not in m or read(f"{p}/NOTES.md") != f"the key {key}\n":
    bad.append(f"a key in what is there now: {m}")
d = J(V("history", "diff", p, "--json"))
if "SECRETVALUE" in d.get("diff", "x") or "NOTES.md" in d.get("files", ["NOTES.md"]) or "NOTES.md" not in [x["path"] for x in d.get("skipped", [])]:
    bad.append(f"a file left out, in diff: {str(d)[:300]}")
# a project called save, or x-save: bin/vh history save real's run is real's
for name in ("save", "2026-11-06-save"):
    os.makedirs(f"{base}/{name}"); write(f"{base}/{name}/BRIEF.md", "# x\n")
p = mk("real")
write(f"{p}/NOTES.md", "by name\n")
r = V("history", "save", "real")
if r.returncode != 0 or os.path.exists(f"{base}/save/.ovh") or os.path.exists(f"{base}/2026-11-06-save/.ovh") or not any(x.get("summary", "").startswith("s2") for x in map(json.loads, open(f"{p}/.ovh/activity.jsonl", encoding="utf-8"))):
    bad.append(f"a project called save: exit {r.returncode}, {os.listdir(f'{base}/save')}, {r.stderr[-200:]}")
# a name that is not UTF-8: left out with a word, and the record prints (real on a file system that takes one; on another, the same through the table's list)
sys.path.insert(0, f"{root}/tools")
import artifacts, history
real = artifacts.holdings
artifacts.holdings = lambda project, idx: {"time-map": ["data/\udcff.map.json"]}
files, left = history.tracked(mk())
artifacts.holdings = real
if files or left != [{"path": "data/\\xff.map.json", "why": "its name is not UTF-8"}]:
    bad.append(f"a name that is not UTF-8: {files}, {left}")
try:
    p = mk(); open(os.fsencode(f"{p}/data/") + b"\xff.map.json", "w").close()
except OSError:   # (macOS: refused by the file system)
    pass
else:
    r = V("history", "save", p, "--json")
    if r.returncode != 0 or not any("not UTF-8" in x["why"] for x in J(r).get("skipped", [])):
        bad.append(f"a raw name on disk: exit {r.returncode}, {r.stdout[:200]} {r.stderr[-200:]}")
# bin/vh gate with the lock held elsewhere: at most 2 s, said, the page out all the same
z = f"{t}/hz"; shutil.copytree(f"{root}/tools/fixtures/review/zh", z)
os.makedirs(f"{z}/.ovh/history", exist_ok=True); write(f"{z}/NOTES.md", "more\n")
holder = subprocess.Popen([sys.executable, "-c", f"import fcntl, os, time\nf = os.open({z + '/.ovh/history/.lock'!r}, os.O_WRONLY | os.O_CREAT)\nfcntl.flock(f, fcntl.LOCK_EX)\nprint('held', flush=True)\ntime.sleep(60)\n"], stdout=subprocess.PIPE, text=True)
holder.stdout.readline()
t0 = time.time()
r = V("gate", z, "1", "--page", "--json")
took = time.time() - t0
holder.kill(); holder.wait()
if r.returncode != 0 or took > 20 or "no snapshot of this page" not in r.stderr or not J(r).get("page"):
    bad.append(f"gate with the lock held: exit {r.returncode}, {took:.1f} s, {r.stderr[-300:]}")
print("\n".join(bad) or "ok")
PY
  )
  [ "$a" = ok ] && ok "history restore: what is there now is read back from the snapshot first, or nothing is written (over the limit, a key in it, a full disk); no link on the way, no folder, no path the table does not keep; a torn index takes the next line whole; a rotten object is said, and healed; the undo quotes its words. The store holds no key, stays out of a project's git, and gate waits at most 2 s for it" \
    || bad "bin/vh history's safety: $(printf '%s' "$a" | tail -c 1800)"
  # bin/vh clean leaves it, and it still restores
  mkdir -p "$p/out/frames"; : > "$p/out/frames/a.png"; : > "$p/out/final.mp4"
  OVH_TRASH_DIR="$t/trash" vh clean "$p" --yes >"$t/clean" 2>&1; rc=$?
  n1=$(find "$p/.ovh/history" -type f | wc -l | tr -d ' ')
  printf 'again\n' > "$p/REVIEW.md"; vh history restore "$p" REVIEW.md >/dev/null 2>&1; rc2=$?
  a=$(cat "$p/REVIEW.md")
  if [ "$rc:$rc2" = 0:0 ] && [ "$n1" -gt 2 ] && [ ! -e "$p/out/frames/a.png" ] && [ "$a" != again ]; then ok "clean: leaves .ovh/history, and a restore works after it"
  else bad "history after bin/vh clean (exit $rc, $rc2, $n1 files, '$a'): $(tail -c 300 "$t/clean")"; fi
  rm -rf "$t"
}
