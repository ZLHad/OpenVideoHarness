# shellcheck shell=bash

resolved_checks() {   # bin/vh timeline --resolved: an edit list (its build's record, and resolved in memory with none), shots.json, a page's own shots
  # from a render's record, parts missing, a template's example; the frames against the rule; nothing written, nothing logged; timeline's
  # own arguments as they were
  local t p a b rc c
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); t=$(cd "$t" && pwd -P)
  # an edit list, with narration, captions and beats
  p="$t/e"; mkdir -p "$p/audio"; printf '# BRIEF\n- Effort: quick\n' > "$p/BRIEF.md"
  cat > "$p/edit.json" <<'EOF'
{"v": 1, "fps": 30, "size": [320, 180], "refs": {"timeline": "audio/timeline.zh.json"}, "sources": {"black": {"color": "#000000"}, "white": {"color": "#ffffff"}},
 "tracks": [{"id": "V1", "entries": [{"id": "S01", "src": "black", "end": "@l1>", "segment": "一", "reads": "黑"}, {"id": "S02", "src": "white", "dur": 1.5}, {"id": "S03", "src": null, "dur": 0.5, "unsure": "还没画"}]}],
 "chapters": [{"t": 0, "title": "开头"}, {"t": "@|S02", "title": "后面"}]}
EOF
  printf '%s' '{"provider": "test", "lang": "zh", "duration": 3.1, "segments": [{"id": "l1", "start": 0, "end": 1.0333, "text": "第一句", "words": [{"w": "第一", "start": 0, "end": 0.5}, {"w": "句", "start": 0.5, "end": 1.0}]}, {"id": "l2", "start": 1.5, "end": 2.9, "text": "第二句"}]}' > "$p/audio/timeline.zh.json"
  printf '%s' '[{"id": "c1", "start": 0, "end": 1.0333, "zh": ["第一句"], "words": []}, {"id": "c2", "start": 1.5, "end": 2.9, "zh": ["第二句"], "en": ["two"]}]' > "$p/audio/captions.json"
  printf '%s' '{"bpm": 120, "offset": 0, "beats": [0, 0.5, 1.0, 1.5, 2.0], "downbeats": [0, 2.0], "duration": 3}' > "$p/audio/song.beats.json"
  find "$p" -type f | sort > "$t/before"
  a=$(vh timeline "$p" --resolved --json 2>&1); rc=$?
  find "$p" -type f | sort > "$t/after"
  vh edit build "$p" >/dev/null 2>&1
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["note"] = "from the record"; d["entries"][0]["label"] = "from the record"; json.dump(d, open(f, "w"))' "$p/out/edit.resolved.json"
  b=$(vh timeline "$p" --resolved --json --words 2>&1); c=$?
  if [ $rc = 0 ] && [ $c = 0 ] && cmp -s "$t/before" "$t/after" && python3 "$ROOT/tools/ci/py/resolved_checks/resolved_edit_list.py" "$a" "$b" "$p" </dev/null
  then ok "timeline --resolved on an edit list: shots, narration, captions and beats in seconds and frames, with each source's sha256; it takes bin/vh edit build's record while that is of this edit.json, the same code in memory with none; it writes nothing"
  else bad "timeline --resolved on an edit list (exit $rc, $c): $(printf '%s' "$a" | tail -c 500)"; fi
  # the shots inside an edit list's entries, as the film's render kept them (<entry>.<shot>, film seconds): each entry carries its own,
  # cut to it; a render of another edit.json gives none, and says so
  mkdir -p "$p/out"; printf 'x' > "$p/out/final.mp4"
  python3 "$ROOT/tools/ci/py/resolved_checks/render_record_written.py" "$p" </dev/null
  a=$(vh timeline "$p" --resolved --json 2>&1); rc=$?
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["edit"]["sha256"] = "0" * 64; json.dump(d, open(f, "w"))' "$p/out/final.mp4.render.json"
  b=$(vh timeline "$p" --resolved --json 2>&1); c=$?
  rm -f "$p/out/final.mp4" "$p/out/final.mp4.render.json"
  if [ "$rc:$c" = 0:0 ] && python3 "$ROOT/tools/ci/py/resolved_checks/resolved_entry_shots.py" "$a" "$b" </dev/null
  then ok "timeline --resolved on an edit list: each entry carries the shots inside it as its film's render kept them, cut to the entry; a render of another edit.json gives none, said"
  else bad "timeline --resolved, the shots inside an edit list's entries (exit $rc, $c): $(printf '%s' "$a" | tail -c 600)"; fi
  # a record of another edit.json is not taken; one that does not resolve is said, and the rest is there
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["fps"] = 30; d["tracks"][0]["entries"][1]["dur"] = 2; json.dump(d, open(f, "w"))' "$p/edit.json"
  a=$(vh timeline "$p" --resolved --json 2>&1 | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["shots"][1]["end_frame"], d["shots"][0].get("label"))' 2>&1)
  printf 'not json' > "$p/edit.json"
  b=$(vh timeline "$p" --resolved --json 2>&1); rc=$?
  if [ "$a" = "91 None" ] && [ $rc = 0 ] && python3 "$ROOT/tools/ci/py/resolved_checks/resolved_other_edit.py" "$b" </dev/null
  then ok "timeline --resolved: a build's record of another edit.json is not taken; an edit.json that does not resolve is said, and the other parts are there"
  else bad "timeline --resolved, a changed or broken edit.json: '$a', exit $rc: $(printf '%s' "$b" | tail -c 400)"; fi
  # shots.json, the frame rate from the BRIEF, the language asked for
  p="$t/s"; mkdir -p "$p/audio"; printf '# BRIEF\n- Output: 1080x1920, 25 fps, 10 s\n' > "$p/BRIEF.md"
  printf '%s' '{"shots": [{"id": "A", "start": 0, "end": 2.5, "reads": ["一"], "segment": "x"}, {"id": "B", "start": 2.5, "end": 4}]}' > "$p/shots.json"
  printf '%s' '{"provider": "t", "lang": "en", "duration": 1, "segments": [{"id": "e1", "start": 0, "end": 1, "text": "one"}]}' > "$p/audio/timeline.en.json"
  a=$(vh timeline "$p" --resolved en --json 2>&1); rc=$?
  b=$(vh timeline "$p" --resolved zh --json 2>&1); c=$?
  if [ "$rc:$c" = 0:0 ] && python3 "$ROOT/tools/ci/py/resolved_checks/resolved_shots_json.py" "$a" "$b" </dev/null
  then ok "timeline --resolved on shots.json: seconds and frames at the BRIEF's rate (a boundary as the repo counts it), the language asked for, what is missing said"
  else bad "timeline --resolved on shots.json (exit $rc, $c): $(printf '%s' "$a$b" | tail -c 500)"; fi
  # a page with neither: its film's .render.json, from the film's own first frame; with no film, said; the template's example is no take
  p="$t/g"; mkdir -p "$p/out" "$p/audio"; printf '# BRIEF\n' > "$p/BRIEF.md"; : > "$p/film.html"
  printf '%s' '{"provider": "example", "segments": [{"id": "x", "start": 0, "end": 1, "text": "示例"}]}' > "$p/audio/timeline.zh.json"
  a=$(vh timeline "$p" --resolved --json 2>&1); rc=$?
  : > "$p/out/film.mp4"
  printf '%s' '{"version": 1, "fps": 30, "frames": 60, "first_frame": 30, "shots": [{"id": "P1", "start": 1, "end": 2, "segment": "s"}, {"id": "P2", "start": 2, "end": 3}]}' > "$p/out/film.mp4.render.json"
  b=$(vh timeline "$p" --resolved --json 2>&1); c=$?
  if [ "$rc:$c" = 0:0 ] && python3 "$ROOT/tools/ci/py/resolved_checks/resolved_page.py" "$a" "$b" </dev/null
  then ok "timeline --resolved on a page: its own shots from its film's .render.json, with no browser; with no film that is said; the template's example is no take"
  else bad "timeline --resolved on a page (exit $rc, $c): $(printf '%s' "$a$b" | tail -c 600)"; fi
  # the record and the edit list agree after the narration is taken again; the table's other fields; a film that is a part; chapters from a render's record; what cannot be read
  a=$(python3 "$ROOT/tools/ci/py/resolved_checks/resolved_record_holds.py" "$VH_BASH" "$ROOT" "$t" </dev/null 2>&1)
  [ "$a" = ok ] && ok "timeline --resolved: a build's record holds only while the files it read are as they were; the table's other fields stay; a film that is a part has its shots and chapters from its own first frame, cut to what it holds; no permission, not UTF-8, not JSON and NaN are each a row of missing, exit 0, the other parts there" \
    || bad "timeline --resolved on what it cannot read: $(printf '%s' "$a" | tail -c 1500)"
  # nothing logged; timeline's own arguments as they were; a failure's shape
  rm -f "$t/s/.ovh/activity.jsonl"
  vh timeline "$t/s" --resolved >"$t/human" 2>&1; rc=$?
  a=$(cat "$t/s/.ovh/activity.jsonl" 2>/dev/null | wc -l | tr -d ' ')
  grep -q 'shots.*shots.json' "$t/human" && grep -q '! captions' "$t/human" || rc=9
  vh timeline "$t/s" en >"$t/lint" 2>&1; c=$?
  b=$(cat "$t/s/.ovh/activity.jsonl" 2>/dev/null | wc -l | tr -d ' ')
  if [ "$rc:$a:$c:$b" = 0:0:0:2 ] && grep -q 'timeline: sound' "$t/lint" && grep -q 'timeline.en.json' "$t/lint"; then ok "timeline: --resolved is read-only and not logged, with its human lines; timeline <project> [zh|en] is the same check as ever, and logged"
  else bad "timeline's arguments: --resolved $rc, log $a; lint $c, log $b: $(tail -c 300 "$t/lint")"; fi
  rm -rf "$t"
}
