# shellcheck shell=bash

# bin/vh pace on a synthetic take (22.05 kHz): tone-burst "syllables" with known onsets, lines at 4 to 7 a second, a long
# pause inside a line and one the script asks for, gaps too short and too long, an ASR start placed 0.12 s late, one line's
# end and the next one's start put at the same instant inside the first one's last syllable (an aligner did that), and a
# "……" line. Then ASRs that are further off, a line with no audio, and the refusals. Checked against the known syllables,
# not against the tool's own numbers
pace_checks() {
  local t p v a rc
  if ! command -v uv >/dev/null || ! command -v ffmpeg >/dev/null; then skip "pace" "needs uv and ffmpeg"; return; fi
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); p="$t/p"
  python3 "$ROOT/tools/ci/py/pace_checks/pace_take.py" "$p/audio" </dev/null
  cp -R "$p/audio" "$t/orig"
  if python3 "$ROOT/tools/ci/py/pace_checks/voice_joins.py" "$t/joins" </dev/null \
    && cp -R "$t/joins/audio" "$t/j-orig" && vh pace "$t/joins" en --listen >/dev/null \
    && python3 "$ROOT/tools/ci/py/pace_checks/voice_joins.py" "$t/joins" check </dev/null \
    && ! vh pace "$t/joins" --listen --restore >/dev/null 2>&1 && diff -r "$t/joins/audio" "$t/j-orig" >/dev/null
  then ok "pace --listen: same voice id with changed colour, level and pace, a recording in a gap, a pause, and an intentional cast change; the take stays untouched"
  else bad "pace --listen: narration joins"; fi
  # the onsets of the syllables in a take (10 ms frames above −40 dBFS) and the quiet before each: what every check below counts
  cp "$ROOT/tools/ci/py/pace_checks/syllable_onsets.py" "$t/onsets.py"
  vh pace "$p" --dry-run >/dev/null && diff -r "$p/audio" "$t/orig" >/dev/null && ok "pace --dry-run writes nothing" || bad "pace --dry-run changed the project"
  if a=$(vh pace "$p" 2>&1) && a=$(PYTHONPATH="$t" uv run -q --no-project --with numpy python "$ROOT/tools/ci/py/pace_checks/pace_syllables.py" "$p/audio" "$t/orig" 2>&1 </dev/null); then ok "pace: every syllable kept and every mapped word on it, paces closer within the clamp, an inner pause capped and an asked-for one kept, gaps in range, a \"……\" line's pause kept, originals kept, captions redone"
  else bad "pace on a synthetic take: $a"; fi
  cp "$p/audio/voiceover.zh.wav" "$t/once.wav"
  vh pace "$p" >/dev/null && cmp -s "$t/once.wav" "$p/audio/voiceover.zh.wav" && ok "pace runs again from the original take: the same bytes" || bad "pace: a second run gave a different take"
  vh pace "$p" --restore --dry-run >/dev/null 2>&1; rc=$?
  [ $rc = 2 ] && cmp -s "$t/once.wav" "$p/audio/voiceover.zh.wav" && ok "pace --restore --dry-run is refused" || bad "pace --restore --dry-run: exit $rc"
  vh pace "$p" --restore >/dev/null && cmp -s "$p/audio/voiceover.zh.wav" "$t/orig/voiceover.zh.wav" && cmp -s "$p/audio/timeline.zh.json" "$t/orig/timeline.zh.json" \
    && cmp -s "$p/audio/voiceover.wav" "$t/orig/voiceover.zh.wav" && cmp -s "$p/audio/timeline.json" "$t/orig/timeline.json" \
    && [ ! -e "$p/audio/voiceover.zh.raw.wav" ] && ok "pace --restore puts the original back" || bad "pace --restore"
  # ASRs further off: every start 0.2 s late and end 0.3 s early (f), a line break placed 0.1 s inside a2's last syllable (m),
  # the last line with no audio at all (s): no syllable lost or moved behind a pause, no crash
  for v in f m s; do mkdir "$t/$v" && cp -R "$t/orig" "$t/$v/audio"; done
  python3 "$ROOT/tools/ci/py/pace_checks/pace_asr_edits.py" "$t" </dev/null
  a=""; for v in f m s; do vh pace "$t/$v" >/dev/null 2>"$t/$v.err" || a="$a $v: $(tail -c 300 "$t/$v.err")"; done
  if [ -z "$a" ] && a=$(PYTHONPATH="$t" uv run -q --no-project --with numpy python "$ROOT/tools/ci/py/pace_checks/pace_asr_offsets.py" "$t" 2>&1 </dev/null); then ok "pace: ASR starts 0.2 s late and ends 0.3 s early, a line break inside a syllable, a line with no audio: every syllable kept, none moved"
  else bad "pace with an ASR further off:$a"; fi
  # more cases, each on its own copy: b1 with no audio (u), b1 and b2 spans swapped (o), word times only in the cache (c, and c2
  # without it), no script.txt (n), and a take of its own (t): a quiet breath before one line, three short loud syllables
  # opening the next
  for v in u o c c2 n; do mkdir "$t/$v" && cp -R "$t/orig" "$t/$v/audio"; done
  python3 "$ROOT/tools/ci/py/pace_checks/pace_silent_line.py" "$t" </dev/null
  cp -R "$t/c/audio" "$t/c.before"
  a=""; rc=0
  vh pace "$t/u" >"$t/u.out" 2>&1 || a="$a u: $(tail -c 300 "$t/u.out")"
  vh pace "$t/t" >"$t/t.out" 2>&1 || a="$a t: $(tail -c 300 "$t/t.out")"
  b=$(vh pace "$t/c" --dry-run 2>&1) && diff -r "$t/c/audio" "$t/c.before" >/dev/null || a="$a c --dry-run wrote or failed: $b"
  case "$b" in *"transcribed before"*) ;; *) a="$a c --dry-run did not use the cache: $b" ;; esac
  vh pace "$t/c" >/dev/null 2>&1 && cmp -s "$t/c/audio/timeline.zh.raw.json" "$t/c.before/timeline.zh.json" || a="$a c: the .raw timeline is not the original"
  b=$(vh pace "$t/c2" 2>&1); [ $? = 1 ] && case "$b" in *"no word times"*) ;; *) false ;; esac || a="$a c2 (no words, no cache): $b"
  b=$(vh pace "$t/o" 2>&1); [ $? = 1 ] && case "$b" in *"the timeline has"*"out of order"*) ;; *) false ;; esac || a="$a o (spans swapped, the lint): $b"
  b=$(vh pace "$t/o" --skip-lint 2>&1); [ $? = 1 ] && case "$b" in *"re-align the take"*) ;; *) false ;; esac || a="$a o (spans swapped, pace's own guard): $b"
  b=$(vh pace "$t/n" --dry-run 2>&1); case "$b" in *"no audio/script.txt"*) ;; *) a="$a n (no script.txt): $b" ;; esac
  b=$(PYTHONPATH="$t" uv run -q --no-project --with numpy python "$ROOT/tools/ci/py/pace_checks/pace_breaths.py" "$t" 2>&1 </dev/null) || a="$a $b"
  if [ -z "$a" ]; then ok "pace: a line with no audio keeps its stretch of the take, a quiet breath is not speech and short loud syllables are, cached word times are used and the .raw stays the original, swapped spans and a missing script.txt are said"
  else bad "pace on the other cases:$a"; fi
  mkdir "$t/k" && cp -R "$t/orig" "$t/k/audio"
  a=$(vh pace "$t/k" --dry-run --target 6 --extra b2=0.3 zh 2>&1); rc=$?
  case "$rc:$a" in 0:*"(--target 6)"*) printf '%s\n' "$a" | grep -q '^  b2 .*→ 0\.59 s' && ok "pace --target, --extra and the language after the flags" || bad "pace --extra b2=0.3: $a" ;;
    *) bad "pace --target 6 … zh: exit $rc: $a" ;; esac
  a=$(env -u GEMINI_API_KEY "$VH_BASH" "$ROOT/bin/vh" pace "$t/k" --align gemini 2>&1); rc=$?
  [ $rc = 1 ] && diff -r "$t/k/audio" "$t/orig" >/dev/null && ok "pace --align gemini without a key stops before writing" || bad "pace --align gemini without a key: exit $rc, $a"
  a=$(vh pace "$t/k" --ref b3x --dry-run 2>&1); rc=$?
  case "$rc:$a" in 1:*"--ref b3x"*) ok "pace --ref on a line without words is refused" ;; *) bad "pace --ref b3x: exit $rc: $a" ;; esac
  python3 -c "import json, sys; t = json.load(open(sys.argv[1])); t['grid'] = {'beats': 'm.json'}; json.dump(t, open(sys.argv[1], 'w'))" "$t/k/audio/timeline.zh.json"
  a=$(vh pace "$t/k" 2>&1); rc=$?
  case "$rc:$a" in 1:*"beat grid"*) ok "pace refuses a timeline on a beat grid" ;; *) bad "pace on a beat grid: exit $rc: $a" ;; esac
  # v2: the speech rate leaves pauses out (q2: a 0.5 s pause, no mark); pause floors lengthen only a silence already at a
  # comma or a full stop (q1's 0.04 s comma; q3 runs through its comma: nothing there) and never touch the voice;
  # --relative moves every line of the current take by one factor
  python3 "$ROOT/tools/ci/py/pace_checks/pace_pause_take.py" "$t/q/audio" </dev/null
  cp -R "$t/q/audio" "$t/q.orig"
  a=$(vh pace "$t/q" --dry-run 2>&1); rc=$?
  b=$(vh pace "$t/q" --strength 0 --comma 0.3 --stop 0.5 2>&1) || a="$a floors: $b"
  if [ $rc = 0 ] && b=$(PYTHONPATH="$t" uv run -q --no-project --with numpy python "$ROOT/tools/ci/py/pace_checks/pace_v2_rate.py" "$t" "$a" 2>&1 </dev/null); then ok "pace v2: the speech rate leaves pauses out, the dry run prints it and the rate with pauses; pause floors lengthen a silence at a mark, not where the voice runs on, and the voice is untouched"
  else bad "pace v2 (speech rate, floors): exit $rc: $a $b"; fi
  rm -rf "$t/q" && mkdir "$t/q" && cp -R "$t/q.orig" "$t/q/audio"
  a=""
  vh pace "$t/q" --relative -5% >/dev/null 2>&1 || a="$a raw -5% failed"
  t1=$(python3 -c "import json,sys; print(' '.join(str(l['tempo']) for l in json.load(open(sys.argv[1]))['pace']['lines']))" "$t/q/audio/timeline.zh.json")
  [ "$t1" = "0.95 0.95 0.95" ] || a="$a on the original take: tempos $t1 (0.95 each)"
  vh pace "$t/q" >/dev/null 2>&1 || a="$a default run failed"
  last=$(python3 -c "import json,sys; print(' '.join(str(l['tempo']) for l in json.load(open(sys.argv[1]))['pace']['lines']))" "$t/q/audio/timeline.zh.json")
  vh pace "$t/q" --relative +10% >/dev/null 2>&1 || a="$a paced +10% failed"
  python3 "$ROOT/tools/ci/py/pace_checks/pace_relative.py" "$t/q/audio/timeline.zh.json" "$last" </dev/null || a="$a on a paced take: not its tempos × 1.10 within the clamp"
  if [ -z "$a" ]; then ok "pace --relative: every line of the original take × 0.95; on a paced take, its own tempos × 1.10 within the clamp"
  else bad "pace --relative:$a"; fi
  rm -rf "$t"
}
