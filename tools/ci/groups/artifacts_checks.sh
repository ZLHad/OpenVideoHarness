# shellcheck shell=bash

artifacts_checks() {   # bin/vh artifacts (tools/artifacts.py, tools/artifacts.json): the schemas of tools/schemas/ and their small
  # validator (tools/schemalite.py) against the real jsonschema; captions and their timeline; the table against the commands,
  # the schemas and tools/clean.py; spec; list on a new project and on records written by hand as the tools write them
  local a
  if a=$(python3 "$ROOT/tools/ci/py/artifacts_checks/schemalite_fixtures.py" </dev/null); then ok "tools/schemalite.py: $a, each good one fits and each bad one does not; every schema uses only the keywords it reads"
  else bad "tools/schemalite.py on tools/schemas/fixtures: $a"; fi
  if command -v uv >/dev/null 2>&1; then
    if a=$(uv run -q --no-project --with "jsonschema==4.25.1" python "$ROOT/tools/ci/py/artifacts_checks/schemas_vs_jsonschema.py" 2>&1 </dev/null); then ok "tools/schemas: each a valid JSON Schema; the real jsonschema and tools/schemalite.py agree on the fixtures and on each keyword against values of every kind ($a cases)"
    else bad "tools/schemas against the real jsonschema: $(printf '%s' "$a" | tail -c 800)"; fi
  else skip "tools/schemas against the real jsonschema" "no uv"; fi
  # captions against the timeline they were timed from (tools/audio/capstate.py): what bin/vh captions records, what bin/vh
  # artifacts list and bin/vh check say once the timeline changes, and of a record from before there was one
  local t p q q2 rc rc2 rc3 b c d
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); p="$t/cap"; mkdir -p "$p/audio" "$p/out"; printf '# BRIEF\n' > "$p/BRIEF.md"
  printf '%s' '{"provider": "test", "lang": "zh", "duration": 4, "segments": [{"id": "a1", "start": 0, "end": 2, "text": "第一句话在这里", "zh": "第一句话在这里"}, {"id": "a2", "start": 2.1, "end": 4, "text": "第二句话也在", "zh": "第二句话也在"}]}' > "$p/audio/timeline.zh.json"
  q="$ROOT/tools/ci/py/artifacts_checks/caption_states.py"
  a=$(vh captions "$p" zh 2>&1); rc=$?
  b=$(vh artifacts list "$p" --json 2>/dev/null | python3 "$q")
  if [ $rc = 0 ] && [ "$b" = fresh ] && python3 "$ROOT/tools/ci/py/artifacts_checks/captions_args_record.py" "$p" </dev/null
  then ok "captions: audio/captions.args.json records the timeline and its sha256, captions.json keeps its shape, and bin/vh artifacts list has them up to date"
  else bad "captions and their record (exit $rc, $b): $(printf '%s' "$a" | tail -c 300)"; fi
  printf ' ' >> "$p/audio/timeline.zh.json"
  a=$(vh artifacts list "$p" 2>&1); b=$(vh artifacts list "$p" --json 2>/dev/null | python3 "$q")
  case "$b:$a" in stale:*"audio/captions.json: out of date: audio/timeline.zh.json changed since"*) ok "bin/vh artifacts list: captions older than their timeline are out of date, with why" ;;
    *) bad "bin/vh artifacts list on captions older than their timeline ($b): $(printf '%s' "$a" | tail -c 400)" ;; esac
  if [ "$(id -u)" != 0 ]; then
    chmod 000 "$p/audio/timeline.zh.json"
    a=$(vh artifacts list "$p" 2>&1); rc=$?; b=$(vh artifacts list "$p" --json 2>/dev/null | python3 "$q")
    chmod 644 "$p/audio/timeline.zh.json"
    if [ $rc = 0 ] && [ "$b" = not_checked ] && ! printf '%s' "$a" | grep -q Traceback; then ok "bin/vh artifacts list: a timeline that cannot be read leaves the captions not checked, and no traceback"
    else bad "bin/vh artifacts list on an unreadable timeline (exit $rc, $b): $(printf '%s' "$a" | tail -c 300)"; fi
  fi
  if command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null; then
    ffmpeg -nostdin -v error -f lavfi -i "testsrc2=s=320x180:r=30:d=1" -c:v libx264 -pix_fmt yuv420p "$p/out/film.mp4"
    a=$(vh check "$p/out/film.mp4" 2>&1)
    q2="$ROOT/tools/ci/py/artifacts_checks/check_captions_finding.py"
    b=$(python3 "$q2" "$p")
    vh captions "$p" zh >/dev/null 2>&1; vh check "$p/out/film.mp4" >/dev/null 2>&1
    c=$(python3 "$q2" "$p")
    printf '{"cards": false, "zh_max": 16}\n' > "$p/audio/captions.args.json"
    vh check "$p/out/film.mp4" >/dev/null 2>&1
    d=$(python3 "$q2" "$p")
    if [ "$b" = "1 warn True []" ] && [ "$c" = "0   []" ] && [ "$d" = "0   ['captions']" ] && case "$a" in *"captions: audio/timeline.zh.json changed since"*) true ;; *) false ;; esac
    then ok "bin/vh check: captions older than their timeline are a warning with its way out (check.captions), gone once made again; a record from before there was one is a check skipped"
    else bad "bin/vh check on captions older than their timeline: [$b] [$c] [$d] $(printf '%s' "$a" | tail -c 400)"; fi
  else skip "bin/vh check on captions older than their timeline" "no ffmpeg"; fi
  rm -f "$p/audio/captions.args.json"
  b=$(vh artifacts list "$p" --json 2>/dev/null | python3 "$q")
  [ "$b" = not_checked ] && ok "bin/vh artifacts list: captions with no record of their timeline are not checked" || bad "bin/vh artifacts list on captions with no record: $b"
  # the table (tools/artifacts.json): its own rules, against tools/commands.json, tools/schemas/ and what tools/clean.py does
  # on a tree of made-up files, so a new kind of file cannot be added silently. And that the check catches each of these
  if a=$(vh artifacts check 2>&1); then ok "$a"; else bad "bin/vh artifacts check: $(printf '%s' "$a" | tail -c 1200)"; fi
  if a=$(python3 "$ROOT/tools/ci/py/artifacts_checks/artifacts_check_catches.py" </dev/null); then ok "bin/vh artifacts check catches a writer that is no command, a schema no entry names or that is not there, a clean that tools/clean.py does not do, a write no entry matches or whose entry does not list it, a writer that is changed or dropped or that no writes line names, a stale with no rule; tools/schemalite.py refuses a list-form items"
  else bad "bin/vh artifacts check on broken tables: $a"; fi
  # spec: the table, by stage; --json with every field. A usage error is 2
  a=$(vh artifacts spec); b=$(vh artifacts spec --stage 4 --json 2>/dev/null); c=$(vh artifacts spec --stage 不是阶段 2>&1); rc=$?
  d=$(vh artifacts list 2>&1); rc2=$?; vh artifacts list "$t/no-such-project" >/dev/null 2>&1; rc3=$?
  if [ "$rc:$rc2:$rc3" = 2:2:2 ] && case "$a" in *"BRIEF.md"*"audio/timeline.<lang>.json"*"kinds of file"*) true ;; *) false ;; esac && python3 -c '
import json, sys
d = json.loads(sys.argv[1])
ok = d["version"] == 1 and d["stage"] == "4" and d["artifacts"] and all("4" in e["stages"] for e in d["artifacts"]) and any(e["id"] == "timeline" and e["also"] == ["audio/timeline.json"] and "wins" in e["note"] for e in d["artifacts"])
sys.exit(0 if ok else 1)' "$b"
  then ok "bin/vh artifacts spec: the table by stage, --json with every field (the timeline says which name wins); an unknown stage, list with no project or a project that is not there: exit 2"
  else bad "bin/vh artifacts spec and usage errors ($rc, $rc2, $rc3): $(printf '%s' "$c $d" | tail -c 300)"; fi
  # list on a new project, read-only: every file there the same bytes after it, and no line in the activity log
  p=$(vh new math art --dir "$t" 2>&1 | sed -n 's/.*created //p' | head -1); p="$t/$(basename "$p")"
  # its rate as a BRIEF from before bin/vh new filled it (a cut's, type 09, still keeps it): the blank tools rely on, said here and required once gate ① is reached
  python3 -c 'import sys; f = sys.argv[1] + "/BRIEF.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("- Output: 1920x1080, 30 fps,", "- Output: 1920x1080, {fps} fps,", 1))' "$p"
  q="$ROOT/tools/ci/py/artifacts_checks/tree_hashes.py"
  b=$(python3 "$q" "$p"); a=$(vh artifacts list "$p" 2>&1); rc=$?; c=$(python3 "$q" "$p")
  d=$(vh artifacts list "$p" --json 2>/dev/null)
  if [ $rc = 0 ] && [ -n "$b" ] && [ "$b" = "$c" ] && case "$a" in *"holds "*" kinds"*"BRIEF.md"*"blanks tools rely on:"*"BRIEF.md Output"*) true ;; *) false ;; esac && python3 -c '
import json, sys
d = json.loads(sys.argv[1])
ids = {x["id"]: x for x in d["artifacts"]}
ok = d["version"] == 1 and d["reached"] == {"new": True, "gate-1": False, "gate-2": False, "gate-3": False, "narration": False, "delivery": False} and not d["missing"]
ok = ok and {"brief", "review-doc", "lessons-doc", "activity-log"} <= set(ids) and ids["brief"]["files"][0]["placeholders"] > 0 and ids["activity-log"]["files"][0]["version"] == 1 and ids["activity-log"]["files"][0]["schema"]["ok"]
ok = ok and [b["key"] for b in d["blanks"]] == ["Output"] and not d["blanks"][0]["required"] and d["counts"]["missing"] == 0
sys.exit(0 if ok else 1)' "$d"
  then ok "bin/vh artifacts list on a new project: only reads (the same bytes after it, nothing in the log), required by new is there, nothing else by now, the BRIEF's blank tools rely on said and not yet required"
  else bad "bin/vh artifacts list on a new project (exit $rc): $(printf '%s' "$a" | tail -c 500)"; fi
  # --strict: exit 1 on what is missing, invalid or out of date; a folder with no BRIEF.md but files of a project is listed, one with none is a usage error
  vh artifacts list "$p" --strict >/dev/null 2>&1; rc=$?
  mkdir -p "$t/nobrief/audio" "$t/empty"; : > "$t/nobrief/audio/x.wav"
  a=$(vh artifacts list "$t/nobrief" 2>&1); rc2=$?; vh artifacts list "$t/nobrief" --strict >/dev/null 2>&1; rc3=$?
  b=$(vh artifacts list "$t/nobrief" --json 2>/dev/null | python3 -c 'import json, sys; d = json.load(sys.stdin); print([m["id"] for m in d["missing"]], d["counts"]["found"])')
  vh artifacts list "$t/empty" >/dev/null 2>&1; rc4=$?
  if [ "$rc:$rc2:$rc3:$rc4" = 0:0:1:2 ] && [ "$b" = "['brief'] 1" ] && case "$a" in *"BRIEF.md"*"required by new"*) true ;; *) false ;; esac
  then ok "bin/vh artifacts list --strict: exit 0 on a new project, 1 on what is missing; a folder with no BRIEF.md and files of a project lists the BRIEF as missing, one with none is exit 2"
  else bad "bin/vh artifacts list --strict and a folder with no BRIEF.md ($rc:$rc2:$rc3:$rc4, $b): $(printf '%s' "$a" | tail -c 300)"; fi
  # what is required by now, the schema's result and each kind of out of date, on records written by hand as the tools write them
  if a=$(python3 "$ROOT/tools/ci/py/artifacts_checks/artifacts_list_states.py" "$p" </dev/null); then ok "bin/vh artifacts list: what each gate and the narration require by now, a gate JSON of the wrong shape, the BRIEF's blank once it is required; each kind of record up to date, out of date with why, and not checked; --stage"
  else bad "bin/vh artifacts list on made-up records: $(printf '%s' "$a" | tail -c 1500)"; fi
  rm -rf "$t"
}
