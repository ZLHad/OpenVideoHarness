# shellcheck shell=bash

# the gate ① record (tools/gatecheck.py): a standard project made from the templates is refused by bin/vh render (before
# any browser) and failed by bin/vh check until REVIEW.md has the person's words and the decision under gate ① (the one
# record: DECISIONS.md's concept row is not asked for, an older project's is no error); the user's waiver counts unless it
# sits under gate ② or ③; quick is not checked
gate_checks() {
  local t p a b c d e g rc rc2 rc3 rc4 rc5 rc6 rc7
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  vh new math ci-gate --dir "$t" >/dev/null 2>&1; p=$(ls -d "$t"/*-ci-gate 2>/dev/null)
  if [ -z "$p" ] || [ ! -f "$p/REVIEW.md" ]; then bad "gate checks: bin/vh new made no project"; rm -rf "$t"; return; fi
  a=$(vh render "$p" 2>&1); rc=$?
  c=$(vh render "$p" --range 0:1 2>&1)
  mkdir -p "$p/out/review/sketch" && printf '<!doctype html><title>a concept sketch</title>\n' > "$p/out/review/sketch/index.html"
  d=$(vh render "$p/out/review/sketch/index.html" 2>&1)
  case "$rc:$a" in *DECISIONS*) bad "render without the gate record asks for DECISIONS.md, the second record gate ① no longer has: $(printf '%s' "$a" | head -c 600)" ;;
    1:*"no record of gate ①"*"the person's words"*"the decision"*"--range a:b"*)
    case "$c|$d" in *"no record of gate"*) bad "render of a part or of a sketch page was held by the gate: $c | $d" ;;
      *) ok "gate record: render refuses a whole standard film made from the templates, naming the lines to write; a part (--range) and a sketch page under out/ still render" ;; esac ;;
    *) bad "render without the gate record (exit $rc): $(printf '%s' "$a" | head -c 600)" ;; esac
  # a flag that takes no value in front of the project leaves the gate the project's (bin/vh's arg_dir): --alpha and --fresh
  # took the project for their value, so the gate looked at the current folder, found no project and let the render go
  e=""
  for g in --alpha --fresh; do
    c=$(vh render "$g" "$p" --estimate 2>&1); rc2=$?
    case "$rc2:$c" in 1:*"no record of gate ①"*) ;; *) e="$e | $g (exit $rc2): $(printf '%s' "$c" | head -c 300)" ;; esac
  done
  if [ -z "$e" ]; then ok "gate record: render --alpha or --fresh in front of the project still checks that project"; else bad "render with a flag in front of the project:$e"; fi
  if command -v ffmpeg >/dev/null; then
    mkdir -p "$p/out" && ffmpeg -nostdin -v error -f lavfi -i color=c=0x303030:s=320x180:r=30:d=2 -pix_fmt yuv420p "$p/out/film.mp4"
    b=$(vh check "$p/out/film.mp4" 2>&1); rc2=$?
    case "$rc2:$b" in 1:*"✗"*"no record of gate ①"*) ok "gate record: check fails a standard film without it" ;; *) bad "check without the gate record (exit $rc2): $(printf '%s' "$b" | head -c 400)" ;; esac
  else skip "check without the gate record" "no ffmpeg"; fi
  python3 - "$p" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
r = (p / "REVIEW.md").read_text(encoding="utf-8")
(p / "REVIEW.md").write_text(r.replace("## 关卡 ③ 初版\n", "## 关卡 ③ 初版\n- 用户授权跳过（2026-10-12）。原话：“初版不用给我看”\n", 1), encoding="utf-8")
PY
  python3 tools/gatecheck.py "$p" >/dev/null; rc=$?
  # the template's "定了：{…}" left unfilled is not a decision, whatever record line follows it ("- 改了：…")
  python3 - "$p" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
r = (p / "REVIEW.md").read_text(encoding="utf-8").replace('- 原话："……"', '- 原话："选 B"', 1).replace("- 定了：{…}　改了：{…}", "- 定了：{…}　改了：{…}\n- 改了：结尾短一点", 1)
(p / "REVIEW.md").write_text(r, encoding="utf-8")
PY
  python3 tools/gatecheck.py "$p" >/dev/null; rc4=$?
  # a decision with no words of the person's is no record (an agent can write that line alone), and a decision still pending is none
  rev() { cp "$ROOT/templates/REVIEW.md" "$p/" && python3 - "$p" "$1" "$2" <<'PY'
import sys
from pathlib import Path
p, said, decided = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
r = (p / "REVIEW.md").read_text(encoding="utf-8")
if said: r = r.replace('- 原话："……"', f'- 原话："{said}"', 1)
if decided: r = r.replace("- 定了：{…}　改了：{…}", f"- 定了：{decided}　改了：无", 1)
(p / "REVIEW.md").write_text(r, encoding="utf-8")
PY
  }
  rev "" "立意卡 B"; c=$(python3 tools/gatecheck.py "$p"); rc5=$?
  rev "选 B" "待定"; d=$(python3 tools/gatecheck.py "$p"); rc6=$?
  case "$rc5:$c" in 1:*"the person's words"*) case "$c" in *"the decision"*) rc5="5 (names the decision too)" ;; esac ;; *) rc5="5 ($rc5)" ;; esac
  case "$rc6:$d" in 1:*"the decision"*) case "$d" in *"the person's words"*) rc6="6 (names the words too)" ;; esac ;; *) rc6="6 ($rc6)" ;; esac
  # the one record: REVIEW.md's words and decision pass with DECISIONS.md as the template leaves it; an older project's concept
  # row, written as the template asked until 2026-11, is read as before and is no error
  rev "选 B，结尾再短一点" "立意卡 B"; cp "$ROOT/templates/DECISIONS.md" "$p/"
  a=$(python3 tools/gatecheck.py "$p"); rc2=$?
  python3 - "$p" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
d = (p / "DECISIONS.md").read_text(encoding="utf-8").replace("| concept 立意 | {own / review / delegate} | 见 REVIEW.md 关卡 ① |", "| concept 立意 | own | 已定（关卡 ①）：B |", 1)
(p / "DECISIONS.md").write_text(d, encoding="utf-8")
PY
  e=$(python3 tools/gatecheck.py "$p"); rc7=$?
  cp "$ROOT/templates/REVIEW.md" "$ROOT/templates/DECISIONS.md" "$p/" && python3 - "$p" <<'PY'
import sys
from pathlib import Path
p = Path(sys.argv[1])
r = (p / "REVIEW.md").read_text(encoding="utf-8")
(p / "REVIEW.md").write_text(r.replace("## 关卡 ① 立意和大纲\n", "## 关卡 ① 立意和大纲\n- 用户授权跳过（2026-10-12）。原话：“你直接做，中间不用我看”\n", 1), encoding="utf-8")
PY
  b=$(python3 tools/gatecheck.py "$p"); rc3=$?
  if [ $rc = 1 ] && [ "$rc4" = 1 ] && [ "$rc5" = 1 ] && [ "$rc6" = 1 ] && [ $rc2 = 0 ] && [ "$rc7" = 0 ] && [ $rc3 = 0 ] && printf '%s' "$a" | grep -q "gate ① decided" \
    && ! printf '%s' "$a" | grep -q DECISIONS && printf '%s' "$e" | grep -q "gate ① decided" && printf '%s' "$b" | grep -q "waived in the user's own words (2026-10-12"
  then ok "gate record: REVIEW.md's words and decision pass, with DECISIONS.md as the template leaves it and with an older project's concept row; a decision without the person's words does not, nor one still 待定, nor an unfilled 定了：{…} with a line after it; the user's waiver passes under gate ①, not under gate ③ alone"
  else bad "gate record with the lines filled in ($rc/$rc4/$rc5/$rc6/$rc2/$rc7/$rc3): $a | $c | $d | $e | $b"; fi
  python3 -c "import sys, re; f = sys.argv[1]; s = open(f, encoding='utf-8').read(); open(f, 'w', encoding='utf-8').write(re.sub(r'(?m)^- Effort: standard', '- Effort: quick', s))" "$p/BRIEF.md" && cp "$ROOT/templates/REVIEW.md" "$p/"
  a=$(python3 tools/gatecheck.py "$p"); rc=$?
  [ $rc = 0 ] && printf '%s' "$a" | grep -q "Effort quick" && ok "gate record: a quick project is not checked" || bad "gate record on quick (exit $rc): $a"
  stop_plan_checks "$t"
  rm -rf "$t"
}

# where a film stops (tools/gatecheck.py's plan_of; CLAUDE.md, 停在哪): the plan from the BRIEF's Stops line and the film's own
# facts; a short film goes from gate ① to gate ③, whose page carries the storyboard; a long one keeps gate ② whatever the line
# says, until the user's own words take it away; a BRIEF with no Stops line is held to what it was held to before
stop_plan_checks() {
  local t=$1 p q a b c d e i k rc rc2 rc3
  a=$(python3 - <<'PY'
import sys
sys.path.insert(0, "tools")
import gatecheck as G
bad = []
for line, want in (("default", None), ("", None), ("{x}", None), ("1, 3", {"1", "3"}), ("①②③", {"1", "2", "3"}), ("1, E3, 3", {"1", "3", "E3"}), ("每步都看", {"1", "2", "3"}), ("all, E1", {"1", "2", "3", "E1"}), ("13", None),
                   ("1-3", {"1", "2", "3"}), ("①–③, E3", {"1", "2", "3", "E3"}), ("1, E9, 3", {"1", "3"}), ("1, 2, E3, 3", {"1", "2", "3", "E3"})):
    if G.named_stops(line) != want:
        bad.append(f"named_stops({line!r}) = {G.named_stops(line)}")
for line, want in (("1920x1080, 30 fps, exactly 103.0s (3090 frames)", 103), ("{W}x{H}, {fps} fps, exactly {N}s ({frames} frames)", None), ("1080x1920, 30 fps, {60–90}s", 90),
                   ("1920x1080, 30 fps, 12 min", 720), ("1920x1080, 30 fps, 约 45 秒", 45), ("1:30", 90), ("3 minutes", 180), ("5 mins", 300), ("120 seconds", 120), ("100 sec", 100),
                   ("两分钟", 120), ("十五分钟", 900), ("1分30秒", 90), ("2m30s", 150), ("1 min 40 s", 100), ("1 小时 5 分钟", 3900), ("30 fps, 1:02:03", 3723), ("2–3 min", 180),
                   ("1080x1920, 9:16, 30 fps, exactly 20s", 20), ("h264, 30 fps", None), ("out.mp4 s", None), ("1920x1080, 24 fps, exactly 8s (192 frames)", 8),
                   ("1920x1080, 30 fps, 12:40（23:42 亲手改稿后估约）", 760), ("1920x1080, 30 fps (about 45s)", 45)):
    if G.film_seconds(line) != want:
        bad.append(f"film_seconds({line!r}) = {G.film_seconds(line)}")
for path, want in (("out/final.mp4", True), ("out/final/film-4k.mp4", True), ("media/film.mp4", True), ("media/videos/s/1080p30/S.mp4", True), ("media/videos/s/480p15/S.mp4", False),
                   ("out/draft.mp4", False), ("out/animatic.mp4", False), ("out/final.failed.mp4", False)):
    if G.is_final(path) != want:
        bad.append(f"is_final({path!r}) = {G.is_final(path)}")
# which films come after the storyboard: any whole film, whatever it is called; not an animatic, a sample, a failed patch's film, a draft scene of Manim's, a part
for path, args, want in (("out/final.mp4", (), True), ("out/film.mp4", (), True), ("out/video_4k.mp4", (), True), ("renders/x.mp4", (), True), ("out/draft.mp4", (), True),
                         ("media/videos/s/1080p30/S.mp4", (), True), ("out/draft.mp4", (100, 120), True), ("out/animatic.mp4", (), False), ("out/animatic-v2.mp4", (), False),
                         ("out/review/sketch/a.mp4", (), False), ("out/check/x.mp4", (), False), ("out/proxy/final.mp4", (), False), ("out/final.failed.mp4", (), False),
                         ("media/videos/s/480p15/S.mp4", (), False), ("out/lookdev.mp4", (15, 120), False), ("../elsewhere/final.mp4", (), False)):
    if G.asks_gate2(path, *args) != want:
        bad.append(f"asks_gate2({path!r}, {args}) = {G.asks_gate2(path, *args)}")
print("; ".join(bad))
PY
)
  [ -z "$a" ] && ok "stop plan: a Stops line's stops (numbers, ①②③, a range, E0–E5, 每步都看; default and {…} name none), an Output line's length however it is written (s, sec, min, minutes, 1:30, 2m30s added up, 两分钟; a 9:16 frame is none), which film is the final, and which films come after the storyboard" \
    || bad "stop plan, the small readers: $a"
  rec() { python3 - "$@" <<'PY'
import re, sys
from pathlib import Path
p = Path(sys.argv[1])
def sub(name, old, new):
    f = p / name; s = f.read_text(encoding="utf-8")
    if old not in s: sys.exit(f"{name} has no {old!r}")
    f.write_text(s.replace(old, new, 1), encoding="utf-8")
def line(key, value):
    f = p / "BRIEF.md"; s = f.read_text(encoding="utf-8"); f.write_text(re.sub(rf"(?m)^- {key}: .*$", f"- {key}: {value}", s, count=1), encoding="utf-8")
for w in sys.argv[2:]:
    if w.startswith("len="): sub("BRIEF.md", "exactly {N}s ({frames} frames)", f"exactly {w[4:]}s ({int(w[4:]) * 30} frames)")
    elif w == "g1":
        sub("REVIEW.md", '- 原话："……"', '- 原话："选 A"'); sub("REVIEW.md", "- 定了：{…}　改了：{…}", "- 定了：立意卡 A　改了：无")
    elif w == "g2": sub("REVIEW.md", "## 关卡 ② 分镜\n", '## 关卡 ② 分镜\n- 原话："通过"\n- 定了：照分镜做\n')
    elif w == "g2-decided-only": sub("REVIEW.md", "## 关卡 ② 分镜\n", "## 关卡 ② 分镜\n- 定了：照分镜做\n")
    elif w == "g2-words": sub("REVIEW.md", "## 关卡 ② 分镜\n- 定了：照分镜做\n", '## 关卡 ② 分镜\n- 原话："可以，照这个做"\n- 定了：照分镜做\n')
    elif w == "waive1": sub("REVIEW.md", "## 关卡 ① 立意和大纲\n", "## 关卡 ① 立意和大纲\n- 用户授权跳过（2026-11-10）。原话：“立意你定”\n")
    elif w == "waive1-scope": sub("REVIEW.md", "## 关卡 ① 立意和大纲\n", "## 关卡 ① 立意和大纲\n- 用户授权跳过（2026-11-10）。原话：“立意你定”\n- 范围：只跳过关卡 ①\n")
    elif w == "g3": sub("REVIEW.md", "## 关卡 ③ 初版\n", '## 关卡 ③ 初版\n- 原话："可以发"\n- 定了：放行\n')
    elif w == "waive2": sub("REVIEW.md", "## 关卡 ② 分镜\n", "## 关卡 ② 分镜\n- 用户授权跳过（2026-11-10）。原话：“分镜不用给我看，直接做初版”\n- 范围：跳过关卡 ②\n")
    elif w == "nostops": f = p / "BRIEF.md"; f.write_text(re.sub(r"(?m)^- Stops:.*\n", "", f.read_text(encoding="utf-8"), count=1), encoding="utf-8")
    elif "=" in w: line(*w.split("=", 1))
PY
  }
  fill3() { python3 - "$1" <<'PY'
import json, sys
f = sys.argv[1] + "/out/review/gate-3.json"
def fill(x):
    if isinstance(x, dict): return {k: fill(v) for k, v in x.items()}
    if isinstance(x, list): return [fill(v) for v in x]
    return "填好了" if isinstance(x, str) and x.startswith("{") else x
d = fill(json.load(open(f, encoding="utf-8"))); d.pop("assets", None); d["least_sure"] = []; d["decisions"][0]["recommend"] = "OK"
json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False)
PY
  }
  plan() { vh status "$1" --json | python3 -c 'import json, sys; d = json.load(sys.stdin); print(" ".join(s["id"] + ":" + s["state"] for s in d["stations"]), "|", ",".join(d["stops"]["gates"]), "|", ",".join(d["stops"]["kept"]))'; }
  # the plan by the film's own facts: its length, its engine, its budget; what the Stops and Director lines add
  OVH_PROJECTS="$t" vh new math sp >/dev/null 2>&1; p=$(ls -d "$t"/*-sp); rec "$p" len=45
  a=$(plan "$p"); rec "$p" "Budget=¥200"; b=$(plan "$p"); rec "$p" "Budget=default" "Engine=canvas-film + Three.js"; c=$(plan "$p")
  rec "$p" "Engine=Manim CE" "Stops=1, 2, E3, 3"; d=$(plan "$p"); rec "$p" "Stops=default" "Director=storyboard=own, rest=delegate"; e=$(plan "$p")
  if [ "$a" = "1:in_progress 3:not_started deliver:not_started | 1,3 | " ] && [ "$b" = "1:in_progress 2:not_started 3:not_started deliver:not_started | 1,2,3 | " ] && [ "$c" = "$b" ] \
    && [ "$d" = "1:in_progress 2:not_started E3:not_started 3:not_started deliver:not_started | 1,2,3 | " ] && [ "$e" = "$b" ]
  then ok "stop plan: a 45 s film with nothing paid stops at gates ① and ③; a budget with money in it, a 3D engine, a Stops line that names it or storyboard=own add gate ②; a checkpoint on the Stops line is a stop"
  else bad "stop plan by the film's facts: $a || $b || $c || $d || $e"; fi
  # the same facts written another way: a length in minutes, a budget with no currency, a lower-case key; and what is no fact:
  # type 10 named in a comment or in another line, a budget of nothing
  rec "$p" "Director=default" "Output=1920x1080, 30 fps, 3 minutes"; a=$(plan "$p")
  rec "$p" "Output=1920x1080, 30 fps, exactly 45s (1350 frames)" "Budget=200"; b=$(plan "$p")
  rec "$p" "Budget=0"; printf '%s\n' '' '<!-- a longer cut would follow video-types/10-long-explainer.md -->' '- Refs: the pacing table of `video-types/10-long-explainer.md`' >> "$p/BRIEF.md"; c=$(plan "$p")
  rec "$p" "Output=1920x1080, 30 fps, exactly 120s (3600 frames)" "Stops=1, 3"; python3 -c 'import sys; f = sys.argv[1] + "/BRIEF.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("- Stops: 1, 3", "- stops: 1, 3", 1))' "$p"; d=$(plan "$p")
  e=$(vh status "$p" | sed -n 2p)
  if [ "$a" = "1:in_progress 2:not_started 3:not_started deliver:not_started | 1,2,3 | " ] && [ "$b" = "$a" ] && [ "$c" = "1:in_progress 3:not_started deliver:not_started | 1,3 | " ] \
    && [ "$d" = "1:in_progress 2:not_started 3:not_started deliver:not_started | 1,2,3 | 2" ] && case "$e" in "stops: ① ② ③ (gate ②: 120 s long (over 90 s); the Stops line leaves gate ② out"*) true ;; *) false ;; esac
  then ok "stop plan: \"3 minutes\" is a length and a budget with no currency is a budget; type 10 named in a comment or another line is not the film's type and a budget of 0 is none; \"- stops:\" in lower case is the Stops line (not a project from before it)"
  else bad "stop plan, the facts written another way: $a || $b || $c || $d || $e"; fi
  # gate ①'s message says where the film stops; the user's own words settling the concept need no page: the record alone passes
  OVH_PROJECTS="$t" vh new math sm >/dev/null 2>&1; q=$(ls -d "$t"/*-sm); rec "$q" len=45; mkdir -p "$q/out/review"
  printf '%s\n' '{"summary": "一句", "decisions": [{"id": "c", "question": "哪个", "options": ["A", "B"], "recommend": "A"}]}' > "$q/out/review/gate-1.json"
  a=$(vh gate "$q" 1 --page 2>/dev/null | tail -n 1); rec "$q" "Budget=\$5"; b=$(vh gate "$q" 1 --page 2>/dev/null | tail -n 1)
  rec "$q" "Budget=default" "Review language=en"; c=$(vh gate "$q" 1 --page 2>/dev/null | tail -n 1)
  rm -rf "$q/out/review"; rec "$q" g1; python3 tools/gatecheck.py "$q" >/dev/null 2>&1; rc=$?; d=$(plan "$q")
  if [ "$a" = "这支片子我打算停两次：这一次（立意）和初版；分镜不单独停，跟初版放在同一页给你看。想多看一步或少看一步，回我一句就行。" ] \
    && [ "$b" = "这支片子我打算停三次：这一次（立意）、分镜、初版；分镜单独停，因为有付费调用。想多看一步或少看一步，回我一句就行。" ] \
    && case "$c" in "I plan to stop twice on this film: now (the concept) and at the first draft;"*"Tell me in a sentence if you want to see more, or less.") true ;; *) false ;; esac \
    && [ "$rc" = 0 ] && [ "$d" = "1:done 3:in_progress deliver:not_started | 1,3 | " ]
  then ok "stop plan: gate ①'s message ends with where this film stops and that a sentence changes it (twice; three times and why; in the review language); the concept on record with no page (the user's own brief) passes gate ①"
  else bad "stop plan in gate ①'s message (gatecheck $rc): $a || $b || $c || $d"; fi
  # gate ③'s page waits for gate ① on record too, as render and check do (a BRIEF with no Stops line as well): not sent, nothing
  # written; with the person's words and decision, or the user's waiver of gate ①, it goes; a quick film's page goes
  e=""
  for k in g31:"" g32:g1 g33:waive1-scope g34:Effort=quick; do
    OVH_PROJECTS="$t" vh new math "${k%%:*}" >/dev/null 2>&1; q=$(ls -d "$t"/*-"${k%%:*}"); rec "$q" len=4 nostops ${k#*:}
    vh gate "$q" 3 --init >/dev/null 2>&1; fill3 "$q"; a=$(vh gate "$q" 3 --page 2>&1); rc=$?
    case "${k%%:*}:$rc" in
      g31:2) case "$a" in *"Gate ① concept and outline is in this film's plan"*"no record of it"*"bin/vh gate $q 1"*) [ ! -e "$q/out/review/gate-3.html" ] || e="$e | g31 wrote a page" ;; *) e="$e | g31 said: $(printf '%s' "$a" | head -c 300)" ;; esac ;;
      g31:*) e="$e | gate ③ with no record of gate ① exited $rc" ;;
      *:0) ;;
      *) e="$e | ${k%%:*} (${k#*:}) exited $rc: $(printf '%s' "$a" | tail -c 200)" ;;
    esac
  done
  [ -z "$e" ] && ok "stop plan: gate ③'s page is not sent while gate ① has no record (a BRIEF with no Stops line too), and goes with the person's words and decision, the user's waiver of gate ①, or Effort quick" \
    || bad "stop plan, gate ③ before gate ①:$e"
  if ! command -v ffmpeg >/dev/null; then skip "stop plan: a short film to its delivery, a long one held at its storyboard" "no ffmpeg"; return; fi
  mk() { ffmpeg -nostdin -v error -y -f lavfi -i "color=c=0x303030:s=1920x1080:r=30:d=$2" -pix_fmt yuv420p "$1"; }
  # a short film: gate ③'s skeleton includes the storyboard, and its page is refused until bin/vh storyboard has written it;
  # then the person's answer and a final that passes are the delivery
  rm -rf "$p"; OVH_PROJECTS="$t" vh new math sp >/dev/null 2>&1; p=$(ls -d "$t"/*-sp); rec "$p" len=4 g1; mkdir -p "$p/out"; mk "$p/out/draft.mp4" 4
  a=$(vh gate "$p" 3 --init 2>&1); fill3 "$p"; b=$(vh gate "$p" 3 --page 2>&1); rc=$?
  printf '%s\n' '{"shots": [{"id": "S01", "segment": "开头", "start": 0, "end": 2, "reads": "a"}, {"id": "S02", "segment": "开头", "start": 2, "end": 4, "reads": "b"}]}' > "$p/shots.json"
  vh storyboard "$p" >/dev/null 2>&1; c=$(vh gate "$p" 3 --page 2>&1); rc2=$?; d=$(plan "$p")
  rec "$p" g3; mk "$p/out/final.mp4" 4; vh check "$p/out/final.mp4" >/dev/null 2>&1; rc3=$?; e=$(plan "$p")
  if case "$a" in *"no storyboard stop, so this page includes the storyboard"*) true ;; *) false ;; esac && grep -q '"include": "out/check/storyboard/review.json"' "$p/out/review/gate-3.json" \
    && [ "$rc" = 2 ] && case "$b" in *"include out/check/storyboard/review.json"*"bin/vh storyboard writes"*) true ;; *) false ;; esac \
    && [ "$rc2" = 0 ] && grep -q 'S02' "$p/out/review/gate-3.html" && [ "$d" = "1:done 3:waiting_person deliver:not_started | 1,3 | " ] && [ "$rc3" = 0 ] && [ "$e" = "1:done 3:done deliver:done | 1,3 | " ]
  then ok "stop plan, a short film: gate ③'s skeleton includes the storyboard and its page is not sent without it; with it the shots are on the page; the person's answer and a final that passes bin/vh check are the delivery, with no gate ②"
  else bad "stop plan, a short film to its delivery ($rc/$rc2/$rc3): $a || $b || $c || $d || $e"; fi
  # a long film whose Stops line leaves gate ② out: it stays in the plan; gate ③'s page is not sent and the final fails its check
  # (a draft does not) until gate ② is decided, or waived in the user's own words
  OVH_PROJECTS="$t" vh new math sl >/dev/null 2>&1; q=$(ls -d "$t"/*-sl); rec "$q" len=100 g1 "Stops=1, 3"; mkdir -p "$q/out"; mk "$q/out/draft.mp4" 100; cp "$q/out/draft.mp4" "$q/out/final.mp4"
  a=$(plan "$q"); vh gate "$q" 3 --init >/dev/null 2>&1; fill3 "$q"
  b=$(vh gate "$q" 3 --page 2>&1); rc=$?; [ ! -e "$q/out/review/gate-3.html" ] || rc="$rc, and a page"
  c=$(vh check "$q/out/draft.mp4" 2>&1); d=$(vh check "$q/out/final.mp4" 2>&1); rc2=$?
  rec "$q" waive2; vh gate "$q" 3 --page >/dev/null 2>&1; rc3=$?; e=$(vh check "$q/out/final.mp4" 2>&1 | grep -c "no record of gate"); e="$e $(plan "$q")"
  cp "$q/out/draft.mp4" "$q/out/animatic.mp4"; mkdir -p "$q/out/review/sketch"; cp "$q/out/draft.mp4" "$q/out/review/sketch/look.mp4"; mk "$q/out/part.mp4" 12
  k=""; for i in animatic.mp4 review/sketch/look.mp4 part.mp4; do vh check "$q/out/$i" 2>&1 | grep -q "no record of gate" && k="$k $i"; done
  if [ "$a" = "1:done 2:in_progress 3:not_started deliver:not_started | 1,2,3 | 2" ] && [ "$rc" = 2 ] && case "$b" in *"Gate ② storyboard is in this film's plan (100 s long (over 90 s))"*"is not sent"*"only the user's own words take a stop away"*) true ;; *) false ;; esac \
    && case "$c" in *"✗"*"no record of gate ②"*) true ;; *) false ;; esac && [ -z "$k" ] \
    && [ "$rc2" = 1 ] && case "$d" in *"✗"*"no record of gate ②"*"100 s long (over 90 s)"*"the person's words"*'"- 定了：…"'*"用户授权跳过"*) true ;; *) false ;; esac \
    && [ "$rc3" = 0 ] && [ "$e" = "0 1:done 2:skipped 3:waiting_person deliver:not_started | 1,2,3 | 2" ]
  then ok "stop plan, a long film: a Stops line that leaves gate ② out does not take it out; gate ③'s page is not sent and bin/vh check fails the film, a draft too (not an animatic, a sample under out/review/ or a 12 s part), until the user's own waiver is under gate ②"
  else bad "stop plan, a long film whose Stops line leaves gate ② out ($rc/$rc2/$rc3; held without cause:$k): $a || $b || $(printf '%s' "$d" | grep -A3 'gate record') || $e"; fi
  # a waiver of gate ① is gate ①'s: gate ② is asked all the same, by bin/vh check as by bin/vh gate (with a scope line and without)
  k=""
  for i in waive1 waive1-scope; do
    rm -rf "$q"; OVH_PROJECTS="$t" vh new math sl >/dev/null 2>&1; q=$(ls -d "$t"/*-sl); rec "$q" len=100 "$i" "Stops=1, 3"; mkdir -p "$q/out"; mk "$q/out/final.mp4" 100
    a=$(vh check "$q/out/final.mp4" 2>&1); rc=$?; vh gate "$q" 3 --init >/dev/null 2>&1; fill3 "$q"; vh gate "$q" 3 --page >/dev/null 2>&1; rc2=$?; b=$(plan "$q")
    case "$rc:$rc2:$a" in 1:2:*"no record of gate ②"*) ;; *) k="$k | $i: check $rc, gate $rc2" ;; esac
    [ "$b" = "1:skipped 2:in_progress 3:not_started deliver:not_started | 1,2,3 | 2" ] || k="$k | $i: $b"
  done
  [ -z "$k" ] && ok "stop plan: a waiver of gate ① alone does not pass gate ②: bin/vh check fails the film and bin/vh gate refuses gate ③'s page, with a scope line and without, and status has gate ② still to do" \
    || bad "stop plan, a waiver of gate ① and gate ②:$k"
  # gate ② on record is the person's words and a decision, as gate ①'s: a decision alone is a line an agent can write
  rm -rf "$q"; OVH_PROJECTS="$t" vh new math sl >/dev/null 2>&1; q=$(ls -d "$t"/*-sl); rec "$q" len=100 g1 g2-decided-only; mkdir -p "$q/out"; mk "$q/out/final.mp4" 100
  a=$(vh check "$q/out/final.mp4" 2>&1); rc=$?; vh gate "$q" 3 --init >/dev/null 2>&1; fill3 "$q"; vh gate "$q" 3 --page >/dev/null 2>&1; rc2=$?; b=$(plan "$q")
  c=$(vh status "$q" | grep "关卡 ②")
  rec "$q" g2-words; vh check "$q/out/final.mp4" >/dev/null 2>&1; rc3=$?; vh gate "$q" 3 --page >/dev/null 2>&1; d=$?
  if [ "$rc:$rc2" = 1:2 ] && case "$a" in *"no record of gate ②"*"the person's words"*) true ;; *) false ;; esac && case "$a" in *'the decision: "- 定了：…"'*"gate ②"*) false ;; *) true ;; esac \
    && [ "$b" = "1:done 2:waiting_agent 3:not_started deliver:not_started | 1,2,3 | " ] && case "$c" in *"decided, but without the person's words"*"gate ③'s page"*) true ;; *) false ;; esac && [ "$rc3:$d" = 0:0 ]
  then ok "stop plan: gate ② decided without the person's words is no record: bin/vh check fails the film naming the words (not the decision), bin/vh gate refuses gate ③'s page, status waits for the agent; with the words, both pass"
  else bad "stop plan, gate ② decided without the person's words ($rc/$rc2, then $rc3/$d): $(printf '%s' "$a" | grep -A3 'gate record') || $b || $c"; fi
  rm -rf "$q"; OVH_PROJECTS="$t" vh new math sl >/dev/null 2>&1; q=$(ls -d "$t"/*-sl); rec "$q" len=100 g1 g2; mkdir -p "$q/out"; mk "$q/out/final.mp4" 100
  vh check "$q/out/final.mp4" >/dev/null 2>&1; rc=$?; vh gate "$q" 3 --init >/dev/null 2>&1; fill3 "$q"; vh gate "$q" 3 --page >/dev/null 2>&1; rc2=$?
  a=$(plan "$q"); grep -q '"include"' "$q/out/review/gate-3.json" && b=include || b=plain
  # a BRIEF with no Stops line (a project from before the templates had one): the three gates, and only gate ① is asked for
  OVH_PROJECTS="$t" vh new math so >/dev/null 2>&1; p=$(ls -d "$t"/*-so); rec "$p" len=100 g1 nostops; mkdir -p "$p/out"; cp "$q/out/final.mp4" "$p/out/final.mp4"
  c=$(plan "$p"); vh check "$p/out/final.mp4" >/dev/null 2>&1; rc3=$?; vh gate "$p" 3 --init >/dev/null 2>&1; fill3 "$p"; vh gate "$p" 3 --page >/dev/null 2>&1; d=$?
  e=$(vh status "$p" | sed -n 2p)
  if [ "$rc:$rc2" = 0:0 ] && [ "$a" = "1:done 2:done 3:waiting_person deliver:not_started | 1,2,3 | " ] && [ "$b" = plain ] \
    && [ "$c" = "1:done 2:in_progress 3:not_started deliver:not_started | 1,2,3 | " ] && [ "$rc3:$d" = 0:0 ] && [ "$e" = "stops: ① ② ③ (the BRIEF has no Stops line: the three gates)" ]
  then ok "stop plan: a long film with gate ② decided passes its check and sends gate ③'s page (no storyboard include); a BRIEF with no Stops line keeps the three gates and is held to gate ① alone, as before"
  else bad "stop plan, three stops on record and a BRIEF with no Stops line ($rc/$rc2, $rc3/$d): $a | $b || $c || $e"; fi
}
