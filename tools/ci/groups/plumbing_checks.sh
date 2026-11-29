# shellcheck shell=bash

plumbing_checks() {   # the repository's own development tools, each on a made-up repository: tools/changes.py (the change
  # notes in changes/ and the release that gathers them into CHANGELOG.md) and tools/ci_select.py (which groups a change
  # needs; tools/ci.sh --changed runs them), then tools/ci.sh --changed itself on a one-group table
  local t r k m a b d rc rc2; t=$(mktemp -d "${TMPDIR:-/tmp}/vh-plumbing.XXXXXX")
  cat > "$t/test.py" <<'PY'
import os, shutil, subprocess, sys
t, ROOT = sys.argv[1], sys.argv[2]
env = dict({k: v for k, v in os.environ.items() if k not in ("OVH_CI_SHARDS", "OVH_CI_PATHS")}, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", GIT_AUTHOR_NAME="ci", GIT_AUTHOR_EMAIL="ci@example.invalid",
           GIT_COMMITTER_NAME="ci", GIT_COMMITTER_EMAIL="ci@example.invalid")
def git(*a, cwd, when=None):
    e = dict(env, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when) if when else env
    p = subprocess.run(["git", *a], cwd=cwd, env=e, capture_output=True, text=True)
    if p.returncode: sys.exit(f"setup: git {' '.join(a)}: {p.stderr.strip()}")
    return p.stdout.strip()
def run(repo, tool, *a):
    p = subprocess.run([sys.executable, f"tools/{tool}", *a], cwd=repo, env=env, capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr
def put(repo, rel, text):
    os.makedirs(os.path.dirname(os.path.join(repo, rel)) or repo, exist_ok=True)
    with open(os.path.join(repo, rel), "w", encoding="utf-8") as f: f.write(text)
def read(repo, rel): return open(os.path.join(repo, rel), encoding="utf-8").read()
def report(problems, what): print(("bad\t" if problems else "ok\t") + what + (": " + "; ".join(problems) if problems else ""))
def repo(name, tools):
    d = os.path.join(t, name); os.makedirs(os.path.join(d, "tools")); git("init", "-q", cwd=d)
    for f in tools: shutil.copy(os.path.join(ROOT, "tools", f), os.path.join(d, "tools", f))
    return d

# ---- tools/changes.py ----
c = repo("notes", ["changes.py"])
put(c, "CHANGELOG.md", "# Changelog\n\n## Unreleased\n\n**Old one**\n- Why: before notes\n\n**Old two**\n- two\n\n## v0.1.0 — 2026-01-01\n\n**First**\n- first\n")
put(c, "CITATION.cff", 'cff-version: 1.2.0\nversion: "0.1.0"\ndate-released: "2026-01-01"\n')
put(c, "changes/README.md", "what the folder is for\n"); put(c, ".gitignore", ".DS_Store\n")
put(c, "changes/a-first.md", "**Older note**\n- Why: landed first\n"); git("add", "-A", cwd=c); git("commit", "-q", "-m", "a", cwd=c, when="2026-02-01T00:00:00")
put(c, "changes/b-second.md", "**Newer note**\n- Why: landed second\n"); git("add", "-A", cwd=c); git("commit", "-q", "-m", "b", cwd=c, when="2026-02-01T00:00:00")   # the same second
put(c, "changes/aaa-working.md", "**Not committed yet**\n- still being written\n"); put(c, "changes/.DS_Store", "Finder's\n")   # (ignored: no note)
rc, out, err = run(c, "changes.py", "check"); p = [] if rc == 0 and "3 note(s)" in out and "2 entry(ies)" in out else [f"check: exit {rc}: {out}{err}"]
rc, out, err = run(c, "changes.py", "show", "--titles")
want = ["- Not committed yet  (changes/aaa-working.md)", "- Newer note  (changes/b-second.md)", "- Older note  (changes/a-first.md)",
        "- Old one  (CHANGELOG.md)", "- Old two  (CHANGELOG.md)"]
if rc or out.splitlines() != want: p.append(f"show --titles: exit {rc}: {out!r}")
rc, out, err = run(c, "changes.py", "show")
if rc or not out.startswith("**Not committed yet**\n- still being written\n\n**Newer note**") or "**Old two**\n- two" not in out: p.append(f"show: {out[:200]!r}")
report(p, "changes.py: check counts the notes (a file git ignores is none) and the Unreleased entries; show lists them newest first (a note not committed, then by the commit that added it, two in one second the later first, then ## Unreleased)")
put(c, "changes/Bad_Name.md", "**x**\n- y\n"); put(c, "changes/no-title.md", "just text\n"); put(c, "changes/two.md", "**One**\n- a\n\n**Two**\n- b\n"); put(c, "changes/bare.md", "**Only a title**\n")
rc, out, err = run(c, "changes.py", "check")
rc2, out2, err2 = run(c, "changes.py", "release", "v0.2.0")
p = [] if rc == 1 and all(s in out for s in ("changes/Bad_Name.md: a note is", "changes/no-title.md: its first line is not a bold title", "changes/two.md: it holds two entries", "changes/bare.md: it has a title and nothing under it")) else [f"check: exit {rc}: {out}"]
if rc2 != 1 or "malformed" not in err2 or read(c, "CHANGELOG.md").count("## Unreleased") != 1: p.append(f"release over malformed notes: exit {rc2}: {err2[-200:]}")
report(p, "changes.py: check names a bad file name, a missing title, two entries in one note and a title alone; release refuses while one is there")
for f in ("Bad_Name", "no-title", "two", "bare"): os.remove(os.path.join(c, "changes", f + ".md"))
before = read(c, "CHANGELOG.md")
rc, out, err = run(c, "changes.py", "release", "v0.2.0", "--date", "2026-04-01")
report([] if rc == 1 and "not committed" in err and "changes/aaa-working.md" in err and read(c, "CHANGELOG.md") == before and os.path.exists(os.path.join(c, "changes/aaa-working.md"))
       else [f"exit {rc}: {err[-200:]}"], "changes.py release: a note not committed is refused (release deletes what it takes), nothing written")
git("add", "-A", cwd=c); git("commit", "-q", "-m", "c", cwd=c)
rc, out, err = run(c, "changes.py", "release", "v0.2.0", "--date", "2026-04-01", "--dry-run")
p = [] if rc == 0 and read(c, "CHANGELOG.md") == before and os.path.exists(os.path.join(c, "changes/a-first.md")) and "## v0.2.0 — 2026-04-01" in out else [f"dry run: exit {rc}: {out}{err}"]
rc, out, err = run(c, "changes.py", "release", "v0.2.0", "--date", "2026-04-01")
log, cff = read(c, "CHANGELOG.md"), read(c, "CITATION.cff")
want = ("# Changelog\n\nWhat changed since the last release is in `changes/`, one file a change; `python3 tools/changes.py show` prints it.\n\n"
        "## v0.2.0 — 2026-04-01\n\n**Not committed yet**\n- still being written\n\n**Newer note**\n- Why: landed second\n\n**Older note**\n- Why: landed first\n\n"
        "**Old one**\n- Why: before notes\n\n**Old two**\n- two\n\n## v0.1.0 — 2026-01-01\n\n**First**\n- first\n")
if rc or log != want: p.append(f"release: exit {rc}: {log!r}")
if sorted(os.listdir(os.path.join(c, "changes"))) != [".DS_Store", "README.md"]: p.append(f"left in changes/: {os.listdir(os.path.join(c, 'changes'))}")
if 'version: "0.2.0"' not in cff or 'date-released: "2026-04-01"' not in cff: p.append(f"CITATION.cff: {cff!r}")
git("add", "-A", cwd=c); git("commit", "-q", "-m", "release v0.2.0", cwd=c)
report(p, "changes.py release: --dry-run writes nothing; then CHANGELOG.md has the version with the notes newest first and the Unreleased entries after them, a line saying where changes go now, no ## Unreleased; the notes deleted, README.md and the ignored .DS_Store kept; CITATION.cff has the version and day")
rc, out, err = run(c, "changes.py", "release", "v0.2.0"); rc2, out2, err2 = run(c, "changes.py", "release", "v0.3.0")
rc3, out3, err3 = run(c, "changes.py", "show", "v0.2.0"); rc4, out4, err4 = run(c, "changes.py", "show")
put(c, "changes/next.md", "**Next**\n- after\n"); git("add", "-A", cwd=c); git("commit", "-q", "-m", "next", cwd=c)
rc5, out5, err5 = run(c, "changes.py", "release", "v0.3.0", "--date", "2026-05-01")
p = [] if (rc, rc2, rc3, rc4, rc5) == (1, 1, 0, 0, 0) and "already" in err and "nothing to release" in err2 else [f"exits {rc}, {rc2}, {rc3}, {rc4}, {rc5}: {err}{err2}"]
if not out3.startswith("**Not committed yet**") or "## " in out3 or "nothing has changed since the last release (v0.2.0)" not in out4: p.append(f"show: {out3[:80]!r} | {out4!r}")
if read(c, "CHANGELOG.md").count("What changed since the last release") != 1 or "## v0.3.0 — 2026-05-01\n\n**Next**\n- after\n\n## v0.2.0" not in read(c, "CHANGELOG.md"): p.append("a second release: " + read(c, "CHANGELOG.md")[:300])
report(p, "changes.py: a version there already and nothing to release are exit 1; show vX.Y.Z prints that section alone; a second release goes on top and says where changes go once")
git("add", "-A", cwd=c); git("commit", "-q", "-m", "release v0.3.0", cwd=c)
put(c, "CITATION.cff", 'cff-version: 1.2.0\nversion: "0.3.0"\n'); put(c, "changes/later.md", "**Later**\n- l\n"); git("add", "-A", cwd=c); git("commit", "-q", "-m", "later", cwd=c)
before = read(c, "CHANGELOG.md"); rc, out, err = run(c, "changes.py", "release", "v0.4.0")
report([] if rc == 1 and "no date-released: line" in err and read(c, "CHANGELOG.md") == before and os.path.exists(os.path.join(c, "changes/later.md"))
       else [f"exit {rc}: {err[-200:]}"], "changes.py release: a CITATION.cff without its date-released line is refused, nothing written (it never says it wrote what it could not)")
o = repo("order", ["changes.py"])
put(o, "CHANGELOG.md", "# Changelog\n\n## Unreleased\n\n## v0.1.0 — 2026-01-01\n\n**First**\n- first\n"); git("add", "-A", cwd=o); git("commit", "-q", "-m", "start", cwd=o)
put(o, "changes/n1.md", "**Note one**\n- 1\n"); git("add", "-A", cwd=o); git("commit", "-q", "-m", "n1", cwd=o)
put(o, "CHANGELOG.md", read(o, "CHANGELOG.md").replace("## Unreleased\n\n", "## Unreleased\n\n**Landed the old way**\n- later than note one\n\n")); git("add", "-A", cwd=o); git("commit", "-q", "-m", "old", cwd=o)
put(o, "changes/n3.md", "**Note three**\n- 3\n"); git("add", "-A", cwd=o); git("commit", "-q", "-m", "n3", cwd=o)
rc, out, err = run(o, "changes.py", "show", "--titles")
report([] if rc == 0 and out.splitlines() == ["- Note three  (changes/n3.md)", "- Landed the old way  (CHANGELOG.md)", "- Note one  (changes/n1.md)"] else [f"exit {rc}: {out!r}"],
       "changes.py: an Unreleased entry goes by the commit that wrote its title (git blame), so one that landed between two notes is listed between them")

# ---- tools/ci_select.py ----
s = repo("select", ["ci_select.py"])
# tools/ci.sh, the helpers it sources (tools/ci/lib.sh) and a file a group (| keeps their lines off the start of a line
# of tools/ci.sh's files)
lines = lambda text: "".join(x[1:] + "\n" for x in text.splitlines() if x)
put(s, "tools/ci.sh", lines("""
|#!/usr/bin/env bash
|source tools/ci/lib.sh
|for f in tools/ci/groups/*.sh; do source "$f"; done
|TOP=1
|usage="usage"
|case $1 in all) a_checks; b_checks; c_checks ;; esac
"""))
put(s, "tools/ci/lib.sh", lines("""
|ok() { echo ok; }
|shared() { echo shared; }
"""))
put(s, "tools/ci/groups/a_checks.sh", lines("""
|a_checks() {
|  shared
|  echo a
|}
"""))
put(s, "tools/ci/groups/b_checks.sh", lines("""
|only_b() { echo b; }
|
|# c's own comment
|b_checks() {
|  only_b
|  echo b
|}
"""))
put(s, "tools/ci/groups/c_checks.sh", lines("""
|# what c checks
|c_checks() {
|  shared
|  echo c
|}
"""))
put(s, "tools/ci-shards.txt", "# the groups\na_checks 1\nb_checks 1\nc_checks 1\n")
put(s, "tools/ci-paths.txt", "always a_checks\ndocs/**\nsrc/x.py c_checks\nsrc/all.py ALL\n")
put(s, "docs/a.md", "a\n"); put(s, "src/x.py", "x\n"); put(s, "src/all.py", "y\n"); put(s, "src/other.py", "z\n")
git("add", "-A", cwd=s); git("commit", "-q", "-m", "base", cwd=s); base = git("rev-parse", "HEAD", cwd=s)
def sel(change, *extra):
    git("checkout", "-q", "-f", base, cwd=s); git("clean", "-q", "-fd", cwd=s)
    change()
    rc, out, err = run(s, "ci_select.py", base, *extra)
    return out.split() if rc == 0 else f"exit {rc}: {err.strip()[-200:]}"
def edit(rel, old, new): put(s, rel, read(s, rel).replace(old, new, 1))
cases = [
    ("nothing changed", lambda: None, ["a_checks"]),
    ("a new file under docs/ (not added to git)", lambda: put(s, "docs/b.md", "b\n"), ["a_checks"]),
    ("a file under docs/ whose name has a space and Chinese in it", lambda: put(s, "docs/立意 卡.md", "c\n"), ["a_checks"]),
    ("src/x.py", lambda: put(s, "src/x.py", "x2\n"), ["a_checks", "c_checks"]),
    ("a path no line matches", lambda: put(s, "src/other.py", "z2\n"), ["a_checks", "b_checks", "c_checks"]),
    ("a path whose line says ALL", lambda: put(s, "src/all.py", "y2\n"), ["a_checks", "b_checks", "c_checks"]),
    ("a line inside b_checks", lambda: edit("tools/ci/groups/b_checks.sh", "  echo b\n", "  echo bb\n"), ["a_checks", "b_checks"]),
    ("the comment just above c_checks", lambda: edit("tools/ci/groups/c_checks.sh", "# what c checks", "# what c checks, said better"), ["a_checks", "c_checks"]),
    ("a helper only b_checks calls", lambda: edit("tools/ci/groups/b_checks.sh", "only_b() { echo b; }", "only_b() { echo bee; }"), ["a_checks", "b_checks"]),
    ("a helper a_checks and c_checks call", lambda: edit("tools/ci/lib.sh", "shared() { echo shared; }", "shared() { echo all; }"), ["a_checks", "c_checks"]),
    ("code at the top", lambda: edit("tools/ci.sh", "TOP=1", "TOP=2"), ["a_checks", "b_checks", "c_checks"]),
    ("the dispatch", lambda: edit("tools/ci.sh", "all) a_checks;", "all|every) a_checks;"), ["a_checks", "b_checks", "c_checks"]),
    ("a group's function taken out", lambda: edit("tools/ci/groups/b_checks.sh", "# c's own comment\nb_checks() {\n  only_b\n  echo b\n}\n", ""), ["a_checks", "b_checks", "c_checks"]),
    ("a blank line between two functions", lambda: edit("tools/ci/groups/b_checks.sh", "}\n\n# c's own comment", "}\n\n\n# c's own comment"), ["a_checks"]),
    ("a helper taken out right above another function", lambda: edit("tools/ci/groups/b_checks.sh", "only_b() { echo b; }\n", ""), ["a_checks", "b_checks", "c_checks"]),
    ("the comment above c_checks taken out", lambda: edit("tools/ci/groups/c_checks.sh", "# what c checks\n", ""), ["a_checks", "c_checks"]),
    ("a new group with its line in the table", lambda: (put(s, "tools/ci/groups/d_checks.sh", "d_checks() {\n  echo d\n}\n"), put(s, "tools/ci-shards.txt", read(s, "tools/ci-shards.txt") + "d_checks 1\n")), ["a_checks", "d_checks"]),
    ("only a group's seconds in the table", lambda: edit("tools/ci-shards.txt", "b_checks 1", "b_checks 9"), ["a_checks"]),
]
p = [f"{what}: {got} (want {want})" for what, change, want in cases if (got := sel(change)) != want]
report(p, f"ci_select.py: {len(cases)} kinds of change map to the groups they need (a path by its line in the table, none or ALL every group; tools/ci.sh by the function a change is in, a helper by its callers, a comment by the function below it, a blank line between functions none, the top and a function taken out every group; a group the table adds)")
git("checkout", "-q", "-f", base, cwd=s); git("clean", "-q", "-fd", cwd=s); put(s, "src/other.py", "z3\n"); put(s, "src/x.py", "x3\n")
rc, out, err = run(s, "ci_select.py", base, "--why"); rc2, out2, err2 = run(s, "ci_select.py", "no-such-ref")
p = [] if rc == 0 and "src/other.py" in err and "every group: no line of tools/ci-paths.txt matches it" in err and "src/x.py" in err and "c_checks" in err and "so: every group" in err else [f"--why: {err}"]
if rc2 != 2 or "no commit no-such-ref" not in err2: p.append(f"a base that is not there: exit {rc2}: {err2}")
report(p, "ci_select.py: --why says what each path runs and why; a base that is not there is exit 2")
# --check follows a narrow line's files to what reaches them: a module a tool imports that a bin/vh command runs, a
# folder that tool names, a module the top of bin/vh reaches (every command), a tool only tools/ci.sh runs
d = repo("reach", ["ci_select.py"])
put(d, "tools/ci.sh", lines("""
|#!/usr/bin/env bash
|source tools/ci/lib.sh
|for f in tools/ci/groups/*.sh; do source "$f"; done
|usage="usage"
"""))
put(d, "tools/ci/lib.sh", lines("""
|vh() { bash bin/vh "$@"; }
"""))
put(d, "tools/ci/groups/a_checks.sh", lines("""
|a_checks() {
|  vh other
|}
"""))
put(d, "tools/ci/groups/b_checks.sh", lines("""
|b_checks() {
|  vh use x
|}
"""))
put(d, "tools/ci/groups/c_checks.sh", lines("""
|c_checks() {
|  python3 tools/solo.py
|}
"""))
put(d, "bin/vh", "".join(x[1:] + "\n" for x in """
|#!/usr/bin/env bash
|set -euo pipefail
|cmd_use() { python3 "$ROOT/tools/user.py" "$@"; }
|helper() { python3 "$ROOT/tools/hub.py"; }
|cmd_other() { echo other; }
|helper
|case "${1:-help}" in
|  use) shift; cmd_use "$@" ;;
|  other) shift; cmd_other "$@" ;;
|esac
""".splitlines() if x))
put(d, "tools/commands.json", '{"commands": [{"name": "use"}, {"name": "other"}]}\n')
put(d, "tools/ci-shards.txt", "a_checks 1\nb_checks 1\nc_checks 1\n")
put(d, "tools/lib.py", "X = 1\n"); put(d, "tools/user.py", "import lib\nfrom pathlib import Path\nprint(Path('.') / 'docs', lib.X)\n")
put(d, "tools/hubbed.py", "Y = 2\n"); put(d, "tools/hub.py", "import hubbed\n"); put(d, "tools/solo.py", "print(1)\n"); put(d, "docs/a.md", "a\n")
put(d, "tools/ci-paths.txt", "always a_checks\ntools/lib.py\ndocs/**\ntools/hubbed.py c_checks\ntools/solo.py c_checks\n")
git("add", "-A", cwd=d); git("commit", "-q", "-m", "reach", cwd=d)
rc, out, err = run(d, "ci_select.py", "--check"); rc2, out2, err2 = run(d, "ci_select.py", "--suggest")
p = [] if rc == 1 else [f"--check: exit {rc}"]
p += [f"--check said nothing of: {w}" for w in ("tools/lib.py also reaches b_checks (b_checks: tools/lib.py ← tools/user.py ← bin/vh use)",
      "docs/** also reaches b_checks", "tools/hubbed.py reaches every group (tools/hubbed.py ← tools/hub.py ← bin/vh, outside any one command)") if w not in out]
if "tools/solo.py" in out: p.append(f"--check flagged tools/solo.py, which only c_checks runs: {out}")
if rc2 or [x.split() for x in out2.splitlines()] != [["tools/lib.py", "b_checks", "#", "was:"], ["docs/**", "b_checks", "#", "was:"], ["tools/hubbed.py", "ALL"], ["tools/solo.py", "c_checks"]]:
    p.append(f"--suggest: exit {rc2}: {out2!r}")
report(p, "ci_select.py --check: a narrow line misses the group whose bin/vh command runs a tool that imports its module, or names its folder; a module the top of bin/vh reaches reaches every group; --suggest says what each line must name")
print("end")
PY
  python3 "$t/test.py" "$t" "$ROOT" > "$t/out" 2>&1; r=$?
  while IFS=$'\t' read -r k m; do
    case $k in ok) ok "$m" ;; bad) bad "$m" ;; esac
  done < "$t/out"
  grep -qx end "$t/out" || bad "plumbing: the test stopped (exit $r): $(tail -n 3 "$t/out" | tr '\n' ' ')"
  # the table of this repository: each group it names is a group, each pattern a tracked file; bash finds every group
  if a=$(python3 tools/ci_select.py --check 2>&1); then ok "$a"; else bad "tools/ci_select.py --check: $a"; fi
  # the same under the system's bash when the first bash is another: macOS's 3.2 says a function with a heredoc in it
  # starts further down than it does (CI's macOS shards have it first; a Mac with Homebrew's bash runs both here)
  if [ -x /bin/bash ] && [ "$(/bin/bash -c 'echo $BASH_VERSION')" != "$(bash -c 'echo $BASH_VERSION')" ]; then
    d=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); ln -s /bin/bash "$d/bash"
    if a=$(PATH="$d:$PATH" python3 tools/ci_select.py --check 2>&1); then ok "tools/ci_select.py --check under the system's bash too ($(/bin/bash -c 'echo $BASH_VERSION'))"
    else bad "tools/ci_select.py --check under the system's bash: $a"; fi
    rm -rf "$d"
  fi
  # tools/ci.sh --changed on a one-group table: that group runs, the run says it was not a full one; a base that is not there stops it (exit 2)
  printf 'readpath_report 0\n' > "$t/one.txt"; printf 'always readpath_report\n' > "$t/paths.txt"
  a=$(OVH_CI_SHARDS="$t/one.txt" OVH_CI_PATHS="$t/paths.txt" tools/ci.sh --changed HEAD 2>&1); rc=$?
  b=$(OVH_CI_SHARDS="$t/one.txt" OVH_CI_PATHS="$t/paths.txt" tools/ci.sh --changed no-such-ref 2>&1); rc2=$?
  if [ "$rc:$rc2" = 0:2 ] && grep -q 'readpath_report' <<<"$a" && grep -q "Ran 1 of the $(groups_in "$ROOT/tools/ci-shards.txt" | wc -l | tr -d ' ') groups" <<<"$a" \
     && grep -q 'all checks passed' <<<"$a" && grep -q 'no commit no-such-ref' <<<"$b" && ! grep -q 'all checks passed' <<<"$b"
  then ok "tools/ci.sh --changed: runs the groups the change needs and says how many of all it ran; a base that is not there is exit 2"
  else bad "tools/ci.sh --changed (exit $rc, $rc2): $(printf '%s | %s' "$a" "$b" | tail -c 500)"; fi
  rm -rf "$t"
}
