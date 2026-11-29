# shellcheck shell=bash

new_checks() {   # bin/vh new: how a type may be written; a scaffold that fails keeps the project and says what finishes it (no ✓, exit 1);
  # --json. Stand-ins for npx and npm, no network
  local t p a b c x rc rc2 rc3
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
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
    && vh status "$p" --json | python3 -c 'import json, sys; n = json.load(sys.stdin)["next_step"]; sys.exit(0 if "video-types/10-long-explainer.md" in n["read"] else 1)'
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
  a=$(python3 - "$("$VH_BASH" "$ROOT/bin/vh" types)" <<'PY'
import re, sys
from pathlib import Path
docs = sorted(p.stem for p in Path("video-types").glob("[0-9][0-9]-*.md"))
listed = re.findall(r"video-types/(\d\d-[\w-]+)\.md", sys.argv[1])
route = Path("CLAUDE.md").read_text(encoding="utf-8")
route = route[route.index("## 路由表"):route.index("## 硬规则")]
bad = [f"{d}: not in bin/vh types" for d in docs if d not in listed] + [f"{d}: no doc" for d in listed if d not in docs] + [f"{d}: not in CLAUDE.md's routing table" for d in docs if f"video-types/{d}.md" not in route]
print("; ".join(bad))
PY
)
  [ -z "$a" ] && ok "each type doc is in bin/vh types and CLAUDE.md's routing table" || bad "type docs against bin/vh types and the routing table: $a"
  # a failed init: no ✓, npx's last lines, the command that finishes it, exit 1; status says it first; the command finishes it
  mkdir "$t/bad"; printf '#!/bin/sh\nfor i in 1 2 3 4 5 6 7 8 9 10 11 12; do echo "npx line $i"; done\nexit 1\n' > "$t/bad/npx"; printf '#!/bin/sh\nexit 1\n' > "$t/bad/npm"; chmod +x "$t/bad/npx" "$t/bad/npm"
  hf_standin "$t/good"
  a=$(PATH="$t/bad:$PATH" OVH_PROJECTS="$t/f" vh new short ff 2>&1); rc=$?; p=$(ls -d "$t"/f/*-ff 2>/dev/null)
  b=$(vh status "$p" --json | python3 -c 'import json, sys; n = json.load(sys.stdin)["next_step"]; print(n["who"], "|".join(n["commands"]))')
  c=$(PATH="$t/good:$PATH" vh hf-init "$p" portrait 2>&1); rc2=$?
  if [ "$rc" = 1 ] && [ -f "$p/BRIEF.md" ] && case "$a" in *"✓"*|*"npx line 6"$'\n'*) false ;; *"npx line 12"*"retry later: bin/vh hf-init"*"created "*"did not finish"*"first    : bin/vh hf-init"*" portrait"*) true ;; *) false ;; esac \
    && case "$b" in "agent bin/vh effort "*"|bin/vh hf-init "*" portrait") true ;; *) false ;; esac && [ "$rc2" = 0 ] && [ -f "$p/hyperframes.json" ] && grep -q '"exit":1' "$p/.ovh/activity.jsonl" \
    && [ "$(vh status "$p" --json | python3 -c 'import json, sys; print("hf-init" in " ".join(json.load(sys.stdin)["next_step"]["commands"]))')" = False ]
  then ok "new: a failed HyperFrames init keeps the project, npx's last lines and the command that finishes it, no ✓, exit 1 (in the log too); status names it at gate ①, whose cards need no engine, last; hf-init finishes it"
  else bad "new with a failed init (exit $rc, then $rc2): $a | $b | $c"; fi
  # --no-install: no network now; HyperFrames' init is not tried, the project is made, the command that installs it is said, exit 0;
  # status gives gate ①'s work and names it last, and before the scenes it comes first
  printf '#!/bin/sh\ntouch "%s/npx-ran"\nexit 1\n' "$t" > "$t/bad/npx"; chmod +x "$t/bad/npx"
  a=$(PATH="$t/bad:$PATH" OVH_PROJECTS="$t/o" vh new short oo --no-install --json 2>"$t/o.err"); rc=$?; p=$(ls -d "$t"/o/*-oo 2>/dev/null)
  if [ "$rc" = 0 ] && [ ! -e "$t/npx-ran" ] && [ -f "$p/BRIEF.md" ] && [ ! -f "$p/hyperframes.json" ] && grep -q "without its engine (--no-install); with the network, this installs it: bin/vh hf-init" "$t/o.err" \
    && python3 -c 'import json, os, sys; d = json.loads(sys.argv[1]); s, c = d["scaffold"], d["next"]["commands"]; same = lambda a, b: a.split(" ")[:2] == b.split(" ")[:2] and a.split(" ")[-1] == b.split(" ")[-1] and os.path.realpath(a.split(" ")[2]) == os.path.realpath(b.split(" ")[2]); sys.exit(0 if s["ok"] is False and s["skipped"] is True and s["finish"].endswith(" portrait") and c[0].startswith("bin/vh effort") and same(c[-1], s["finish"]) and "before the scenes" in d["next"]["do"] else 1)' "$a"   # (one path may be /var/…, the other /private/var/…)
  then ok "new --no-install: HyperFrames' init is not tried, the project is made, the command that installs it later is said, exit 0; status keeps gate ①'s work and names it last"
  else bad "new --no-install (exit $rc): $(cat "$t/o.err" | head -c 400) | $(printf '%s' "$a" | head -c 400)"; fi
  # and on quick, which has no gate ①: its first step (BRIEF, the quick card, the size floors) comes first, the install just
  # before the scenes' render; bin/vh new says that too, not "first: install"
  a=$(PATH="$t/bad:$PATH" OVH_PROJECTS="$t/o" vh new short oq --no-install --effort quick --json 2>"$t/oq.err"); rc=$?
  if [ "$rc" = 0 ] && [ ! -e "$t/npx-ran" ] && grep -q "engine   : not installed (--no-install)" "$t/oq.err" && ! grep -q "first    :" "$t/oq.err" \
    && python3 -c 'import json, sys; d = json.loads(sys.argv[1]); n = d["next"]; c, r = n["commands"], n["read"]; i = [k for k, x in enumerate(c) if x.startswith("bin/vh hf-init")]; sys.exit(0 if c[0] == "bin/vh effort quick" and len(i) == 1 and 0 < i[0] < len(c) - 1 and "playbook/quick.md" in r and "playbook/03-motion-design.md#4." in r and "BRIEF.md (" in n["do"] and "before the scenes" in n["do"] else 1)' "$a"
  then ok "new --no-install --effort quick: status's first step is the BRIEF and the quick card, with the install just before the render; new says it the same way"
  else bad "new --no-install on quick (exit $rc): $(head -c 400 "$t/oq.err") | $(printf '%s' "$a" | head -c 400)"; fi
  printf '#!/bin/sh\nfor i in 1 2 3 4 5 6 7 8 9 10 11 12; do echo "npx line $i"; done\nexit 1\n' > "$t/bad/npx"; chmod +x "$t/bad/npx"
  a=$(PATH="$t/bad:$PATH" OVH_PROJECTS="$t/h" vh new handdrawn hd 2>&1); rc=$?; p=$(ls -d "$t"/h/*-hd 2>/dev/null)
  if [ "$rc" = 1 ] && [ -f "$p/ANIMATION_GUIDE.md" ] && case "$a" in *"✓"*) false ;; *"did not finish"*"npm install"*) true ;; *) false ;; esac
  then ok "new: a failed npm install in the hand-drawn engine keeps the project and says what finishes it, no ✓, exit 1"
  else bad "new handdrawn with a failed npm (exit $rc): $a"; fi
  # --json: the record on stdout, the lines on stderr, the same next step as status; a failed scaffold says so, exit 1
  b=$(PATH="$t/good:$PATH" OVH_PROJECTS="$t/j" vh new knowledge-short jj --effort quick --json 2>"$t/j.err"); rc=$?; p=$(ls -d "$t"/j/*-jj 2>/dev/null)
  c=$(PATH="$t/bad:$PATH" OVH_PROJECTS="$t/j" vh new short jf --json 2>/dev/null); rc2=$?
  if [ "$rc:$rc2" = 0:1 ] && grep -q "✓" "$t/j.err" && grep -q 'renders straight through' "$t/j.err" && python3 - "$b" "$c" "$p" "$VH_BASH|$ROOT/bin/vh" <<'PY'
import json, subprocess, sys
from pathlib import Path
d, f, p, vh = sys.argv[1:5]
d, f = json.loads(d), json.loads(f)
st = json.loads(subprocess.run([*vh.split("|"), "status", p, "--json"], capture_output=True, text=True).stdout)
ok = d["version"] == 1 and Path(d["project"]).resolve() == Path(p).resolve() and d["type"] == "short" and d["doc"] == "video-types/02-knowledge-short.md" and d["effort"] == "quick" and d["engine"] == "hyperframes"
ok = ok and d["frame"] == "1080x1920" and d["watch"] == "phone" and d["scaffold"] == {"ok": True, "finish": None, "skipped": False}
ok = ok and d["next"] == st["next_step"] and d["next"]["who"] == "agent" and "BRIEF.md (" in d["next"]["do"] and "playbook/quick.md" in d["next"]["read"]
ok = ok and f["scaffold"]["ok"] is False and f["scaffold"]["skipped"] is False and "hf-init" in f["scaffold"]["finish"] and any("hf-init" in c for c in f["next"]["commands"])
sys.exit(0 if ok else 1)
PY
  then ok "new --json: the record on stdout (project, type, doc, effort, engine, scaffold, next as status's next_step), the human lines on stderr; a failed scaffold says so, exit 1"
  else bad "new --json (exit $rc/$rc2): $b | $c"; fi
  rm -rf "$t"
}
