# shellcheck shell=bash

# bin/vh textcheck on its fixture (tools/textcheck/fixture/index.html: one read per case), with whatever headless Chrome
# the machine has (GitHub's runners come with Chrome); without one a skip on a machine of one's own, a failure on CI
# (no_chrome)
textcheck_checks() {
  local t a rc
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  a=$(vh textcheck tools/textcheck/fixture --out "$t/out" --json 2>&1 >"$t/tc.json"); rc=$?   # (--json: the record on stdout, the lines on stderr)
  case "$rc:$a" in 2:*"needs a headless Chrome"*) no_chrome "textcheck"; rm -rf "$t"; return ;; esac
  if [ $rc = 1 ] && python3 "$ROOT/tools/ci/py/textcheck_checks/textcheck_reads.py" "$t/out/textcheck.json" </dev/null
  then ok "textcheck: covered, faint, out-of-frame and captioned-over reads fail (exit 1); outlined, kinetic and split reads pass; a late read, a faint line outside the registry and a caption over a bright band warn"
  else bad "textcheck on its fixture (exit $rc): $(printf '%s' "$a" | tail -c 1200)"; fi
  if b=$(python3 "$ROOT/tools/ci/py/textcheck_checks/textcheck_json.py" "$t/tc.json" </dev/null 2>&1) && case "$a" in *"read(s) covered"*) true ;; *) false ;; esac
  then ok "textcheck --json: the record on stdout says what textcheck.json says (four reads fail, the warnings by kind), the lines on stderr"
  else bad "textcheck --json: $b"; fi
  # without the contract: nothing can be drawn on demand, so exit 2 and say what to add
  sed 's/window.__vh = { draw, texts: TEXTS };//' tools/textcheck/fixture/index.html > "$t/index.html"
  a=$(vh textcheck "$t" --out "$t/out2" 2>&1); rc=$?
  case "$rc:$a" in 2:*"window.film = { frame"*) ok "textcheck without the page contract exits 2 and names the line to add" ;;
    *) bad "textcheck without the contract: exit $rc: $(printf '%s' "$a" | tail -c 800)" ;; esac
  # the same fixture written with the page contract (window.film) instead of window.__vh: the same verdicts
  sed 's/window.__vh = { draw, texts: TEXTS };/window.film = { frame: draw, duration: 4, texts: TEXTS };/' tools/textcheck/fixture/index.html > "$t/index.html"
  a=$(vh textcheck "$t" --out "$t/out3" 2>&1); rc=$?
  if [ $rc = 1 ] && python3 -c "import json, sys; d = json.load(open(sys.argv[1], encoding='utf-8')); s = {r['text']: r['status'] for r in d['reads']}; sys.exit(0 if (s.get('CLEAR'), s.get('COVERED'), s.get('NOWHERE')) == ('ok', 'fail', 'not drawn') else 1)" "$t/out3/textcheck.json"
  then ok "textcheck reads window.film as it reads window.__vh"; else bad "textcheck with window.film (exit $rc): $(printf '%s' "$a" | tail -c 800)"; fi
  # the interface over the scene (window.film.ui and frame(t, { layer: "scene" })): a dashed line across the bar and a
  # busy picture under the caption are said, each once, the shaded and grainy paper is not; a warning, exit 0. A page whose
  # scene layer draws the interface too is said so, not checked
  a=$(vh textcheck tools/textcheck/fixture/ui.html --out "$t/out4" 2>&1); rc=$?
  if [ $rc = 0 ] && python3 -c "import json, sys; d = json.load(open(sys.argv[1])); g = [(s['name'], s['from'], s['to'], s['busy']) for s in d['ui']['spans']]; sys.exit(0 if g == [('chapter bar', 2.5, 3.5, False), ('caption', 4.5, 5.5, True)] else 1)" "$t/out4/textcheck.json"
  then ok "textcheck: a line crossing the chapter bar and a busy picture under the caption are said (scene drawn alone, shading and grain left out), exit 0"
  else bad "textcheck on the interface fixture (exit $rc): $(printf '%s' "$a" | tail -c 800)"; fi
  mkdir -p "$t/ig" && sed 's/if (!(o \&\& o.layer === "scene")) ui(t);/ui(t);/' tools/textcheck/fixture/ui.html > "$t/ig/index.html"
  a=$(vh textcheck "$t/ig" --out "$t/out5" 2>&1); rc=$?
  case "$rc:$a" in 0:*'frame(t, { layer: "scene" }) drew the chapter bar too'*) ok "textcheck: a page whose scene layer draws its interface too is said so, and that pass skipped" ;;
    *) bad "textcheck on a page that ignores the scene layer (exit $rc): $(printf '%s' "$a" | tail -c 600)" ;; esac
  rm -rf "$t"
}
