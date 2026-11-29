# shellcheck shell=bash

# bin/vh status: a new standard project works towards gate ①; a page out waits for the person; a desk submission waits for
# the agent until it is handed over and REVIEW.md has its decision, and then the next gate is in progress; a Director stop
# adds its checkpoint; quick skips the gates; the user's waiver skips what it names; a pause waits for the person; a delivery
# record or a final film with a passing check record is delivered; a command running shows; the human view stays short
status_checks() {
  local t p q a b c d e k rc rc2
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  OVH_PROJECTS="$t" vh new math st >/dev/null 2>&1; p=$(ls -d "$t"/*-st)
  cat > "$t/st.py" <<'PY'
import json, subprocess, sys
vh, p, want = sys.argv[1:4]
d = json.loads(subprocess.run([*vh.split("|"), "status", p, "--json"], capture_output=True, text=True).stdout)
got = " ".join(f"{s['id']}:{s['state']}" for s in d["stations"]) + f" | {d['waiting_on']}"
print(got if got == want else f"{got}  (want {want})")
for k in sys.argv[4:]:   # extra checks: a python expression over d
    if not eval(k, {"d": d}):
        print(f"not: {k}")
PY
  st() { python3 "$t/st.py" "$VH_BASH|$ROOT/bin/vh" "$@"; }
  a=$(st "$p" "1:in_progress 3:not_started deliver:not_started | agent" 'd["version"] == 1 and d["project"]["effort"] == "standard" and d["project"]["type"] == "01-math-science-explainer"' \
    'd["review"]["current"] is None and d["renders"] == [] and d["check"] is None and d["open"] == {"review_items": [], "facts_to_verify": []}' \
    'd["stops"]["gates"] == ["1", "3"] and d["stops"]["line"] == "default" and d["stops"]["costly"] == [] and d["stops"]["kept"] == []')
  b=$(vh status "$p"); rc=$?
  [ "$a" = "1:in_progress 3:not_started deliver:not_started | agent" ] && [ $rc = 0 ] && [ "$(printf '%s\n' "$b" | wc -l | tr -d ' ')" -le 9 ] && case "$b" in *$'\n'"stops: ① ③ (a short film"*) true ;; *) false ;; esac \
    && ok "status: a new standard project works towards gate ①, the rest not started; its plan is gates ① and ③ (stops:, and --json stops), the storyboard on gate ③'s page (--json version 1; a short human view)" || bad "status of a new project (rc $rc): $a | $b"
  stops_line "$p" "1, 2, 3"   # the checks below follow a film that stops at its storyboard too
  # a page out (the page channel): waiting for the person; a desk submission: waiting for the agent, until handed over and recorded
  mkdir -p "$p/out/review" && cp tools/fixtures/review/zh/out/review/gate-1.json "$p/out/review/" && : > "$p/SCRIPT.md" && vh gate "$p" 1 --page >/dev/null 2>&1
  a=$(st "$p" "1:waiting_person 2:not_started 3:not_started deliver:not_started | person" 'd["stations"][0]["page"] == "out/review/gate-1.html" and d["review"]["current"] == "1"')
  python3 - "$p" <<'PY'
import json, sys
from pathlib import Path

project = Path(sys.argv[1])
record = project / "out/review/feedback/1-20261128-120000.json"
record.parent.mkdir()
record.write_text(json.dumps({"round": "1", "lang": "zh", "submitted_at": "2026-11-28T12:00:00+08:00",
                              "decisions": {"look": "L2"}, "items": [{"target": "range:3-4.5",
                              "status": "change", "text": "这里太快", "t": 3, "t1": 4.5}]}))
with (project / "REVIEW.md").open("a", encoding="utf-8") as f:
    f.write(f'\n## 审阅台反馈 · 关卡 1 · 2026-11-28\n- 反馈原件：`{record.relative_to(project)}`\n- 原话：“这里太快”\n- 定了：　改了：\n')
PY
  b=$(st "$p" "1:waiting_agent 2:not_started 3:not_started deliver:not_started | agent" 'd["stations"][0]["feedback"]["pending"] == 1' \
    '"saved submission" in d["next_step"]["do"] and d["next_step"]["commands"] == []' \
    '[(i["target"], i["label"]) for i in d["open"]["review_items"]] == [("range:3-4.5", "片段 0:03.0–0:04.5")]')
  printf '%s\n' '{"files":["1-20261128-120000.json"]}' > "$p/out/review/feedback/.consumed"
  c=$(st "$p" "1:waiting_agent 2:not_started 3:not_started deliver:not_started | agent" 'd["stations"][0]["feedback"]["handed"] == 1' 'len(d["open"]["review_items"]) == 1')
  python3 tools/gatecheck.py "$p" >/dev/null 2>&1; rc=$?   # gate ① as render and check read it: no decision yet
  python3 -c 'import sys; f = sys.argv[1] + "/REVIEW.md"; s = open(f, encoding="utf-8").read(); i = s.index("## 审阅台反馈"); open(f, "w", encoding="utf-8").write(s[:i] + s[i:].replace("- 定了：　改了：", "- 定了：L2，开头放慢　改了：0:03–0:04.5", 1))' "$p"   # under the desk's section
  # the decision and the words in REVIEW.md are the record: done, the concept read from there (DECISIONS.md as the template leaves it)
  q=$(st "$p" "1:done 2:in_progress 3:not_started deliver:not_started | agent" 'd["open"]["review_items"] == []' \
    'd["stations"][0]["record"]["from"] == "gate1" and d["stations"][0]["record"]["concept_on_record"] is True and d["stations"][0]["record"]["concept_from"] == "REVIEW.md"' \
    'd["stations"][0]["record"]["concept"] == "L2，开头放慢"')
  python3 tools/gatecheck.py "$p" >/dev/null 2>&1; rc2=$?
  if [ "$a" = "1:waiting_person 2:not_started 3:not_started deliver:not_started | person" ] && [ "$b" = "1:waiting_agent 2:not_started 3:not_started deliver:not_started | agent" ] \
    && [ "$c" = "1:waiting_agent 2:not_started 3:not_started deliver:not_started | agent" ] \
    && [ $rc = 1 ] && [ "$q" = "1:done 2:in_progress 3:not_started deliver:not_started | agent" ] && [ $rc2 = 0 ]
  then ok "status: a page out waits for the person; a submission waits for the agent (pending, then handed over) with its open items; gate ① is done when gatecheck says so (the decision and the words in REVIEW.md, its one record; the concept read from its 定了 line), then gate ② is in progress"
  else bad "status through gate ① (gatecheck $rc/$rc2): $a || $b || $c || $q"; fi
  # a Director stop, a running command, a delivery record
  python3 -c 'import sys; f = sys.argv[1] + "/BRIEF.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("- Director: default", "- Director: hook=own, stop=E3", 1))' "$p"
  printf '{"v":1,"event":"start","run":"9-1","t":%s,"cmd":"render","args":["%s"],"pid":%s}\n' "$(date +%s)" "$p" "$$" >> "$p/.ovh/activity.jsonl"
  a=$(st "$p" "1:done 2:in_progress E3:not_started 3:not_started deliver:not_started | agent" '[r["cmd"] for r in d["activity"]["running"]] == ["render"]')
  b=$(vh status "$p")
  mkdir -p "$p/out" && : > "$p/out/final.mp4" && : > "$p/out/final.upload.mp4"
  printf '{"tool": "bin/vh deliver", "output": "final.upload.mp4", "master": "final.mp4", "time": "2026-10-19T12:00:00"}\n' > "$p/out/final.upload.mp4.deliver.json"
  c=$(st "$p" "1:done 2:in_progress E3:not_started 3:not_started deliver:not_started | agent" 'd["deliveries"][0]["output"] == "out/final.upload.mp4"' \
    'sorted(r["path"] for r in d["renders"]) == ["out/final.mp4", "out/final.upload.mp4"]' '"gate ③ is not decided" in d["stations"][-1]["note"]')
  python3 -c 'import sys; f = sys.argv[1] + "/REVIEW.md"; s = open(f, encoding="utf-8").read(); i = s.index("## 关卡 ③"); open(f, "w", encoding="utf-8").write(s[:i] + s[i:].replace("- 原话：\n", "- 原话：“可以发了”\n", 1).replace("- 定了：　改了：", "- 定了：发布　改了：无", 1))' "$p"
  d=$(st "$p" "1:done 2:not_started E3:not_started 3:done deliver:done | agent" 'd["stations"][-1]["note"] == "bin/vh deliver: out/final.upload.mp4"')
  if [ "$a" = "1:done 2:in_progress E3:not_started 3:not_started deliver:not_started | agent" ] && case "$b" in *"running: render"*) true ;; *) false ;; esac \
    && [ "$c" = "1:done 2:in_progress E3:not_started 3:not_started deliver:not_started | agent" ] && [ "$d" = "1:done 2:not_started E3:not_started 3:done deliver:done | agent" ]
  then ok "status: the Director's stop=E3 adds its checkpoint; a running command shows; bin/vh deliver's record is a delivery once gate ③ is done (before, its note says so)"
  else bad "status with a checkpoint, a run, a delivery: $a | $b | $c | $d"; fi
  # quick skips the gates; a waiver skips what it names; a pause waits for the person; a final film checked and passing
  OVH_PROJECTS="$t" vh new math qk --effort quick >/dev/null 2>&1; q=$(ls -d "$t"/*-qk)
  a=$(st "$q" "1:skipped 2:skipped 3:skipped deliver:in_progress | agent")
  mkdir -p "$q/out/check" && : > "$q/out/final.mp4"
  printf '{"version": 1, "video": "out/final.mp4", "t": %s, "verdict": "pass", "exit": 0, "counts": {"fail": 0, "warn": 1, "info": 0}, "findings": []}\n' "$(($(date +%s) + 5))" > "$q/out/check/final.check.json"
  b=$(st "$q" "1:skipped 2:skipped 3:skipped deliver:done | nobody" 'd["check"]["verdict"] == "pass" and d["check"]["record"] == "out/check/final.check.json"')
  OVH_PROJECTS="$t" vh new math wv >/dev/null 2>&1; q=$(ls -d "$t"/*-wv)
  python3 -c 'import sys; f = sys.argv[1] + "/REVIEW.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("## 关卡 ① 立意和大纲\n", "## 关卡 ① 立意和大纲\n- 用户授权跳过（2026-10-19）。原话：“直接做完给我看”\n- 范围：跳过关卡 ②③\n", 1))' "$q"
  c=$(st "$q" "1:in_progress 2:skipped 3:skipped deliver:not_started | agent")
  printf '\n## 暂停 · 2026-10-19\n- 原话："先停一下"\n' >> "$q/REVIEW.md"
  d=$(st "$q" "1:in_progress 2:skipped 3:skipped deliver:not_started | person" 'd["paused"] is True')
  if [ "$a" = "1:skipped 2:skipped 3:skipped deliver:in_progress | agent" ] && [ "$b" = "1:skipped 2:skipped 3:skipped deliver:done | nobody" ] \
    && [ "$c" = "1:in_progress 2:skipped 3:skipped deliver:not_started | agent" ] && [ "$d" = "1:in_progress 2:skipped 3:skipped deliver:not_started | person" ]
  then ok "status: quick skips the gates; a final film with a passing check record is delivered; a waiver skips the gates it names; a pause waits for the person"
  else bad "status: quick, waiver, pause: $a | $b | $c | $d"; fi
  # a final film REVIEW.md records with its date (a film moved off this machine since, to another drive) is the delivery, on
  # that day, in the terminal too; one inside a comment, or a draft, is not
  OVH_PROJECTS="$t" vh new math rf --effort quick >/dev/null 2>&1; q=$(ls -d "$t"/*-rf)
  printf '\n## 交付\n<!-- - 成片（2026-10-20）：out/final.mp4 -->\n- 成片（2026-10-21）：out/draft.mp4\n' >> "$q/REVIEW.md"
  a=$(st "$q" "1:skipped 2:skipped 3:skipped deliver:in_progress | agent")
  printf -- '- 成片（2026-10-23）：out/final-4k.mp4、out/final-1080p.mp4（挪到外接盘）\n' >> "$q/REVIEW.md"
  b=$(st "$q" "1:skipped 2:skipped 3:skipped deliver:done | nobody" 'd["stations"][-1]["delivered"] == {"date": "2026-10-23", "films": ["out/final-4k.mp4", "out/final-1080p.mp4"]}' '"not on this machine now" in d["stations"][-1]["note"]')
  c=$(vh status "$q")
  if [ "$a" = "1:skipped 2:skipped 3:skipped deliver:in_progress | agent" ] && [ "$b" = "1:skipped 2:skipped 3:skipped deliver:done | nobody" ] \
    && case "$c" in *"REVIEW.md records the final film (out/final-4k.mp4, out/final-1080p.mp4, 2026-10-23)"*"waiting on: nobody"*) true ;; *) false ;; esac
  then ok "status: REVIEW.md's line for the final film with its date (moved off this machine) is the delivery, on that day, and the terminal says so; one in a comment, or a draft, is not"
  else bad "status: a final film on record in REVIEW.md: $a | $b | $(printf '%s' "$c" | head -8)"; fi
  # a stop decided in the person's own words is decided, also when a later waiver covers the stops after it; a film made
  # before the delivery record (no render in its log) whose gate ③ is waived went out once its LESSONS.md was written, on the
  # day NOTES.md finalised it; with LESSONS.md still the template, or with a render in its log (its own records then say), not
  OVH_PROJECTS="$t" vh new math legacy >/dev/null 2>&1; q=$(ls -d "$t"/*-legacy)
  python3 - "$q" <<'PY'
import re, sys
from pathlib import Path
q = Path(sys.argv[1])
r = (q / "REVIEW.md").read_text(encoding="utf-8")
r = r.replace("## 关卡 ① 立意和大纲\n", "## 关卡 ① 立意和大纲\n- 原话：“用 A”\n- 定了：立意 A\n", 1)
r += "\n## 授权：之后不再停（2026-10-04）\n- 用户授权跳过（2026-10-04）。原话：“之后你自己做完”\n"
(q / "REVIEW.md").write_text(r, encoding="utf-8")
d = (q / "DECISIONS.md").read_text(encoding="utf-8")
(q / "DECISIONS.md").write_text(re.sub(r"(\| concept 立意 \|[^|\n]*\|)[^|\n]*\|", r"\1 已定（关卡 ①） |", d, count=1), encoding="utf-8")
(q / "NOTES.md").write_text((q / "NOTES.md").read_text(encoding="utf-8") + "\n[定稿 · out/final.mp4]（2026-10-04）\n- 正式画质渲完，检查通过\n", encoding="utf-8")
PY
  a=$(st "$q" "1:done 2:skipped 3:skipped deliver:in_progress | agent")
  printf '\n## 这一支片子\n- 一个形状贯穿全片时，在两种轮廓之间插值，比叠化更像长出来。\n' >> "$q/LESSONS.md"
  b=$(st "$q" "1:done 2:skipped 3:skipped deliver:done | nobody" 'd["stations"][-1]["delivered"] == {"date": "2026-10-04", "films": ["out/final.mp4"]}' '"LESSONS.md is written" in d["stations"][-1]["note"]' 'd["next_step"]["who"] == "nobody"')
  printf '{"v":1,"event":"start","run":"1760000000-1","t":1760000000.0,"cmd":"render","args":[],"cwd":"/","pid":1}\n' >> "$q/.ovh/activity.jsonl"
  c=$(st "$q" "1:done 2:skipped 3:skipped deliver:in_progress | agent")
  if [ "$a" = "1:done 2:skipped 3:skipped deliver:in_progress | agent" ] && [ "$b" = "1:done 2:skipped 3:skipped deliver:done | nobody" ] && [ "$c" = "1:done 2:skipped 3:skipped deliver:in_progress | agent" ]
  then ok "status: a stop decided in the person's words stays decided under a later waiver; a film from before the delivery record went out when its LESSONS.md was written, on the day NOTES.md finalised it, its film named; not with LESSONS.md still the template, nor once a render is in its log"
  else bad "status: an older film's end: $a | $b | $c"; fi
  # a check record keeps the film's size and mtime_ns, and a film that differs from them in either is not the one checked:
  # a film put back with an old modification time (cp -p, rsync -a, bin/vh versions use) is older than the record all the
  # same, which the time alone calls current. A record without the two (made before) goes by the film's time, as it did
  cat > "$t/ck.py" <<'PY'
import json, os, sys, time
q, what, a, b = sys.argv[1:5]
film, rec = q + "/out/final.mp4", q + "/out/check/final.check.json"
if what == "film":   # film <bytes> <modified: seconds from now | rec: the recorded mtime_ns>
    open(film, "wb").write(a.encode())
    ns = json.load(open(rec))["mtime_ns"] if b == "rec" else int((time.time() + float(b)) * 1e9)
    os.utime(film, ns=(ns, ns))
else:                # record <fields | none> <made: seconds from now>
    r = {"version": 1, "video": "out/final.mp4", "t": time.time() + float(b), "verdict": "pass", "exit": 0, "counts": {"fail": 0, "warn": 0, "info": 0}, "findings": []}
    if a == "fields":
        s = os.stat(film); r.update(size=s.st_size, mtime_ns=s.st_mtime_ns)
    json.dump(r, open(rec, "w"))
PY
  OVH_PROJECTS="$t" vh new math ck --effort quick >/dev/null 2>&1; q=$(ls -d "$t"/*-ck); mkdir -p "$q/out/check"
  python3 "$t/ck.py" "$q" film 'film one' -100 && python3 "$t/ck.py" "$q" record fields 5
  a=$(st "$q" "1:skipped 2:skipped 3:skipped deliver:done | nobody" 'd["check"]["stale"] is False')
  python3 "$t/ck.py" "$q" film 'film two!!' -200   # another film, older than the record, as a restore that keeps times puts it
  b=$(st "$q" "1:skipped 2:skipped 3:skipped deliver:in_progress | agent" 'd["check"]["stale"] is True' 'd["renders"][0]["check"]["stale"] is True')
  python3 "$t/ck.py" "$q" film 'film one' -300     # the same size, another modification time
  c=$(st "$q" "1:skipped 2:skipped 3:skipped deliver:in_progress | agent" 'd["check"]["stale"] is True')
  python3 "$t/ck.py" "$q" film 'film one, longer' rec   # the recorded modification time, another size
  d=$(st "$q" "1:skipped 2:skipped 3:skipped deliver:in_progress | agent" 'd["check"]["stale"] is True')
  python3 "$t/ck.py" "$q" film 'film one' -100 && python3 "$t/ck.py" "$q" record none 5   # a record of the old kind: by time
  e=$(st "$q" "1:skipped 2:skipped 3:skipped deliver:done | nobody" 'd["check"]["stale"] is False')
  python3 "$t/ck.py" "$q" record none -1000
  k=$(st "$q" "1:skipped 2:skipped 3:skipped deliver:in_progress | agent" 'd["check"]["stale"] is True')
  if [ "$a" = "1:skipped 2:skipped 3:skipped deliver:done | nobody" ] && [ "$b" = "1:skipped 2:skipped 3:skipped deliver:in_progress | agent" ] \
    && [ "$c" = "$b" ] && [ "$d" = "$b" ] && [ "$e" = "$a" ] && [ "$k" = "$b" ]
  then ok "status: a check record is stale when the film's size or mtime_ns is not the one it kept, though the film is older than the record (and then the delivery is not done); a record without them goes by time"
  else bad "status: a check record and a film put back with an old time: $a | $b | $c | $d | $e | $k"; fi
  # gate ②: read from the section that names its page (the template's), whatever the dates; a section without the 页面
  # line is read by date, and the note says so (older than the page: not counted)
  OVH_PROJECTS="$t" vh new math s2 >/dev/null 2>&1; q=$(ls -d "$t"/*-s2)
  python3 - "$q" <<'PY'
import os, sys, time
p = sys.argv[1]
f = p + "/REVIEW.md"; s = open(f, encoding="utf-8").read()
s = s.replace('- 原话："……"', '- 原话："选 B"', 1).replace("- 定了：{…}　改了：{…}", "- 定了：B　改了：无", 1)
i = s.index("## 关卡 ② 分镜")
open(f, "w", encoding="utf-8").write(s[:i] + s[i:].replace("- 原话：\n", '- 原话："分镜可以"\n', 1).replace("- 定了：　改了：", "- 定了：通过　改了：无", 1))
os.makedirs(p + "/out/review", exist_ok=True)
for n in ("gate-2.json", "gate-2.html"): open(p + "/out/review/" + n, "w").write("{}")
os.utime(f, (time.time() - 100,) * 2)   # REVIEW.md older than the page
PY
  a=$(st "$q" "1:done 2:done 3:in_progress deliver:not_started | agent" 'd["stations"][1]["record"]["from"] == "page" and d["stations"][1]["note"] is None')
  python3 -c 'import os, sys, time; f = sys.argv[1] + "/REVIEW.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("- 页面：`out/review/gate-2.html`（{日期}）\n", "", 1)); os.utime(f, (time.time() - 100,) * 2)' "$q"
  b=$(st "$q" "1:done 2:waiting_person 3:not_started deliver:not_started | person" 'd["stations"][1]["record"]["from"] == "stop_older" and "not counted" in d["stations"][1]["note"]')
  python3 -c 'import os, sys, time; os.utime(sys.argv[1] + "/REVIEW.md", (time.time() + 100,) * 2)' "$q"
  c=$(st "$q" "1:done 2:done 3:in_progress deliver:not_started | agent" 'd["stations"][1]["record"]["from"] == "stop_by_date" and "by date" in d["stations"][1]["note"]')
  if [ "$a" = "1:done 2:done 3:in_progress deliver:not_started | agent" ] && [ "$b" = "1:done 2:waiting_person 3:not_started deliver:not_started | person" ] \
    && [ "$c" = "1:done 2:done 3:in_progress deliver:not_started | agent" ]
  then ok "status: gate ② read from the template's section, which names its page, whatever the dates; without that line, by date, and the note says so"
  else bad "status of gate ② by page and by date: $a | $b | $c"; fi
  # no REVIEW.md (a project from before the templates had one): no record, not "in progress"; machine-written records of
  # the wrong shape (a check record, a render's and a delivery's sidecar, a submission, activity lines) break nothing
  OVH_PROJECTS="$t" vh new math nr >/dev/null 2>&1; q=$(ls -d "$t"/*-nr); rm "$q/REVIEW.md"; stops_line "$q" "1, 2, 3"
  a=$(st "$q" "1:no_record 2:no_record 3:no_record deliver:no_record | unknown")
  mkdir -p "$q/out/check" "$q/out/review/feedback" "$q/.ovh" && : > "$q/out/x.mp4"
  printf '%s\n' '{"version": 1, "video": 5, "t": "x", "findings": "x", "counts": [1], "verdict": 3}' > "$q/out/check/bad.check.json"
  printf '%s\n' '{"version": 1, "video": "out/x.mp4", "t": 1, "findings": [1, {"severity": "fail", "message": 2}], "counts": {"fail": "x"}, "exit": true}' > "$q/out/check/x.check.json"
  printf '%s\n' '{"pixels": 5, "patches": 5, "frames": "x", "span": "y"}' > "$q/out/x.mp4.render.json"
  printf '%s\n' '{"output": 5, "master": [1]}' > "$q/out/x.mp4.deliver.json"
  printf '%s\n' '{"round": 5, "items": 5, "lang": 3}' > "$q/out/review/feedback/1-20261019-120000.json"
  printf '%s\n' '{"round": "1", "items": [{"target": 5}, {"target": "range:1-2", "status": "change", "text": 7, "label": 8, "t": "a", "t1": 2}]}' > "$q/out/review/feedback/1-20261019-120001.json"
  printf '%s\n' '{"v":1,"event":"note","run":"1-1","t":1,"outputs":5,"summary":5}' '{"v":1,"event":"end","run":"1-1","t":2,"duration":"x","exit":"y","cmd":4}' \
    '{"v":1,"event":"start","run":"2-2","t":3,"args":5,"cwd":5,"pid":"z"}' '{"v":true,"event":"x","t":1}' '{"v":1,"event":"progress","run":"2-2","t":true,"done":"x"}' \
    '{"v":1,"event":"feedback","t":4,"items":[1],"round":2}' > "$q/.ovh/activity.jsonl"
  b=""
  for c in status activity; do for d in "" --json; do
    e=$(vh "$c" "$q" ${d:+"$d"} 2>&1) || b="$b $c $d: exit $?"
    case "$e" in *Traceback*) b="$b $c $d: a traceback" ;; esac
  done; done
  [ "$a" = "1:no_record 2:no_record 3:no_record deliver:no_record | unknown" ] && [ -z "$b" ] \
    && ok "status: no REVIEW.md is no record (waiting on: unknown); records of the wrong shape break neither status nor activity" \
    || bad "status without REVIEW.md, or with bad records: $a |$b"
  vh status "$t/no-such" >/dev/null 2>&1; rc=$?; [ $rc = 2 ] && ok "status: no project exits 2" || bad "status of nothing exited $rc"
  next_step_checks "$t"
  python3 -c 'import sys; sys.path.insert(0, "tools"); import status as S; d = S.director_stops
sys.exit(0 if d("hook=own, stop=E1, stop=E3") == d("stop=E1,E3") == d("stop = e1，E3") == {"E1", "E3"} and not d("stop=E12") and not d("nostop=E3") else 1)' \
    && ok "status: every stop= on the Director line counts (stop=E1, stop=E3), E12 and nostop= do not" || bad "status: the Director line's stop= items"
  rm -rf "$t"
}

# bin/vh status's next step, stop by stop: who has it, what to do, the commands, what to read. Every section it sends an
# agent to is there, and the older fields stay as they were
next_step_checks() {
  local t=$1 p q a b c d e f
  # ns <project> <expression over n, c, r>…: prints what does not hold, and a crash too (these checks pass on empty output)
  cat > "$t/ns.py" <<'PY'
import json, subprocess, sys
vh, p = sys.argv[1:3]
try:
    n = json.loads(subprocess.run([*vh.split("|"), "status", p, "--json"], capture_output=True, text=True).stdout)["next_step"]
    env = {"n": n, "c": " | ".join(n["commands"]), "r": " | ".join(n["read"])}
    for k in sys.argv[3:]:
        if not eval(k, env):
            print(f"not {k}: {json.dumps(n, ensure_ascii=False)[:600]}")
except Exception as e:
    print(f"could not check {sys.argv[3:]} on {p}: {type(e).__name__}: {e}")
PY
  ns() { python3 "$t/ns.py" "$VH_BASH|$ROOT/bin/vh" "$@"; }
  a=$(ns "$t/no-such" 'True'); case "$a" in *"could not check"*) ok "status next: a check that crashes says so, so it fails" ;; *) bad "status next: a crash in the check passes: '$a'" ;; esac
  a=$(python3 - <<'PY'
import sys
sys.path.insert(0, "tools")
import know, status
bad = [t for t in status.READS if (know.show(t)[1] is None if "#" in t else know.show(t)[0] is None)]
print("; ".join(bad))
PY
)
  [ -z "$a" ] && ok "status: every section the next step sends an agent to is there for bin/vh know --show" || bad "status, sections to read that are not there: $a"
  # a new standard project: BRIEF's placeholders counted, the gate ① commands; the skeleton's own count; the page out is the person's
  OVH_PROJECTS="$t" vh new math ns >/dev/null 2>&1; p=$(ls -d "$t"/*-ns); stops_line "$p" "1, 2, 3"
  a=$(ns "$p" 'n["who"] == "agent"' 'n["unfilled"]["BRIEF.md"] > 10' '"BRIEF.md (" in n["do"] and "{…} left" in n["do"]' '"--init" in c and c.endswith(" 1") and c.startswith("bin/vh effort standard")' \
    '"video-types/01-math-science-explainer.md" in r and "playbook/01-pipeline.md#审阅页" in r and "playbook/12-ideation.md#7." in r and "各引擎的取帧命令" in r' \
    '"playbook/01-pipeline.md#每处交什么" in r and "playbook/01-pipeline.md#导演模式" in r' '"playbook/03-motion-design.md#4." in r')
  b=$(vh status "$p"); c=$(printf '%s\n' "$b" | grep -c '^next: agent — ')
  vh gate "$p" 1 --init >/dev/null 2>&1
  d=$(ns "$p" '"placeholders left" in n["do"]' '"--init" not in c and c.endswith(" 1")')
  python3 - "$p/out/review/gate-1.json" <<'PY'
import json, sys
f = sys.argv[1]
def fill(x):
    if isinstance(x, dict): return {k: fill(v) for k, v in x.items()}
    if isinstance(x, list): return [fill(v) for v in x]
    return "填好了" if isinstance(x, str) and x.startswith("{") else x
d = fill(json.load(open(f, encoding="utf-8"))); d.pop("assets", None); d["decisions"][0]["recommend"] = "A"
for o in d["decisions"][0]["options"]: o.pop("frame", None)   # a card's frame is a path: filled with words, a missing file
json.dump(d, open(f, "w", encoding="utf-8"), ensure_ascii=False)
PY
  e=$(ns "$p" '"send the page" in n["do"] and "--init" not in c')
  vh gate "$p" 1 --page >/dev/null 2>&1
  f=$(ns "$p" 'n["who"] == "person"' '"stop here" in n["do"]' 'n["commands"] == []')
  case "$b" in *"(with a #section: bin/vh know --show"*"without: the whole file)"*) ;; *) a="$a the read line does not say which entries know --show prints" ;; esac
  if [ -z "$a$d$e$f" ] && [ "$c" = 1 ]; then ok "status next: gate ① names BRIEF's placeholders, --init and what to read; a skeleton says how many are left; a filled one says send it; a page out is the person's"
  else bad "status next through gate ①: $a | ${c} next line(s) in: $b | $d | $e | $f"; fi
  # gate ① decided: gate ②'s files and commands; gate ② decided: no film, a draft to check, one that failed, one that passed
  python3 - "$p" <<'PY'
import sys
p = sys.argv[1]
f = p + "/REVIEW.md"; s = open(f, encoding="utf-8").read()
s = s.replace('- 原话："……"', '- 原话："选 A"', 1).replace("- 定了：{…}　改了：{…}", "- 定了：A　改了：无", 1)
open(f, "w", encoding="utf-8").write(s)
PY
  a=$(ns "$p" 'n["who"] == "agent"' '"STORYBOARD.md (" in n["do"]' '"bin/vh storyboard" in c and "bin/vh rhythm" in c and "2 --init" in c' '"playbook/01-pipeline.md#animatic" in r and "#长片" not in r')
  python3 -c 'import sys; f = sys.argv[1] + "/BRIEF.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("30 fps, exactly {N}s ({frames} frames)", "30 fps, exactly 600s (18000 frames)", 1))' "$p"
  a="$a$(ns "$p" '"playbook/01-pipeline.md#长片" in r and "playbook/09-narrative.md#5." in r')"
  python3 - "$p" <<'PY'
import sys
p = sys.argv[1]
f = p + "/REVIEW.md"; s = open(f, encoding="utf-8").read()
i = s.index("## 关卡 ② 分镜")
open(f, "w", encoding="utf-8").write(s[:i] + s[i:].replace("- 原话：\n", '- 原话："分镜可以"\n', 1).replace("- 定了：　改了：", "- 定了：通过　改了：无", 1))
PY
  b=$(ns "$p" '"render a draft" in n["do"]' '"bin/vh frames" not in c and "uv init" in c and "manim -ql -s" in c and "manim -ql scene.py" in c' '"各引擎的取帧命令" in r and "engines/README.md#Manim CE" in r')
  : > "$p/pyproject.toml"; b="$b$(ns "$p" '"uv init" not in c and "manim -ql -s" in c')"
  # the first picture sends an agent to the rest of playbook/02, audio QA when there is sound; a stop with no decision on record to
  # how a stop goes on record, not the whole of 人工关卡; a stylesheet in STYLE.md is no blank, a {…} in its text is; a section's
  # entry has a #, the others are read whole, and the human line says so
  b="$b$(ns "$p" '"确定性" in r and "静默失败" in r and "色彩标签" in r and "事实核查" in r and "已知的坑" in r' '"音频 QA" not in r')"
  : > "$p/audio/script.txt"; b="$b$(ns "$p" '"音频 QA" in r')"; rm -f "$p/audio/script.txt"
  a="$a$(python3 - "$p" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, "tools")
import status
p = Path(sys.argv[1]); f = p / "STYLE.md"; was = f.read_text(encoding="utf-8"); n = status.unfilled(p)["STYLE.md"]
f.write_text(was + "\n```css\n.bar { fill: #e33 }\n.x { color: red }\n```\nInline `{a}` and .y {fill: #111}, {\"a\": 1}, {}, ${HOME}, {none}.\n", encoding="utf-8")
m = status.unfilled(p)["STYLE.md"]
f.write_text(was + "\n- {what goes here}\n", encoding="utf-8")
k = status.unfilled(p)["STYLE.md"]
f.write_text(was, encoding="utf-8")
print("" if m == n and k == n + 1 else f"unfilled: {n}, with code and values {m}, with a blank {k}")
PY
)"
  mkdir -p "$p/out/check"; : > "$p/out/draft.mp4"
  c=$(ns "$p" '"check out/draft.mp4" in n["do"]' '"bin/vh check" in c and "bin/vh sheet" in c')
  printf '{"version": 1, "video": "out/draft.mp4", "t": %s, "verdict": "fail", "exit": 1, "counts": {"fail": 1}, "findings": [{"severity": "fail", "message": "the frame size is wrong"}]}\n' "$(($(date +%s) + 5))" > "$p/out/check/draft.check.json"
  d=$(ns "$p" '"the frame size is wrong" in n["do"]' '"bin/vh check" in c')
  printf '{"version": 1, "video": "out/draft.mp4", "t": %s, "verdict": "pass", "exit": 0, "counts": {"fail": 0}, "findings": []}\n' "$(($(date +%s) + 5))" > "$p/out/check/draft.check.json"
  e=$(ns "$p" '"fresh reviewer" in n["do"]' '"3 --init" in c' '"templates/TASTE_CHECKLIST.md#打分层" in r')
  if [ -z "$a$b$c$d$e" ]; then ok "status next: gate ② names its files and commands; gate ③ goes from no film, to a draft to check, one that failed (and what failed), one that passed and goes to a reviewer"
  else bad "status next through gates ② and ③: $a | $b | $c | $d | $e"; fi
  # quick's path: no film, a draft, a final; a Director's checkpoint; a long film; a pause
  OVH_PROJECTS="$t" vh new math nq --effort quick >/dev/null 2>&1; q=$(ls -d "$t"/*-nq)
  a=$(ns "$q" 'n["who"] == "agent"' '"BRIEF.md (" in n["do"] and "short storyboard table" in n["do"]' '"manim" in c and c.startswith("bin/vh effort quick")' 'r.startswith("playbook/quick.md")' '"video-types/01-math-science-explainer.md#工作流" in r' '"#导演模式" not in r' '"playbook/03-motion-design.md#4." in r')
  mkdir -p "$q/out/check"; : > "$q/out/draft.mp4"
  b=$(ns "$q" '"check out/draft.mp4" in n["do"]')
  printf '{"version": 1, "video": "out/draft.mp4", "t": %s, "verdict": "pass", "exit": 0, "counts": {"fail": 0}, "findings": []}\n' "$(($(date +%s) + 5))" > "$q/out/check/draft.check.json"
  c=$(ns "$q" '"high quality" in n["do"]' '"-qh" in c and "bin/vh check" in c')
  sleep 1; : > "$q/out/final.mp4"
  d=$(ns "$q" '"check out/final.mp4" in n["do"]')
  printf '{"version": 1, "video": "out/final.mp4", "t": %s, "verdict": "pass", "exit": 0, "counts": {"fail": 0}, "findings": []}\n' "$(($(date +%s) + 5))" > "$q/out/check/final.check.json"
  e=$(ns "$q" 'n["who"] == "nobody"' '"LESSONS.md" in n["do"]')
  if [ -z "$a$b$c$d$e" ]; then ok "status next: quick's path, from no film and BRIEF to fill, a draft to check, the final to render, to delivered"
  else bad "status next on quick's path: $a | $b | $c | $d | $e"; fi
  # the commands work on the engine at hand: type 09 gets HyperFrames at the first picture, not at gate ①; the BRIEF's Engine line
  # comes before the type's own, either way
  hf_standin "$t/sbn"
  OVH_PROJECTS="$t" vh new edit ne >/dev/null 2>&1; d=$(ls -d "$t"/*-ne)
  a=$(ns "$d" '"hf-init" not in c and "1 --init" in c')
  OVH_PROJECTS="$t" vh new edit neq --effort quick >/dev/null 2>&1; e=$(ls -d "$t"/*-neq)
  a="$a$(ns "$e" '"hf-init" in c and c.endswith("--output out/draft.mp4)") and c.index("hf-init") < c.index("hyperframes render")' '[x for x in n["commands"] if not x.startswith("bin/vh effort")][0].endswith(" portrait")' '"engines/editing.md" in r')"
  PATH="$t/sbn:$PATH" vh hf-init "$e" portrait >/dev/null 2>&1
  a="$a$(ns "$e" '"hf-init" not in c and "hyperframes render" in c')"
  OVH_PROJECTS="$t" vh new math nb >/dev/null 2>&1; e=$(ls -d "$t"/*-nb); python3 -c 'import sys; f = sys.argv[1] + "/BRIEF.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("- Engine: Manim CE", "- Engine: HyperFrames", 1))' "$e"
  a="$a$(ns "$e" 'n["commands"][-1].startswith("bin/vh hf-init ") and c.endswith(" landscape")' '"1 --init" in c')"   # at gate ①, after its own work (the cards need no engine)
  mkdir -p "$t/badnpx"; printf '#!/bin/sh\nexit 1\n' > "$t/badnpx/npx"; chmod +x "$t/badnpx/npx"
  PATH="$t/badnpx:$PATH" OVH_PROJECTS="$t" vh new short nh >/dev/null 2>&1; e=$(ls -d "$t"/*-nh)
  a="$a$(ns "$e" '"hf-init" in c')"
  python3 -c 'import sys; f = sys.argv[1] + "/BRIEF.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("- Engine: HyperFrames", "- Engine: Manim CE", 1))' "$e"
  a="$a$(ns "$e" '"hf-init" not in c and "1 --init" in c')"
  OVH_PROJECTS="$t" vh new math nrq --effort quick >/dev/null 2>&1; e=$(ls -d "$t"/*-nrq); python3 -c 'import sys; f = sys.argv[1] + "/BRIEF.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("- Engine: Manim CE", "- Engine: Remotion", 1))' "$e"
  a="$a$(ns "$e" '"manim" not in c and [x for x in n["commands"] if not x.startswith("bin/vh effort")] == []')"   # quick math, Remotion: no Manim command (it was "== []" on another film, which never was this one)
  [ -z "$a" ] && ok "status next: type 09 gets hf-init at the first picture, not at gate ①; a HyperFrames film not set up gets it at gate ①, after that stop's own work; the BRIEF's Engine line comes before the type's own" || bad "status next, the engine at hand: $a"
  # Manim: its pieces of a scene are no film; 480p15 and 720p30 are drafts, and next says to render at high quality; 1080p30 and
  # a vertical 1920p30 are the final. A record of a passing film (rec): the same film, by its path
  rec() { printf '{"version": 1, "video": "%s", "t": %s, "verdict": "pass", "exit": 0, "counts": {"fail": 0}, "findings": []}\n' "$2" "$(($(date +%s) + 5))" > "$1/out/check/$3.check.json"; }
  OVH_PROJECTS="$t" vh new math nm --effort quick >/dev/null 2>&1; d=$(ls -d "$t"/*-nm); e="$d/media/videos/scene"
  mkdir -p "$e/480p15/partial_movie_files/X" "$e/720p30" "$e/1080p30" "$e/1920p30" "$d/media/deep/er/than/three"
  : > "$e/480p15/X.mp4"; touch -t 202601010000 "$e/480p15/X.mp4"; : > "$e/480p15/partial_movie_files/X/00000.mp4"; : > "$d/media/deep/er/than/three/x.mp4"
  a=$(ns "$d" '"check media/videos/scene/480p15/X.mp4" in n["do"]' '"partial_movie_files" not in c')
  b=$(vh check "$d" 2>&1 >/dev/null | head -1); case "$b" in *"media/videos/scene/480p15/X.mp4, the newest film"*) ;; *) a="$a | check took: $b" ;; esac
  c=$(vh status "$d" --json | python3 -c 'import json, sys; print(" ".join(r["path"] for r in json.load(sys.stdin)["renders"]))'); [ "$c" = media/videos/scene/480p15/X.mp4 ] || a="$a | status lists: $c"
  rec "$d" media/videos/scene/480p15/X.mp4 m480
  a="$a$(ns "$d" '"Manim" in n["do"] and "-qh" in n["do"]' '"-qh" in c and "bin/vh check" in c and "out/final.mp4" not in c and "deliver" not in c')"
  : > "$e/720p30/X.mp4"; touch -t 202601010001 "$e/720p30/X.mp4"; rec "$d" media/videos/scene/720p30/X.mp4 m720
  a="$a$(ns "$d" '"Manim" in n["do"] and "-qh" in c')"
  : > "$e/1080p30/X.mp4"; touch -t 202601010002 "$e/1080p30/X.mp4"
  a="$a$(ns "$d" '"check media/videos/scene/1080p30/X.mp4" in n["do"]')"
  rec "$d" media/videos/scene/1080p30/X.mp4 m1080
  a="$a$(ns "$d" 'n["who"] == "nobody"')"
  rm -f "$d/out/check/m1080.check.json" "$e/1080p30/X.mp4"; : > "$e/1920p30/X.mp4"; touch -t 202601010002 "$e/1920p30/X.mp4"; rec "$d" media/videos/scene/1920p30/X.mp4 m1920
  a="$a$(ns "$d" 'n["who"] == "nobody"')"
  OVH_PROJECTS="$t" vh new math nv --effort quick >/dev/null 2>&1; e=$(ls -d "$t"/*-nv); python3 -c 'import sys; f = sys.argv[1] + "/BRIEF.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("- Output: 1920x1080,", "- Output: 1080x1920,", 1))' "$e"
  a="$a$(ns "$e" '"manim -ql -r 540,960 scene.py" in c' '"-qh" not in c')"
  mkdir -p "$e/media/videos/scene/960p15"; : > "$e/media/videos/scene/960p15/X.mp4"; rec "$e" media/videos/scene/960p15/X.mp4 m960
  a="$a$(ns "$e" '"Manim" in n["do"] and "-r 1080,1920" in n["do"]' '"manim -r 1080,1920 --fps 30 scene.py" in c')"
  [ -z "$a" ] && ok "status next and check: Manim's pieces of a scene are no film, its 480p15 and 720p30 are drafts (render with -qh), 1080p30 and a vertical 1920p30 are the final; status and check look as deep" \
    || bad "status next on Manim's renders: $a"
  # a film a failed patch left is not the film, nor the final; a chapter's preview does not win over a final, and is said
  OVH_PROJECTS="$t" vh new math nf --effort quick >/dev/null 2>&1; d=$(ls -d "$t"/*-nf); mkdir -p "$d/out/chapters" "$d/out/check"
  : > "$d/out/final.failed.mp4"; rec "$d" out/final.failed.mp4 ff
  a=$(ns "$d" 'n["who"] == "agent" and "out/final.failed" not in n["do"]' '"-ql" in c'); b=$(vh check "$d" 2>&1 >/dev/null); rc=$?
  case "$rc:$b" in 2:*"no film yet"*) ;; *) a="$a | check with only a failed patch ($rc): $b" ;; esac
  : > "$d/out/final.mp4"; touch -t 202601010000 "$d/out/final.mp4"; : > "$d/out/final.failed-2.mp4"
  b=$(vh check "$d" 2>&1 >/dev/null | head -1); case "$b" in *"out/final.mp4, the newest film"*) ;; *) a="$a | check with a failed patch: $b" ;; esac
  a="$a$(ns "$d" '"check out/final.mp4" in n["do"]')"
  : > "$d/out/chapters/ch03.mp4"; rm -f "$d/out/final.failed.mp4" "$d/out/final.failed-2.mp4" "$d/out/check/ff.check.json"
  b=$(vh check "$d" 2>&1 >/dev/null | head -1); case "$b" in *"out/final.mp4, the final in "*"also here: out/chapters/ch03.mp4"*) ;; *) a="$a | check with a chapter's preview: $b" ;; esac
  a="$a$(ns "$d" '"check out/final.mp4 (also here: out/chapters/ch03.mp4)" in n["do"]')"
  rm -f "$d/out/final.mp4"; : > "$d/out/draft.mp4"; touch -t 202601010000 "$d/out/draft.mp4"
  b=$(vh check "$d" 2>&1 >/dev/null | head -1); case "$b" in *"out/chapters/ch03.mp4, the newest film"*) ;; *) a="$a | check with no final: $b" ;; esac
  [ -z "$a" ] && ok "status next and check: a film a failed patch left is neither the film nor the final; a chapter's preview does not win over out/final*, and is said; with no final the newest stands" \
    || bad "status next, a failed patch and a chapter's preview: $a"
  python3 -c 'import sys; f = sys.argv[1] + "/BRIEF.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("- Director: default", "- Director: stop=E3", 1))' "$p"
  a=$(ns "$p" '"E3" in n["do"] and "director mode" in n["do"]' '"E3 --init" in c' '"playbook/01-pipeline.md#导演模式" in r')
  printf '\n## 暂停 · 2026-10-19\n- 原话："先停一下"\n' >> "$p/REVIEW.md"
  b=$(ns "$p" 'n["who"] == "person"' '"paused" in n["do"]')
  [ -z "$a$b" ] && ok "status next: a checkpoint the Director line adds, and a pause, which is the person's" || bad "status next, a checkpoint and a pause: $a | $b"
  # what the Director line keeps for the person (x=own), on both efforts: its stop joins, it is said first and the section to read
  # is named until it is on record (its stop done, or its row in DECISIONS.md decided)
  dirline() { python3 -c 'import sys; f = sys.argv[1] + "/BRIEF.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("- Director: default", "- Director: " + sys.argv[2], 1))' "$1" "$2"; }
  OVH_PROJECTS="$t" vh new math ns2 >/dev/null 2>&1; d=$(ls -d "$t"/*-ns2); dirline "$d" "voice=own, hook=own, packaging=own, rest=delegate"; stops_line "$d" "1, 2, 3"
  a=$(st "$d" "1:in_progress E1:not_started 2:not_started 3:not_started deliver:not_started | agent")
  b=$(ns "$d" 'n["do"].startswith("the Director line keeps voice (at 检查点 E1 脚本), hook (at 关卡 ① 立意和大纲), packaging (at 关卡 ③ 初版)")' '"concept cards that really differ" in n["do"]' 'r.startswith("playbook/01-pipeline.md#导演模式")')
  python3 - "$d" <<'PY'
import sys
p = sys.argv[1]
f = p + "/REVIEW.md"; s = open(f, encoding="utf-8").read()
open(f, "w", encoding="utf-8").write(s.replace('- 原话："……"', '- 原话："选 A"', 1).replace("- 定了：{…}　改了：{…}", "- 定了：A　改了：无", 1))
PY
  c=$(st "$d" "1:done E1:in_progress 2:not_started 3:not_started deliver:not_started | agent")
  e=$(ns "$d" 'n["do"].startswith("the Director line keeps voice (at 检查点 E1 脚本), packaging (at 关卡 ③ 初版)")' '"prepare 检查点 E1 脚本 for voice" in n["do"]' '"E1 --init" in c' '"#导演模式" in r')
  python3 -c 'import sys; f = sys.argv[1] + "/DECISIONS.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("| voice 配音 | | |", "| voice 配音 | own | 已定：Charon |", 1))' "$d"
  f=$(st "$d" "1:done 2:in_progress 3:not_started deliver:not_started | agent")
  f="$f$(ns "$d" 'n["do"].startswith("the Director line keeps packaging (at 关卡 ③ 初版)")' '"storyboard" in c')"
  if [ "$a" = "1:in_progress E1:not_started 2:not_started 3:not_started deliver:not_started | agent" ] && [ -z "$b$e" ] && [ "$c" = "1:done E1:in_progress 2:not_started 3:not_started deliver:not_started | agent" ] \
    && [ "$f" = "1:done 2:in_progress 3:not_started deliver:not_started | agent" ]
  then ok "status next, standard: what the Director line keeps (x=own) adds its stop, comes first in what to do and names the section, until its stop is done or its row in DECISIONS.md is decided"
  else bad "status next, Director x=own on a standard project: $a | $b | $c | $e | $f"; fi
  OVH_PROJECTS="$t" vh new math nq2 --effort quick >/dev/null 2>&1; d=$(ls -d "$t"/*-nq2); dirline "$d" "voice=own"
  a=$(st "$d" "1:skipped E1:in_progress 2:skipped 3:skipped deliver:not_started | agent")
  b=$(ns "$d" 'n["do"].startswith("the Director line keeps voice")' '"E1 --init" in c' 'r.startswith("playbook/01-pipeline.md#导演模式")')
  mkdir -p "$d/out/review"; cp tools/fixtures/review/zh/out/review/gate-1.json "$d/out/review/gate-E1.json"; : > "$d/SCRIPT.md"; vh gate "$d" E1 --page >/dev/null 2>&1
  c=$(ns "$d" 'n["who"] == "person"' '"Director line" not in n["do"]')
  printf '\n## 检查点 E1 脚本\n- 页面：`out/review/gate-E1.html`\n- 原话："用第二个"\n- 定了：第二个声音\n' >> "$d/REVIEW.md"
  e=$(st "$d" "1:skipped E1:done 2:skipped 3:skipped deliver:in_progress | agent")
  e="$e$(ns "$d" '"Director line" not in n["do"]' '"#导演模式" not in r')"
  OVH_PROJECTS="$t" vh new math nq3 --effort quick >/dev/null 2>&1; d=$(ls -d "$t"/*-nq3); dirline "$d" "hook=own"
  f=$(st "$d" "1:in_progress 2:skipped 3:skipped deliver:not_started | agent")
  f="$f$(ns "$d" '"options for hook" in n["do"] and "concept cards" not in n["do"]' 'r.startswith("playbook/01-pipeline.md#导演模式") and "playbook/quick.md" in r')"
  if [ "$a" = "1:skipped E1:in_progress 2:skipped 3:skipped deliver:not_started | agent" ] && [ -z "$b$c" ] && [ "$e" = "1:skipped E1:done 2:skipped 3:skipped deliver:in_progress | agent" ] && [ "$f" = "1:in_progress 2:skipped 3:skipped deliver:not_started | agent" ]
  then ok "status next, quick: a thing the person keeps is a stop even so (no gate of its own is added but its), said first; once on record the film goes on; gate ① then asks only for what they kept"
  else bad "status next, Director x=own on a quick project: $a | $b | $c | $e | $f"; fi
  python3 -c 'import re, sys; sys.path.insert(0, "tools"); import status as S; d = S.director_own
named = set(re.findall(r"`(\w+)`", next(x for x in open("playbook/01-pipeline.md", encoding="utf-8") if x.startswith("- **能点名的事**")).split("。")[0]))
sys.exit(0 if d("hook=own, stop=E1, rest=delegate") == {"hook": "1"} and d("Voice = OWN，script=own") == {"voice": "E1", "script": "E1"} and d("default") == {} and d("hook=review") == {} and d("nope=own") == {"nope": None} \
  and set(d("hook=review, rest=own")) == set(S.OWN_STOP) - {"hook"} and set(S.OWN_STOP.values()) <= set(S.ORDER) and named == set(S.OWN_STOP) else 1)' \
    && ok "status: the Director line's x=own items, a word it does not name without a stop, and rest=own; what playbook/01 lets a person name each has a stop" || bad "status: the Director line's x=own items"
  # quick skips the gates, not a stop the person asked for; a link to a film that is gone breaks nothing
  OVH_PROJECTS="$t" vh new math nd --effort quick >/dev/null 2>&1; d=$(ls -d "$t"/*-nd)
  python3 -c 'import sys; f = sys.argv[1] + "/BRIEF.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("- Director: default", "- Director: stop=E3", 1))' "$d"
  a=$(st "$d" "1:skipped 2:skipped E3:in_progress 3:skipped deliver:not_started | agent")
  b=$(ns "$d" '"E3" in n["do"]' '"E3 --init" in c')
  ln -s "$t/gone.mp4" "$d/out/gone.mp4"
  c=$(ns "$d" '"E3" in n["do"]')
  [ "$a" = "1:skipped 2:skipped E3:in_progress 3:skipped deliver:not_started | agent" ] && [ -z "$b$c" ] && ok "status: in a quick project the Director's stop is a stop, and next says so; a link to a film that is gone breaks nothing" \
    || bad "status, a quick project's Director stop: $a | $b | $c"
  # the older fields stay what they were: next is still a sentence
  a=$(vh status "$q" --json | python3 -c 'import json, sys; d = json.load(sys.stdin); print(isinstance(d["next"], str), isinstance(d["next_step"], dict), d["waiting_on"])')
  [ "$a" = "True True nobody" ] && ok "status: next stays one sentence, the object is next_step" || bad "status: next and next_step: $a"
}
