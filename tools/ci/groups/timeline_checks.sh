# shellcheck shell=bash

# bin/vh timeline (the narration timeline's checks) and bin/vh remap, and the refusal in bin/vh captions
timeline_checks() {
  local t a rc
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  a=$(vh timeline showcase/02-short-leo-doppler zh 2>&1); rc=$?
  [ $rc = 0 ] && printf '%s' "$a" | grep -q "timeline: sound" && ok "timeline: showcase 02's narration is sound" || bad "timeline on showcase 02: exit $rc: $a"
  mkdir -p "$t/p/audio"
  python3 "$ROOT/tools/ci/py/timeline_checks/timeline_problems.py" "$t/p/audio/timeline.zh.json" </dev/null
  a=$(vh timeline "$t/p" zh 2>&1); rc=$?
  case "$rc:$a" in 1:*"out of order"*"the words read"*) ok "timeline: a word time out of order and a word spelled differently from the text are problems (exit 1)" ;;
    *) bad "timeline on a broken timeline: exit $rc: $a" ;; esac
  a=$(vh captions "$t/p" zh 2>&1); rc=$?
  b=$(vh captions "$t/p" zh --skip-lint 2>&1); rc2=$?
  c=$(vh captions "$t/p" zh --skip-lint --media-end 30 2>&1); rc3=$?
  if [ $rc = 1 ] && printf '%s' "$a" | grep -q "timed wrong" && [ $rc2 = 0 ] && [ $rc3 = 0 ] && [ -s "$t/p/audio/captions.json" ]; then ok "captions: refuses a timeline that fails its checks, and goes on with --skip-lint (before or after --media-end)"
  else bad "captions on a broken timeline: exit $rc ($a) / with --skip-lint exit $rc2 ($b) / --skip-lint --media-end exit $rc3 ($c)"; fi
  # captions at word boundaries (jieba through uv): a long line without a comma is cut between words, one-line cards never
  # cross a sentence end, and the break table starts a card at its phrase
  if command -v uv >/dev/null && uv run -q --no-project --with jieba python -c "import jieba" >/dev/null 2>&1; then
    mkdir -p "$t/cw/audio" && printf '# BRIEF\n' > "$t/cw/BRIEF.md"
    python3 "$ROOT/tools/ci/py/timeline_checks/card_timeline.py" "$t/cw/audio/timeline.zh.json" </dev/null
    printf '["卡片落下"]\n' > "$t/cw/audio/capbreaks.json"
    a=$(vh captions "$t/cw" zh --cards 2>&1); rc=$?
    if [ $rc = 0 ] && printf '%s' "$a" | grep -q 'word boundaries by jieba' && PYTHONWARNINGS=ignore uv run -q --no-project --with jieba python "$ROOT/tools/ci/py/timeline_checks/cards_jieba.py" "$t/cw/audio/captions.json" </dev/null
    then ok "captions --cards: cut between words (jieba), never across a sentence end, a card starting at the break table's phrase"
    else bad "captions --cards (exit $rc): $(printf '%s' "$a" | tail -c 500) $(cat "$t/cw/audio/captions.zh.srt" 2>/dev/null | tr '\n' '|' | tail -c 400)"; fi
    # numbers, times and links stay whole at a narrow width (jieba cuts them at their , and :)
    if a=$(PYTHONWARNINGS=ignore uv run -q --no-project --with jieba python "$ROOT/tools/ci/py/timeline_checks/wrap_keeps_numbers.py" "$ROOT" 2>&1 </dev/null); then ok "captions: 2,500,000, 12:30 and a link stay whole at a narrow width, in cards and wrapped lines"
    else bad "captions split a number, a time or a link: $a"; fi
  else skip "captions at word boundaries" "no uv to bring jieba"; fi
  # cards in English stay within --en-max characters and end at . ! ?; half-width ? ! end a Chinese sentence; a card that
  # would start after the media end is left out, and no card ends before it starts
  mkdir -p "$t/ce/audio" "$t/ch/audio" && printf '# BRIEF\n' > "$t/ce/BRIEF.md" && cp "$t/ce/BRIEF.md" "$t/ch/BRIEF.md"
  python3 "$ROOT/tools/ci/py/timeline_checks/cards_en_zh_timelines.py" "$t" </dev/null
  a=$(vh captions "$t/ce" en --cards 2>&1); rc=$?
  b=$(vh captions "$t/ch" zh --cards --media-end 19 2>&1); rc2=$?
  if [ $rc = 0 ] && [ $rc2 = 0 ] && printf '%s' "$b" | grep -q "left out, starts after the media end" && python3 "$ROOT/tools/ci/py/timeline_checks/cards_en_max.py" "$t" </dev/null
  then ok "captions --cards: English within --en-max and cut at . ! ? (3.5 whole), half-width ? ! end a Chinese sentence, a card after the media end left out"
  else bad "captions --cards in English / half-width / media end (exit $rc, $rc2): $(printf '%s' "$a $b" | tail -c 400) $(head -c 600 "$t/ce/audio/captions.json" 2>/dev/null)"; fi
  # check: an SRT beside the video with an entry too short to read is listed (a warning, not a failure)
  if command -v ffmpeg >/dev/null; then
    mkdir -p "$t/sc" && ffmpeg -nostdin -v error -f lavfi -i color=c=0x303030:s=320x180:r=30:d=3 -pix_fmt yuv420p "$t/sc/film.mp4"
    printf '1\n00:00:00,500 --> 00:00:01,300\n这一句只亮了零点八秒\n\n2\n00:00:01,300 --> 00:00:03,200\n这句够长\n' > "$t/sc/film.zh.srt"
    a=$(vh check "$t/sc/film.mp4" 2>&1); rc=$?
    case "$a" in *"subtitles · film.zh.srt: 1 of 2 entries are shorter than it takes to read them"*"0.80 s, needs 1.80 s"*) ok "check lists subtitle entries too short to read, from the SRT beside the film" ;;
      *) bad "check on a short subtitle (rc $rc): $(printf '%s' "$a" | tail -c 500)" ;; esac
  fi
  python3 "$ROOT/tools/ci/py/timeline_checks/remap_seconds.py" "$t" </dev/null
  a=$(vh remap "$t/events.json" --from "$t/old.json" --to "$t/new.json" 2>&1); rc=$?
  if [ $rc = 0 ] && python3 -c "import json, sys; e = json.load(open(sys.argv[1])); sys.exit(0 if (e[0]['t'], e[1]['t'], e[1]['gain_db'], e[2]['start'], e[2]['end']) == (0.2, 3.6, -6, 2.4, 5.5) else 1)" "$t/events.json" && [ -s "$t/events.json.bak" ]
  then ok "remap: seconds inside a line move with its words, in a gap in proportion, after the end with the last word; other numbers stay; the original kept as .bak"
  else bad "remap: exit $rc: $a $(cat "$t/events.json" 2>/dev/null)"; fi
  a=$(vh remap "$t/events.json" --from "$t/old.json" --to "$t/new.json" 2>&1); rc=$?
  [ $rc = 2 ] && printf '%s' "$a" | grep -q "is there already" && ok "remap: refuses to overwrite an earlier remap's .bak" || bad "remap with a .bak there: exit $rc: $a"
  python3 "$ROOT/tools/ci/py/timeline_checks/remap_pause.py" "$t" </dev/null
  a=$(vh remap "$t/ev2.json" --from "$t/old2.json" --to "$t/new2.json" --out "$t/ev2o.json" 2>&1); rc=$?
  if [ $rc = 0 ] && python3 -c "import json, sys; sys.exit(0 if [e['t'] for e in json.load(open(sys.argv[1]))] == [0.9, 1.9, 2.4] else 1)" "$t/ev2o.json"
  then ok "remap: where two lines met and a pause came between them, a time on the later line moves with it"
  else bad "remap across a new pause: exit $rc: $a $(cat "$t/ev2o.json" 2>/dev/null)"; fi
  if command -v uv >/dev/null; then   # an empty event list: no length to take from it
    printf '[]\n' > "$t/none.json"
    a=$(vh sfx place "$t/none.json" "$t/none.wav" 2>&1); rc=$?; b=$(vh sfx place "$t/none.json" "$t/none.wav" 2 2>&1)
    case "$rc:$a:$b" in 2:*"has no events"*"<duration_s>"*:*"0 events"*"2.00s"*) ok "sfx place: an empty event list asks for a duration, and with one writes a silent track" ;;
      *) bad "sfx place on an empty event list (exit $rc): $a / $b" ;; esac
    a=$(vh sfx place "$t/none.json" "$t/none.wav" 2s 2>&1); rc=$?
    case "$rc:$a" in 2:*"duration '2s' is not a number of seconds"*) case "$a" in *Traceback*) bad "sfx place with a duration 2s: a traceback: $a" ;; *) ok "sfx place: a duration that is not a number is said plainly (exit 2)" ;; esac ;;
      *) bad "sfx place with a duration 2s (exit $rc): $a" ;; esac
    # usage errors exit 2 (no command, a typo, place without its files, a missing event list, lib without a folder, an
    # audition value out of range), an event list that cannot become a track exits 1 (an unknown sound, a field out of range)
    printf '[{"t": 0.5, "sfx": "nosuch"}]' > "$t/unk.json"; printf '[{"t": 0.5, "sfx": "whoosh", "dur": 99}]' > "$t/far.json"; a=""
    b=$(vh sfx audition -h 2>/dev/null); rc=$?   # help is not an error: stdout, exit 0, as sfx -h; a bare audition is a one-line one
    case "$rc:$b" in 0:*"audition <name|all>"*) ;; *) a=" | sfx audition -h (exit $rc): $(printf '%s' "$b" | head -c 200)" ;; esac
    for c in "2|" "2|plcae" "2|place" "2|place|$t/unk.json" "2|place|$t/nope.json|$t/o.wav" "2|lib" "2|audition" "2|audition|whoosh|dur=99|--out|$t/au.wav" \
             "1|place|$t/unk.json|$t/o.wav" "1|place|$t/far.json|$t/o.wav"; do
      IFS='|' read -r -a cargs <<< "$c"
      b=$(vh sfx "${cargs[@]:1}" 2>&1); rc=$?
      case "$rc:$b" in *Traceback*) a="$a | sfx ${cargs[*]:1}: $b" ;; "${cargs[0]}:sfx"*) ;; *) a="$a | sfx ${cargs[*]:1} (exit $rc, want ${cargs[0]}): $(printf '%s' "$b" | tail -c 200)" ;; esac
    done
    [ -z "$a" ] && ok "sfx: help exits 0, usage errors exit 2, an event list that cannot become a track exits 1, each in a line and none a traceback" || bad "sfx exit codes:$a"
  fi
  if a=$(python3 "$ROOT/tools/ci/py/timeline_checks/selection_anchors.py" "$ROOT" 2>&1 </dev/null); then
    ok "timeline --resolved: rational frame grid, events, asset occurrences and VFR honesty"
  else
    bad "timeline selection anchors: $a"
  fi
  if a=$(python3 "$ROOT/tools/ci/py/timeline_checks/music_motion_2a.py" "$ROOT" 2>&1 </dev/null); then
    ok "music & motion 2A: bgm import/slicing, beats edit, resolved music metadata, motion presets/plan/conflicts and ROI audit"
  else
    bad "music & motion 2A: $a"
  fi
  rm -rf "$t"
}
