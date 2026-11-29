# shellcheck shell=bash

# A gate builds a local page and prints the message to send to the reviewer.
gate_stop_checks() {
  local t=$1 g k a b c d i q rc rc2 rc3
  # --init: a skeleton for the stop in the review language, "version": 1; refused until filled in, with nothing written and
  # no page as far as status and the desk go; never overwritten; a quick project is told it has no gates, and can have a stop
  OVH_PROJECTS="$t" vh new math gi >/dev/null 2>&1; g=$(ls -d "$t"/*-gi)
  a=$(vh gate "$g" 1 2>&1 >/dev/null); rc=$?
  b=$(vh gate "$g" 1 --init 2>&1); rc2=$?
  c=$(vh gate "$g" 1 --init 2>&1); rc3=$?
  if [ "$rc:$rc2:$rc3" = 2:0:2 ] && case "$a" in *"no review pack"*"$g 1 --init"*"playbook/01-pipeline.md#审阅页"*) true ;; *) false ;; esac \
    && case "$b" in *"gate-1.json: a skeleton for 关卡 ①"*"{填：…}"*"bin/vh gate $g 1"*) true ;; *) false ;; esac && case "$c" in *"already there"*"does not overwrite"*) true ;; *) false ;; esac \
    && python3 - "$g/out/review/gate-1.json" <<'PY'
import json, sys
sys.path.insert(0, "tools")
import review
d = json.load(open(sys.argv[1], encoding="utf-8"))
sys.exit(0 if d["version"] == 1 and review.placeholders(d) and d["decisions"][0]["id"] == "concept" and len(d["decisions"][0]["options"]) == 2
         and all(review.placeholders(o.get("frame")) for o in d["decisions"][0]["options"]) and "assets" not in d
         and not any("titles" in o or "cover" in o for o in d["decisions"][0]["options"]) else 1)
PY
  then ok "gate: no JSON points to --init and the section of the playbook; --init writes a skeleton with version 1, and does not overwrite"
  else bad "gate --init ($rc/$rc2/$rc3): $a | $b | $c"; fi
  # a knowledge short's concept cards carry 2 titles and a cover layout (video-types/02, playbook/10 §1): the skeleton asks for
  # them, and the page shows them on the card
  OVH_PROJECTS="$t" vh new short gk --no-install >/dev/null 2>&1; k=$(ls -d "$t"/*-gk); vh gate "$k" 1 --init >/dev/null 2>&1
  a=$(python3 - "$k" <<'PY'
import json, sys
from pathlib import Path
g = Path(sys.argv[1]); f = g / "out/review/gate-1.json"
d = json.loads(f.read_text(encoding="utf-8"))
opts = d["decisions"][0]["options"]
if not all(len(o.get("titles", [])) == 2 and "C1–C5" in o.get("cover", "") for o in opts):
    sys.exit("the skeleton's cards have no titles or cover: " + json.dumps(opts, ensure_ascii=False)[:300])
for o in opts:
    o.update(label=f"卡 {o['id']}", pro="画面", con="风险", titles=[f"标题{o['id']}一", f"标题{o['id']}二"], cover=f"C1 大字报：封面{o['id']}")
    del o["frame"]
d["decisions"][0].update(question="选哪张？", recommend="A", why="理由"); d["summary"] = "选立意"; d["delegated"] = ["规格"]
d["appendix"] = [{"title": "BRIEF", "path": "BRIEF.md"}]
f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
PY
)
  vh gate "$k" 1 --page >/dev/null 2>&1; rc=$?
  if [ -z "$a" ] && [ $rc = 0 ] && grep -q '标题A一 / 标题A二' "$k/out/review/gate-1.html" && grep -q 'C1 大字报：封面B' "$k/out/review/gate-1.html"
  then ok "gate: a knowledge short's concept cards ask for 2 titles and a cover layout, and the page shows them on the card"
  else bad "gate, a card's titles and cover (exit $rc): $a"; fi
  a=$(vh gate "$g" 1 --page 2>&1); rc=$?; b=$(vh review "$g" 1 2>&1); rc2=$?
  c=$(vh status "$g" --json | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["stations"][0]["state"], d["review"]["current"], d["stations"][0]["pages"])')
  if [ "$rc:$rc2" = 2:2 ] && case "$a" in *"placeholder(s) still to fill in"*"summary"*"Nothing was written"*) true ;; *) false ;; esac && [ ! -e "$g/out/review/gate-1.html" ] && [ ! -e "$g/out/review/index.html" ] \
    && [ ! -e "$g/out/review/.current" ] && [ "$c" = "in_progress None []" ] && [ -z "$(vh gate "$g" --page 2>/dev/null)" ]
  then ok "gate and review refuse an unfilled skeleton, write nothing, and it is no page: status stays in progress with no round"
  else bad "gate on an unfilled skeleton ($rc/$rc2, status $c): $a | $b"; fi
  python3 - "$g/out/review/gate-1.json" <<'PY'
import json, sys
f = sys.argv[1]
d = json.load(open(f, encoding="utf-8"))
def fill(x):
    if isinstance(x, dict): return {k: fill(v) for k, v in x.items()}
    if isinstance(x, list): return [fill(v) for v in x]
    return "填好了" if isinstance(x, str) and x.startswith("{") else x
d = fill(d); d.pop("assets", None); d["decisions"][0]["recommend"] = "A"
for o in d["decisions"][0]["options"]: o.pop("frame", None)   # a card's frame is a path: filled with words, it would be a missing file
json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False)
PY
  a=$(vh gate "$g" 1 --page 2>&1); rc=$?
  c=$(vh status "$g" --json | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["stations"][0]["state"], d["review"]["current"])')
  if [ "$rc" = 0 ] && case "$a" in *"等你定 1 件"*) true ;; *) false ;; esac && [ -f "$g/out/review/gate-1.html" ] && [ "$c" = "waiting_person 1" ]; then ok "gate: the skeleton filled in goes out like any page (the version key is ignored, no warning)"
  else bad "gate on a filled skeleton ($rc, status $c): $a"; fi
  a=""
  for i in 2 3 E0 E3 2b final; do b=$(vh gate "$g" "$i" --init 2>&1) || a="$a | $i: $b"; python3 -c 'import json, sys; sys.path.insert(0, "tools"); import review; d = json.load(open(sys.argv[1], encoding="utf-8")); sys.exit(0 if d["version"] == 1 and review.placeholders(d) else 1)' "$g/out/review/gate-$i.json" || a="$a | gate-$i.json"; done
  c=$(vh gate "$g" 1 --init --chat 2>&1); rc=$?; b=$(vh gate "$g" --init 2>&1); rc2=$?
  if [ -z "$a" ] && [ "$rc:$rc2" = 2:2 ] && case "$b" in *"--init needs the stop"*) true ;; *) false ;; esac && grep -q '"include": "out/check/storyboard/review.json"' "$g/out/review/gate-2.json" && grep -q 'least_sure' "$g/out/review/gate-3.json"
  then ok "gate --init: a skeleton for each stop (gate ② includes the storyboard's data, gate ③ asks for what the agent likes least); --init with a channel or no stop is a usage error"
  else bad "gate --init on the other stops:$a ($rc/$rc2): $b | $c"; fi
  OVH_PROJECTS="$t" vh new math gq --effort quick --lang en >/dev/null 2>&1; g=$(ls -d "$t"/*-gq)
  a=$(vh gate "$g" 1 2>&1 >/dev/null); rc=$?; b=$(vh gate "$g" E3 --init 2>&1); rc2=$?
  if [ "$rc:$rc2" = 2:0 ] && case "$a" in *"quick project has no gates"*"asked for a stop"*"--init"*) true ;; *) false ;; esac && case "$b" in *"Checkpoint E3"*"quick project has no gates"*"replace every {fill in: …}"*) true ;; *) false ;; esac \
    && grep -q '{fill in: ' "$g/out/review/gate-E3.json" && ! grep -q '{填' "$g/out/review/gate-E3.json"
  then ok "gate in a quick project: no JSON says quick has no gates unless the person asked for a stop; --init still writes one, in the review language"
  else bad "gate in a quick project ($rc/$rc2): $a | $b"; fi
  # a stylesheet's {fill: #e33} in a page is no placeholder; a half-filled skeleton saved with json.dump's \uXXXX is one, in the
  # file or in a file it includes; with no reply written, the reply is built from the options there are
  fillall() { python3 - "$@" <<'PY'
import json, sys
f, recommend = sys.argv[1:3]
def fill(x):
    if isinstance(x, dict): return {k: fill(v) for k, v in x.items()}
    if isinstance(x, list): return [fill(v) for v in x]
    return "填好了" if isinstance(x, str) and x.startswith("{") else x
d = fill(json.load(open(f, encoding="utf-8"))); d.pop("assets", None)
for x in d.get("decisions", []):
    x["recommend"] = recommend
    for o in x.get("options", []):
        if isinstance(o, dict): o.pop("frame", None)
json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False)
PY
  }
  stnow() { vh status "$1" --json | python3 -c 'import json, sys; d = json.load(sys.stdin); s = d["stations"][0]; print(s["state"], d["review"]["current"], s["pages"])'; }
  OVH_PROJECTS="$t" vh new math gc >/dev/null 2>&1; g=$(ls -d "$t"/*-gc); mkdir -p "$g/out/review"
  printf '%s\n' '{"summary": "一句", "decisions": [{"id": "c", "question": "哪个", "options": ["A", "B"], "recommend": "A"}], "appendix": [{"title": "css", "text": ".bar {fill: #e33}"}]}' > "$g/out/review/gate-1.json"
  a=$(vh gate "$g" 1 --page 2>&1); rc=$?; c=$(stnow "$g")
  if [ "$rc" = 0 ] && [ "$c" = "waiting_person 1 ['1']" ] && case "$a" in *"回 A / B"*) true ;; *) false ;; esac; then ok "gate: a page whose text has a stylesheet's {fill: #e33} goes out and stays a page"
  else bad "gate on a page with {fill: #e33} ($rc, status $c): $a"; fi
  OVH_PROJECTS="$t" vh new math ge >/dev/null 2>&1; g=$(ls -d "$t"/*-ge); vh gate "$g" 1 --init >/dev/null 2>&1
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f, encoding="utf-8")); d["summary"] = "写好了"; json.dump(d, open(f, "w", encoding="utf-8"))' "$g/out/review/gate-1.json"
  a=$(vh gate "$g" 1 --page 2>&1); rc=$?; c=$(stnow "$g"); grep -q '\\u586b' "$g/out/review/gate-1.json" && b=escaped || b=plain
  if [ "$rc:$b" = 2:escaped ] && [ "$c" = "in_progress None []" ] && case "$a" in *"placeholder(s) still to fill in"*) true ;; *) false ;; esac; then ok "gate: a skeleton saved with \\uXXXX escapes is still a skeleton: refused, and no page for status"
  else bad "gate on an escaped skeleton ($rc/$b, status $c): $a"; fi
  rm -f "$g/out/review/gate-1.json"; vh gate "$g" 2 --init >/dev/null 2>&1; mkdir -p "$g/out/check/storyboard"; fillall "$g/out/review/gate-2.json" ""
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f, encoding="utf-8")); d["include"] = "out/check/storyboard/review.json"; json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False)' "$g/out/review/gate-2.json"
  printf '%s\n' '{"least_sure": [{"id": "S1", "note": "{填：为什么"}]}' > "$g/out/check/storyboard/review.json"
  a=$(vh gate "$g" 2 --page 2>&1); rc=$?; c=$(python3 -c 'import sys; from pathlib import Path; sys.path.insert(0, "tools"); import review; print(len(review.gate_pages(Path(sys.argv[1]))))' "$g")
  if [ "$rc" = 2 ] && [ "$c" = 0 ] && case "$a" in *"placeholder(s) still to fill in"*"least_sure"*) true ;; *) false ;; esac; then ok "gate: a placeholder in a file the JSON includes is refused too, and that page is no page"
  else bad "gate with a placeholder in an include ($rc, $c pages): $a"; fi
  OVH_PROJECTS="$t" vh new math g2 >/dev/null 2>&1; g=$(ls -d "$t"/*-g2); vh gate "$g" 1 --init >/dev/null 2>&1
  fillall "$g/out/review/gate-1.json" A; a=$(vh gate "$g" 1 --page 2>&1)
  vh gate "$g" 2 --init >/dev/null 2>&1; b=$(python3 -c 'import json, sys; d = json.load(open(sys.argv[1], encoding="utf-8")); print(" | ".join(x["path"] for x in d["assets"]))' "$g/out/review/gate-2.json")
  case "$a|$b" in *"回 A / B"*"|out/check/rhythm.png | {填：前 5 s 连帧"*"--strip 0:5"*"{填：每一帧都在的东西"*) ok "gate --init: two cards reply A / B, as review builds it; gate ②'s skeleton has the first 5 s as a strip and what is on screen in every frame" ;;
    *) bad "gate --init, the reply and gate ②'s skeleton: $a | $b" ;; esac
  # a page that breaks a rule (exit 1) sent nothing: status does not wait for the person and says what to fix; a run that goes through clears it; a page out and sent again broken goes back to the agent
  OVH_PROJECTS="$t" vh new math gb >/dev/null 2>&1; g=$(ls -d "$t"/*-gb); mkdir -p "$g/out/review"
  printf '%s\n' '{"summary": "一句", "decisions": [{"id": "c", "question": "哪个", "options": ["A", "B"], "recommend": "A"}], "assets": [{"path": "no/such.png", "caption": "x"}]}' > "$g/out/review/gate-1.json"
  a=$(vh gate "$g" 1 --page 2>&1); rc=$?; c=$(stnow "$g")
  b=$(vh status "$g" --json | python3 -c 'import json, sys; d = json.load(sys.stdin); n = d["next_step"]; print(n["who"], d["waiting_on"], "refused" in n["do"] and "no/such.png" in n["do"], n["commands"][0].endswith(" 1"), "refused" in d["stations"][0]["note"])')
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f, encoding="utf-8")); d.pop("assets"); json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False)' "$g/out/review/gate-1.json"
  q=$(vh gate "$g" 1 --page 2>&1); rc2=$?; d=$(stnow "$g"); k=0; [ ! -e "$g/out/review/.gate-1.refused.json" ] || k=1
  printf '%s\n' '{"summary": "一句", "decisions": [{"id": "c", "question": "哪个", "options": ["A", "B"], "recommend": "A"}], "assets": [{"path": "no/such.png", "caption": "x"}]}' > "$g/out/review/gate-1.json"
  vh gate "$g" 1 --page >/dev/null 2>&1; rc3=$?; i=$(stnow "$g")
  if [ "$rc:$rc2:$rc3" = 1:0:1 ] && [ -f "$g/out/review/gate-1.html" ] && [ "$c" = "in_progress None ['1']" ] && [ "$b" = "agent agent True True True" ] && [ "$d" = "waiting_person 1 ['1']" ] && [ "$k" = 0 ] && [ "$i" = "in_progress 1 ['1']" ]
  then ok "gate: a page that breaks a rule is not sent: status has the agent fix it, and says what; a run that goes through clears that; a page out and sent again broken goes back to the agent"
  else bad "gate that refused a page ($rc/$rc2/$rc3; $c | $b | $d | $k | $i): $a | $q"; fi
  g="$t/g"; cp -R tools/fixtures/review/zh "$g"; rm -rf "$g/out/review/feedback" "$g/out/review/.current"
  printf '%s\n' '# LOCAL' '- 审阅方式：{对话 | 审阅页}（默认审阅页）' > "$t/LOCAL-tpl.md"; printf '%s\n' '# LOCAL' '- 审阅方式：对话' > "$t/LOCAL-chat.md"
  a=$(vh gate "$g" 1 --page 2>"$t/g1.err"); rc=$?
  b=$(OVH_LOCAL_MD="$t/LOCAL-chat.md" vh gate "$g" 1 2>&1)
  if [ $rc = 0 ] && case "$a" in *"等你定 1 件"*"页面："*"/out/review/gate-1.html"$'\n'"这支片子我打算停三次：这一次（立意）、分镜、初版。想多看一步或少看一步，回我一句就行。") true ;; *) false ;; esac \
    && [ "$(cat "$g/out/review/.current")" = 1 ] \
    && case "$b" in *"reviewed on the chat (LOCAL.md)"*) true ;; *) false ;; esac
  then ok "gate: --page and LOCAL.md's 审阅方式 print the chat message (gate ①'s ends with where the film stops: a BRIEF with no Stops line, the three gates), and make the page this round"
  else bad "gate on the page (rc $rc): $a | $(cat "$t/g1.err") | $b"; fi
  # a page that breaks a rule: written, with no message sent; a standard project with LOCAL.md's placeholder: the page
  sed 's/"recommend": "L1", //' "$g/out/review/gate-1.json" > "$g/out/review/gate-1b.json"
  a=$(vh gate "$g" 1b --page 2>/dev/null); rc=$?
  vh review "$g" 1b >/dev/null 2>&1; rc3=$?
  cp -R "$g" "$t/gs" && sed 's/^- Effort: studio/- Effort: standard/' "$g/BRIEF.md" > "$t/gs/BRIEF.md"
  b=$(OVH_LOCAL_MD="$t/LOCAL-tpl.md" vh gate "$t/gs" 1 2>&1); rc2=$?
  if [ $rc = 1 ] && [ $rc3 = 1 ] && [ -z "$a" ] && [ -f "$g/out/review/gate-1b.html" ] && [ "$(cat "$g/out/review/.current")" = 1 ] \
    && [ $rc2 = 0 ] && case "$b" in *"reviewed on the page (effort standard (BRIEF))"*) true ;; *) false ;; esac
  then ok "gate and review: a page that breaks a rule is written but sends nothing and does not become this round; LOCAL.md's unfilled line falls back to the effort (standard: the page)"
  else bad "gate with a broken page or a placeholder (rc $rc/$rc3/$rc2, this round $(cat "$g/out/review/.current")): $a | $b"; fi
  # Older LOCAL.md files may still select the previous review channel.
  printf '%s\n' '# LOCAL' '- 审阅方式：审阅台' > "$t/LOCAL-legacy.md"
  a=$(OVH_LOCAL_MD="$t/LOCAL-legacy.md" vh gate "$g" 1 --json 2>/dev/null); rc=$?
  if [ "$rc" = 0 ] && python3 -c 'import json, sys; d = json.loads(sys.argv[1]); sys.exit(0 if d["channel"] == "page" and d["url"] is None else 1)' "$a"
  then ok "gate: an older local review preference falls back to the local page"
  else bad "gate did not publish a page for an older local review preference: $rc $a"; fi
}

review_checks() {
  local t a b rc g
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  gate_stop_checks "$t"
  mkdir "$t/root" && cp -R tools/fixtures/review/zh tools/fixtures/review/demo "$t/root/"
  rc=0; for g in 1 2 3; do vh review "$t/root/demo" "$g" > "$t/demo$g.out" 2> "$t/demo$g.err" || rc="$rc $g"; done
  vh review "$t/root/zh" 1 >/dev/null 2>&1 || rc="$rc zh"
  if python3 - "$t/root" "$rc" "$(cat "$t"/demo*.err)" <<'PY'
import os, re, sys
sys.path.insert(0, "tools")
import review
root, rc, err = sys.argv[1], sys.argv[2], sys.argv[3]
bad = []
def want(cond, what):
    if not cond: bad.append(what)
css, js = (open(f"tools/review_ui/{n}", encoding="utf-8").read() for n in ("ui.css", "ui.js"))
pages = {g: open(f"{root}/demo/out/review/gate-{g}.html", encoding="utf-8").read() for g in "123"}
zh = open(f"{root}/zh/out/review/gate-1.html", encoding="utf-8").read()
want(rc == "0", f"review exits: {rc}")
want("over its budget" not in err and "! " not in err, f"the demo pages warn: {err[:300]}")
for g, h in list(pages.items()) + [("zh", zh)]:
    want(css in h and js in h, f"gate {g}: ui.css and ui.js are not inlined whole")
    want(not re.search(r"<(script|link)[^>]+(src|href)=", h) and "https://" not in h and "http://" not in h, f"gate {g}: loads something from outside the page")
art = lambda h: (re.search(r'<article class="gate"[^>]*>', h) or [""])[0]   # the page's own tag (the inlined ui.css names the same attributes)
want('<input type="radio" name="dec-draft" value="FIX" checked data-rec="1"' in pages["3"] and '<code class="g-reply-v">1 FIX · 2 V1</code>' in pages["3"] and "data-settled" not in art(pages["3"]),
     "demo gate 3 (still open): the recommended option is not picked, or no reply")
want('data-settled="done"' in art(zh) and 'value="L1" disabled data-rec="1"' in zh and '<code class="g-reply-v">' not in zh and 'data-settled="done"' in art(pages["1"]),
     "zh gate 1 and demo gate 1 (decided since): not a record (said as decided, nothing picked or to pick, no reply)")
want('class="g-opts wide"' in pages["1"] and 'src="card-A.svg"' in pages["1"] and 'g-dec wide' in pages["1"], "demo gate 1: the concept cards are not wide cards with their frames")
want(pages["2"].index('class="g-board"') < pages["2"].index('class="g-side"') and 'id="shot-S04"' in pages["2"] and 'g-shot flag' in pages["2"], "demo gate 2: the storyboard is not the picture beside the decision")
want('class="g-marks"' in pages["3"] and "0:27.0–0:32.0" in pages["3"] and 'data-t="15.5"' in pages["3"], "demo gate 3: the least-sure times (t, and a time as the id)")
want(review.time_of("0–5 s") == (0.0, 5.0) and review.time_of("1:05–1:12") == (65.0, 72.0) and review.time_of("12.4 s") == (12.4, None) and review.time_of("S04") is None, "time_of")
want(review.budget_len("初版 32 s") == (3.5, True) and review.budget_len("A short line") == (12, False), f"budget_len: {review.budget_len('初版 32 s')}")
if bad:
    print("\n".join(bad))
sys.exit(1 if bad else 0)
PY
  then ok "gate view: the static page inlines ui.css and ui.js whole and loads nothing from outside; the recommended card is picked and the reply built; concept cards with frames, the storyboard as the picture, least-sure times from t or the id; the demo's pages keep to the word budget"
  else bad "gate view on the fixtures"; fi
  printf '%s\n' '{"summary":"核对分镜","decisions":[]}' > "$t/root/demo/out/review/gate-2b.json"
  if vh review "$t/root/demo" 2b >/dev/null 2>&1 && grep -q 'class="g-board"' "$t/root/demo/out/review/gate-2b.html" \
    && grep -q 'id="shot-S6"' "$t/root/demo/out/review/gate-2b.html"
  then ok "review: a storyboard pack without segments uses the project shot table"
  else bad "review: a storyboard pack lost its project shots"; fi
  # the review page's themes: three blocks of one set of variables, the default on :root (one value
  # in ui.js names it); every colour of ui.css a variable; the type, the lamps and the readouts at WCAG AA
  # (4.5:1) on the ground in each, and the type on a picture's grey at 4.5:1 on it
  if a=$(python3 - <<'PY'
import re
css = open("tools/review_ui/ui.css", encoding="utf-8").read()
js = open("tools/review_ui/ui.js", encoding="utf-8").read()
def block(sel):
    m = re.search(re.escape(sel) + r"\{(.*?)\}", css, re.S)
    return dict((k, v.strip()) for k, v in re.findall(r"--([\w-]+):([^;}]+)", m.group(1))) if m else {}
base = block(":root,:root[data-theme=darkfield]")
themes = {"darkfield": base, "prism": dict(base, **block(":root[data-theme=prism]")), "bridge": dict(base, **block(":root[data-theme=bridge]"))}
def rgb(v, t, bg=None):
    v = v.strip()
    m = re.fullmatch(r"var\(--([\w-]+)\)", v)
    if m: return rgb(t[m.group(1)], t, bg)
    if v.startswith("#"):
        h = v[1:] if len(v) > 4 else "".join(c * 2 for c in v[1:])
        return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    m = re.fullmatch(r"rgba\((\d+),(\d+),(\d+),([\d.]+)\)", v.replace(" ", ""))
    c, a = [int(x) / 255 for x in m.groups()[:3]], float(m.group(4))
    return [x * a + y * (1 - a) for x, y in zip(c, bg)]
def lum(c):
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
low = []
for name, t in themes.items():
    if not t or "bg" not in t:
        low.append(f"no {name} block"); continue
    for k, ground in [(k, "bg") for k in ("ink", "ink-2", "ink-3", "you", "agent", "live", "wait", "ok")] + [("on-pic", "pic")]:
        g = rgb(t[ground], t, rgb(t["bg"], t))
        a, b = sorted((lum(rgb(t[k], t, g)), lum(g)))
        r = (b + 0.05) / (a + 0.05)
        if r < 4.5: low.append(f"{name} --{k} {r:.2f}:1")
if 'DEFAULT_THEME = "darkfield"' not in js or 'THEMES = ["darkfield", "prism", "bridge"]' not in js:
    low.append("ui.js: THEMES and DEFAULT_THEME")
stray = []
for f, text in (("ui.css", css),):
    rules = re.sub(r"/\*.*?\*/", "", re.sub(r":root(,:root)?(\[data-theme=\w+\])?\{.*?\}", "", text, flags=re.S), flags=re.S)
    stray += [f"{f} {x}" for x in re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)", rules)]
print("; ".join(low + ([f"{len(stray)} colour(s) outside the variables: {', '.join(stray[:4])}"] if stray else [])))
PY
) && [ -z "$a" ]; then ok "themes: 暗场, 棱镜 and 舰桥 are blocks of one set of variables, 暗场 the default; every colour of ui.css is a variable, and the type, the lamps and the readouts are at 4.5:1 or more on the ground in each"
  else bad "theme contrast or stray colours: $a"; fi
  # the word budget warns and never refuses; a long first line is split: its first sentence the heading, the rest under it
  mkdir -p "$t/long/out/review" && printf '# BRIEF：长\n\n## Spec\n- Review language: zh\n' > "$t/long/BRIEF.md"
  printf '%s\n' '{"summary": "立意你给了：三类英雄镜头用代码复刻，主角换成两台新手机。这页给你看第一轮的四张静帧和四十八秒的大纲，要你定两件事，约四分钟", "decisions": [{"id": "c", "question": "用哪个？", "options": ["A", "B"], "recommend": "A"}]}' > "$t/long/out/review/gate-1.json"
  a=$(vh review "$t/long" 1 2>&1 >/dev/null); rc=$?
  b=$(vh gate "$t/long" 1 --init 2>&1); vh gate "$t/long" 2 --init > "$t/init.out" 2>&1
  if [ $rc = 0 ] && case "$a" in *"summary"*"over its budget of 40"*) true ;; *) false ;; esac && grep -q '<h1 class="g-summary">立意你给了：三类英雄镜头用代码复刻，主角换成两台新手机。</h1><p class="g-lead"' "$t/long/out/review/gate-1.html" \
    && grep -q 'keep it short: summary at most 40' "$t/init.out"
  then ok "word budget: an over-long summary is a warning (exit 0), and the page heads with its first sentence; gate --init says the budget"
  else bad "word budget (exit $rc): $a | $(cat "$t/init.out")"; fi
  rm -rf "$t"
}
