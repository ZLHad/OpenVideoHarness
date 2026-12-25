# shellcheck shell=bash

new_checks() {   # bin/vh new: how a type may be written; a scaffold that fails keeps the project and says what finishes it (no ✓, exit 1);
  # --json. Offline stand-ins for npm and HyperFrames
  local t p q a b c d e x rc rc2 rc3
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  local -x OVH_ENGINE_CACHE="$t/engines"
  if a=$(VH_BASH="$VH_BASH" python3 "$ROOT/tools/ci/py/new_checks/new_tree.py" 2>&1 </dev/null); then ok "$a"; else bad "$a"; fi
  a=""
  for x in math 01 01-math-science-explainer math-science-explainer video-types/01-math-science-explainer.md; do
    rm -rf "$t/ty"; vh new "$x" ty --dir "$t/ty" >/dev/null 2>&1 || a="$a | $x: exit $?"
    grep -q '^- Type doc: `video-types/01-math-science-explainer.md`' "$t"/ty/*-ty/BRIEF.md 2>/dev/null || a="$a | $x: the BRIEF's type doc"
  done
  grep -q '^- Engine: Manim CE$' "$t"/ty/*-ty/BRIEF.md || a="$a | the BRIEF's Engine line is not the type's"
  [ ! -e "$(ls -d "$t"/ty/*-ty)/TASTE_CHECKLIST.md" ] || a="$a | a TASTE_CHECKLIST.md was copied in (the checklist is read from templates/)"
  b=$(vh new knowledge-short ci-x --watch feed 2>&1); rc=$?; c=$(vh new 02 ci-x --aspect 4:3 2>&1); rc2=$?; vh new 99 ci-x >/dev/null 2>&1; rc3=$?
  if [ -z "$a" ] && [ "$rc:$rc2:$rc3" = 2:2:2 ] && case "$b|$c" in *"already --watch phone"*"|"*"unknown aspect"*) true ;; *) false ;; esac && [ -z "$(ls -d "$ROOT"/projects/*-ci-x 2>/dev/null)" ]
  then ok "new: the type by its short name, number, doc name, that name's stem or the doc's path, and the same rules apply after it; another word is a usage error; the BRIEF's Engine line is the type's; no TASTE_CHECKLIST.md is copied in"
  else bad "new, the ways to write a type:$a ($rc/$rc2/$rc3): $b | $c"; fi
  # long and recap: canvas-film without asking, their frame, where they are watched and their pace; each type in bin/vh's
  # table has its doc and a row in CLAUDE.md's routing table
  a=$(OVH_PROJECTS="$t/l" vh new long ll 2>&1); rc=$?; p=$(ls -d "$t"/l/*-ll 2>/dev/null)
  b=$(OVH_PROJECTS="$t/l" vh new 11 rr 2>&1); rc2=$?; q=$(ls -d "$t"/l/*-rr 2>/dev/null)
  OVH_PROJECTS="$t/l" vh new long l4 --aspect 9:16 >/dev/null 2>"$t/l.err"; rc3=$?
  x=$(OVH_PROJECTS="$t/l" vh new long l3 --three 2>&1 >/dev/null); c=$?
  if [ "$rc:$rc2:$rc3:$c" = 0:0:2:0 ] && [ -f "$p/film.html" ] && [ -f "$q/film.html" ] && [ -f "$(ls -d "$t"/l/*-l3)/three/layer.js" ] && grep -q 'draws 16:9' "$t/l.err" \
    && grep -q '^- Output: 1920x1080,' "$p/BRIEF.md" && grep -q '^- Engine: canvas-film' "$p/BRIEF.md" && grep -q '^- Watch on: desktop' "$p/BRIEF.md" && grep -q '^- Pace: relaxed' "$p/BRIEF.md" \
    && grep -q '^- Type doc: `video-types/10-long-explainer.md`' "$p/BRIEF.md" && grep -q '^- Watch on: feed' "$q/BRIEF.md" && grep -q '^- Type doc: `video-types/11-photo-recap.md`' "$q/BRIEF.md" \
    && vh status "$p" --json | python3 -c 'import json, sys; n = json.load(sys.stdin)["next_step"]; sys.exit(0 if any(x.split("#")[0] == "video-types/10-long-explainer.md" for x in n["read"]) else 1)'
  then ok "new long and new recap: canvas-film by default (--three works, long's --aspect 9:16 is refused), 1920x1080, their Watch on and Pace; status names the doc"
  else bad "new long, new recap ($rc/$rc2/$rc3/$c): $a | $b | $x | $(cat "$t/l.err")"; fi
  # a recap in another frame: its Output and Watch on, the one line about pages and edit.json, edit init takes the size, a vertical
  # recap is not sent to a feed; a recap's next step is the edit list; the next episode keeps the frame
  a=$(OVH_PROJECTS="$t/l" vh new photo-recap r2 --aspect 9:16 2>&1); rc=$?; p=$(ls -d "$t"/l/*-r2 2>/dev/null)
  b=$(OVH_PROJECTS="$t/l" vh new recap r3 --aspect 4:5 2>&1 >/dev/null); rc2=$?; q=$(ls -d "$t"/l/*-r3 2>/dev/null)
  c=$(OVH_PROJECTS="$t/l" vh new recap r4 --aspect 9:16 --watch feed 2>&1); rc3=$?
  x=$(OVH_PROJECTS="$t/l" vh new recap r5 --aspect 5:4 2>&1); r4=$?
  printf '%s\n' '{"shots": [{"id": "S01", "start": 0, "end": 2}]}' > "$p/shots.json"; vh edit init "$p" >/dev/null 2>&1; r5=$?
  OVH_PROJECTS="$t/l" vh new recap r6 --from r2 >/dev/null 2>&1; r6=$?; k=$(ls -d "$t"/l/*-r6 2>/dev/null)
  if [ "$rc:$rc2:$rc3:$r4:$r5:$r6" = 0:0:2:2:0:0 ] && grep -q '^- Output: 1080x1920,' "$p/BRIEF.md" && grep -q '^- Watch on: phone' "$p/BRIEF.md" && grep -q '片子走 `edit.json`' "$p/BRIEF.md" \
    && case "$a" in *"frame    : 1080x1920"*"its pages stay 16:9, and the film goes through edit.json at 1080x1920"*) true ;; *) false ;; esac && grep -q '^- Output: 1080x1350,' "$q/BRIEF.md" \
    && [ "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["size"])' "$p/edit.json")" = "[1080, 1920]" ] && grep -q '^- Output: 1080x1920,' "$k/BRIEF.md" \
    && vh status "$q" --json | python3 -c 'import json, sys; n = json.load(sys.stdin)["next_step"]; sys.exit(0 if n["who"] == "agent" else 1)'
  then ok "new recap --aspect: another frame works: Output and Watch on follow, it says pages stay 16:9 and the film goes through edit.json, edit init takes the size, the next episode keeps it"
  else bad "new recap --aspect ($rc/$rc2/$rc3/$r4/$r5/$r6): $a | $b | $c | $x"; fi
  # bin/vh new on a name that is there says where to go on; bin/vh check on a name several projects match says that, not "no such video"
  OVH_PROJECTS="$t/l" vh new long ll >/dev/null 2>&1   # a name is the day's: if midnight passed since the first one, this makes today's
  a=$(OVH_PROJECTS="$t/l" vh new long ll 2>&1 >/dev/null); rc=$?
  mkdir -p "$t/dup/2026-01-01-dup" "$t/dup/2026-01-02-dup"; b=$(OVH_PROJECTS="$t/dup" vh check dup 2>&1); rc2=$?; c=$(OVH_PROJECTS="$t/dup" vh check nosuchone 2>&1); rc3=$?
  if [ "$rc:$rc2:$rc3" = 1:2:2 ] && case "$a" in *"already exists"*"bin/vh status "*"hf-init"*) true ;; *) false ;; esac && case "$b" in *"several projects match: 2026-01-01-dup 2026-01-02-dup"*) true ;; *) false ;; esac && case "$c" in *"no such video: nosuchone"*) true ;; *) false ;; esac
  then ok "new on a name already there points to bin/vh status; check on a name several projects match says so, and no such name still says no such video"
  else bad "new again, check on a name ($rc/$rc2/$rc3): $a | $b | $c"; fi
  a=$(python3 "$ROOT/tools/ci/py/new_checks/types_routing.py" "$("$VH_BASH" "$ROOT/bin/vh" types)" </dev/null)
  [ -z "$a" ] && ok "each type doc is in bin/vh types and CLAUDE.md's routing table" || bad "type docs against bin/vh types and the routing table: $a"
  # a failed init: no ✓, npm's last lines, the command that finishes it, exit 1; status says it first; the command finishes it
  mkdir "$t/bad"; printf '#!/bin/sh\nfor i in 1 2 3 4 5 6 7 8 9 10 11 12; do echo "npm line $i"; done\nexit 1\n' > "$t/bad/npm"; chmod +x "$t/bad/npm"
  hf_standin "$t/good"
  a=$(PATH="$t/bad:$PATH" OVH_PROJECTS="$t/f" vh new short ff 2>&1); rc=$?; p=$(ls -d "$t"/f/*-ff 2>/dev/null)
  b=$(vh status "$p" --json | python3 -c 'import json, sys; n = json.load(sys.stdin)["next_step"]; print(n["who"], "|".join(n["commands"]))')
  c=$(PATH="$t/good:$PATH" vh hf-init "$p" portrait 2>&1); rc2=$?
  if [ "$rc" = 1 ] && [ -f "$p/BRIEF.md" ] && case "$a" in *"✓"*|*"npm line 6"$'\n'*) false ;; *"npm line 12"*"retry later: bin/vh hf-init"*"created "*"did not finish"*"first    : bin/vh hf-init"*" portrait"*) true ;; *) false ;; esac \
    && case "$b" in "agent bin/vh effort "*"|bin/vh hf-init "*" portrait") true ;; *) false ;; esac && [ "$rc2" = 0 ] && [ -f "$p/hyperframes.json" ] && grep -q '"exit":1' "$p/.ovh/activity.jsonl" \
    && [ "$(vh status "$p" --json | python3 -c 'import json, sys; print("hf-init" in " ".join(json.load(sys.stdin)["next_step"]["commands"]))')" = False ]
  then ok "new: a failed HyperFrames install keeps the project, npm's last lines and the command that finishes it, no ✓, exit 1 (in the log too); status names it at gate ①, whose cards need no engine, last; hf-init finishes it"
  else bad "new with a failed init (exit $rc, then $rc2): $a | $b | $c"; fi
  # --no-install: no network now; HyperFrames' init is not tried, the project is made, the command that installs it is said, exit 0;
  # status gives gate ①'s work and names it last, and before the scenes it comes first
  printf '#!/bin/sh\ntouch "%s/npm-ran"\nexit 1\n' "$t" > "$t/bad/npm"; chmod +x "$t/bad/npm"
  a=$(PATH="$t/bad:$PATH" OVH_PROJECTS="$t/o" vh new short oo --no-install --json 2>"$t/o.err"); rc=$?; p=$(ls -d "$t"/o/*-oo 2>/dev/null)
  if [ "$rc" = 0 ] && [ ! -e "$t/npm-ran" ] && [ -f "$p/BRIEF.md" ] && [ ! -f "$p/hyperframes.json" ] && grep -q "without its engine (--no-install); with the network, this installs it: bin/vh hf-init" "$t/o.err" \
    && python3 -c 'import json, os, sys; d = json.loads(sys.argv[1]); s, c = d["scaffold"], d["next"]["commands"]; same = lambda a, b: a.split(" ")[:2] == b.split(" ")[:2] and a.split(" ")[-1] == b.split(" ")[-1] and os.path.realpath(a.split(" ")[2]) == os.path.realpath(b.split(" ")[2]); sys.exit(0 if s["ok"] is False and s["skipped"] is True and s["finish"].endswith(" portrait") and c[0].startswith("bin/vh effort") and same(c[-1], s["finish"]) and "before the scenes" in d["next"]["do"] else 1)' "$a"   # (one path may be /var/…, the other /private/var/…)
  then ok "new --no-install: HyperFrames' init is not tried, the project is made, the command that installs it later is said, exit 0; status keeps gate ①'s work and names it last"
  else bad "new --no-install (exit $rc): $(cat "$t/o.err" | head -c 400) | $(printf '%s' "$a" | head -c 400)"; fi
  # and on quick, which has no gate ①: its first step (BRIEF, the quick card, the size floors) comes first, the install just
  # before the scenes' render; bin/vh new says that too, not "first: install"
  a=$(PATH="$t/bad:$PATH" OVH_PROJECTS="$t/o" vh new short oq --no-install --effort quick --json 2>"$t/oq.err"); rc=$?
  if [ "$rc" = 0 ] && [ ! -e "$t/npm-ran" ] && grep -q "engine   : not installed (--no-install)" "$t/oq.err" && ! grep -q "first    :" "$t/oq.err" \
    && python3 -c 'import json, sys; d = json.loads(sys.argv[1]); n = d["next"]; c, r = n["commands"], n["read"]; i = [k for k, x in enumerate(c) if x.startswith("bin/vh hf-init")]; sys.exit(0 if c[0] == "bin/vh effort quick" and len(i) == 1 and 0 < i[0] < len(c) - 1 and "playbook/quick.md" in r and "playbook/03-motion-design.md#4." in r and "BRIEF.md (" in n["do"] and "before the scenes" in n["do"] else 1)' "$a"
  then ok "new --no-install --effort quick: status's first step is the BRIEF and the quick card, with the install just before the render; new says it the same way"
  else bad "new --no-install on quick (exit $rc): $(head -c 400 "$t/oq.err") | $(printf '%s' "$a" | head -c 400)"; fi
  printf '#!/bin/sh\nfor i in 1 2 3 4 5 6 7 8 9 10 11 12; do echo "npm line $i"; done\nexit 1\n' > "$t/bad/npm"; chmod +x "$t/bad/npm"
  a=$(PATH="$t/bad:$PATH" OVH_PROJECTS="$t/h" vh new handdrawn hd 2>&1); rc=$?; p=$(ls -d "$t"/h/*-hd 2>/dev/null)
  if [ "$rc" = 1 ] && [ -f "$p/ANIMATION_GUIDE.md" ] && case "$a" in *"✓"*) false ;; *"did not finish"*"npm install"*) true ;; *) false ;; esac
  then ok "new: a failed npm install in the hand-drawn engine keeps the project and says what finishes it, no ✓, exit 1"
  else bad "new handdrawn with a failed npm (exit $rc): $a"; fi
  # --json: the record on stdout, the lines on stderr, the same next step as status; a failed scaffold says so, exit 1
  b=$(PATH="$t/good:$PATH" OVH_PROJECTS="$t/j" vh new knowledge-short jj --effort quick --json 2>"$t/j.err"); rc=$?; p=$(ls -d "$t"/j/*-jj 2>/dev/null)
  c=$(PATH="$t/bad:$PATH" OVH_ENGINE_CACHE="$t/j-bad-cache" OVH_PROJECTS="$t/j" vh new short jf --json 2>/dev/null); rc2=$?
  if [ "$rc:$rc2" = 0:1 ] && grep -q "✓" "$t/j.err" && grep -q 'renders straight through' "$t/j.err" && python3 "$ROOT/tools/ci/py/new_checks/new_json.py" "$b" "$c" "$p" "$VH_BASH|$ROOT/bin/vh" </dev/null
  then ok "new --json: the record on stdout (project, type, doc, effort, engine, scaffold, next as status's next_step), the human lines on stderr; a failed scaffold says so, exit 1"
  else bad "new --json (exit $rc/$rc2): $b | $c"; fi
  # a film still its engine's template: bin/vh check fails it and names the file (the example unchanged; once changed, the
  # marker line left in; a BRIEF size back to {…}), a sample under out/review/ is not held to it, and the written film passes.
  # HyperFrames' scaffold comes from a stand-in in its shape, so hf-init's marker is checked too; no browser, no network
  if command -v ffmpeg >/dev/null; then
    q="$ROOT/tools/ci/py/new_checks/template_film.py"; mkdir -p "$t/hfs"; python3 "$q" scaffold "$t/hfs/scaffold.html" </dev/null
    hf_standin "$t/hfs"
    tpl() {   # tpl <kind> <project> <size>: "<exit> <record>" for the example, the example changed with its marker, and written
      local k=$1 p=$2 x="" i
      mkdir -p "$p/out"; ffmpeg -nostdin -v error -y -f lavfi -i "testsrc2=s=$3:r=30:d=2" -pix_fmt yuv420p "$p/out/film.mp4"
      for i in example marker written; do
        case $i in marker) python3 "$q" write "$p" "$k" --keep-marker </dev/null ;; written) python3 "$q" write "$p" "$k" </dev/null ;; esac
        vh check "$p/out/film.mp4" --json >"$t/tp.json" 2>/dev/null; x="$x$?:$(python3 "$q" record "$t/tp.json" </dev/null) | "
      done
      printf '%s' "$x"
    }
    PATH="$t/hfs:$PATH" OVH_PROJECTS="$t/tp" vh new short tpa --engine page --effort quick >/dev/null 2>&1
    PATH="$t/hfs:$PATH" OVH_PROJECTS="$t/tp" vh new long tpb --effort quick >/dev/null 2>&1
    OVH_TEST_HF_SCAFFOLD="$t/hfs/scaffold.html" PATH="$t/hfs:$PATH" OVH_PROJECTS="$t/tp" vh new short tpc --effort quick >/dev/null 2>&1
    OVH_PROJECTS="$t/tp" vh new creative tpd --three --effort quick >/dev/null 2>&1
    p=$(ls -d "$t"/tp/*-tpa 2>/dev/null); mkdir -p "$p/out/review"
    ffmpeg -nostdin -v error -y -f lavfi -i "testsrc2=s=1080x1920:r=30:d=2" -pix_fmt yuv420p "$p/out/review/sketch.mp4"
    vh check "$p/out/review/sketch.mp4" --json >"$t/tp.json" 2>/dev/null; c="$?:$(python3 "$q" record "$t/tp.json" </dev/null)"
    x=$(tpl three "$(ls -d "$t"/tp/*-tpd 2>/dev/null)" 1920x1080)
    a=$(tpl page "$p" 1080x1920); b=$(tpl canvas "$(ls -d "$t"/tp/*-tpb 2>/dev/null)" 1920x1080); d=$(tpl hf "$(ls -d "$t"/tp/*-tpc 2>/dev/null)" 1080x1920)
    python3 "$q" brief "$p" </dev/null; vh check "$p/out/film.mp4" --json >"$t/tp.json" 2>/dev/null; e="$?:$(python3 "$q" record "$t/tp.json" </dev/null)"
    if [ "$a" = "1:fail page film.html | 1:fail marker film.html | 0:pass - - | " ] && [ "$x" = "$a" ] && [ "$b" = "1:fail page src/50-shots.js | 1:fail marker src/50-shots.js | 0:pass - - | " ] \
      && [ "$d" = "1:fail page index.html | 1:fail marker index.html | 0:pass - - | " ] && [ "$c" = "0:pass - -" ] && [ "$e" = "1:fail brief BRIEF.md" ]
    then ok "check fails a film still its engine's template (page, its 3D start, canvas-film, HyperFrames' scaffold): the example unchanged, then its marker left in, then a BRIEF size back to {…}, naming the file; a sample under out/review/ is not held to it; the written film passes"
    else bad "check on a film still the template: page [$a] 3D [$x] canvas [$b] hf [$d] sample [$c] brief [$e]"; fi
  else skip "check on a film still the template" "no ffmpeg"; fi
  rm -rf "$t"
}
