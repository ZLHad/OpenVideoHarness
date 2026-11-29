# shellcheck shell=bash

# bin/vh textcheck on its fixture (tools/textcheck/fixture/index.html: one read per case), with whatever headless Chrome
# the machine has (GitHub's runners come with Chrome); without one a skip on a machine of one's own, a failure on CI
# (no_chrome)
textcheck_checks() {
  local t a rc
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  a=$(vh textcheck tools/textcheck/fixture --out "$t/out" 2>&1); rc=$?
  case "$rc:$a" in 2:*"needs a headless Chrome"*) no_chrome "textcheck"; rm -rf "$t"; return ;; esac
  if [ $rc = 1 ] && python3 - "$t/out/textcheck.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1], encoding="utf-8"))
got = {r["text"]: (r["status"], sorted(f for f in ((r.get("worst") or {}).get("flags") or []) if f != "unstable")) for r in d["reads"]}
want = {"CLEAR": ("ok", []), "COVERED": ("fail", ["covered"]), "FAINT": ("fail", ["contrast"]), "OUTLINED": ("ok", []), "KINETIC": ("ok", []),
        "TWO · PARTS": ("ok", []), "GONE": ("fail", ["outside"]), "HIDDEN": ("fail", ["caption"]), "LATE": ("ok", []), "NOWHERE": ("not drawn", [])}
bad = [f"{k}: got {got.get(k)}, want {v}" for k, v in want.items() if got.get(k) != v]
late = [r for r in d["reads"] if r["text"] == "LATE"]
if not late or late[0].get("missingAt") != [0.4]: bad.append(f"LATE: missing at {late[0].get('missingAt') if late else None}, want [0.4]")
flagged = [e["text"] for e in d["extra"] if e["flagged"]]
if flagged != ["ghost"]: bad.append(f"outside the registry: flagged {flagged}, want ['ghost']")
bright = [c["text"] for c in d["captions"] if c["worst"]["close"] > 0.12]
if bright != ["a caption over a bright band"]: bad.append(f"captions over a bright picture: {bright}")
print("\n".join(bad))
sys.exit(1 if bad else 0)
PY
  then ok "textcheck: covered, faint, out-of-frame and captioned-over reads fail (exit 1); outlined, kinetic and split reads pass; a late read, a faint line outside the registry and a caption over a bright band warn"
  else bad "textcheck on its fixture (exit $rc): $(printf '%s' "$a" | tail -c 1200)"; fi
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
