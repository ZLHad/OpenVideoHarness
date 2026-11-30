# shellcheck shell=bash

cancel_checks() {   # bin/vh cancel on commands a stand-in keeps busy (no network, no paid call): Ctrl-C's way, TERM's way when SIGINT is
  # ignored, a tool bin/vh exec'd into, what it must not touch (a pid of another program or another time, a copy of the folder, a forged id), ps that fails; the progress lines
  # of proxy, thumbs, deliver and tts; a real render and patch when there is a Chrome
  local t p a rc b c d pid
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); t=$(cd "$t" && pwd); p="$t/p"
  cp -R tools/fixtures/review/zh "$p"; mkdir -p "$t/stub" "$p/audio"; : > "$p/audio/mix.wav"
  printf '#!/bin/sh\np=""\ntrap '\''kill "$p" 2>/dev/null; exit 130'\'' INT\ntrap '\''kill "$p" 2>/dev/null; exit 143'\'' TERM\nsleep 60 &\np=$!\n: > "$UVMARK"\nwait "$p"\n' > "$t/stub/uv"; chmod +x "$t/stub/uv"
  a=$(python3 "$ROOT/tools/ci/py/cancel_checks/cancel_signals.py" "$VH_BASH" "$ROOT" "$p" "$t" </dev/null 2>&1)
  [ "$a" = ok ] && ok "cancel: a command under bash stops as at a Ctrl-C, or by SIGTERM when SIGINT is ignored (the end line written for it); a tool bin/vh exec'd into writes its own, not-named-after-it ones too; each end line says cancelled, 130 or 143, not gone; a desk only by name. Not touched: a pid of another time (gone), another command at its time, an older start line and a run's id that is a path (not confirmed), a copy of the folder; ps that fails writes nothing, and a tool that takes no signal keeps its mark" \
    || bad "bin/vh cancel: $(printf '%s' "$a" | tail -c 1500)"
  # no project, no film: the error's shape; with nothing running, exit 0
  a=$(vh cancel nope --json 2>/dev/null); rc=$?
  b=$(vh cancel "$p" 2>&1); c=$?
  case "$rc:$c:$a:$b" in 2:0:*'"code": "no_project"'*:*"nothing is running"*) ok "cancel: no project is exit 2 in the error's shape; nothing running is exit 0, and said" ;;
    *) bad "bin/vh cancel with nothing to do: exit $rc, $c: $a | $b" ;; esac
  # the progress lines: at a low rate, the first and the last always; proxy, thumbs and deliver on a real film; tts through a stand-in provider, and what a stop keeps
  a=$(python3 "$ROOT/tools/ci/py/cancel_checks/progress_rate.py" </dev/null 2>&1)
  [ "$a" = ok ] && ok "activity.Progress: a line at most every several seconds, the first and the one that reaches the total always, each small" || bad "activity.Progress: $a"
  # what ffmpeg's -progress says, report by report (a stand-in): frame and out_time_us or out_time_ms in microseconds, a report at each progress= line; its stderr kept; stopped by an exception, it goes too
  mkdir -p "$t/ff"
  printf '#!/bin/sh\nprintf "frame=1\\nout_time_us=500000\\nprogress=continue\\nframe=2\\nout_time_ms=1000000\\ndrop_frames=0\\nprogress=continue\\nframe=N/A\\nout_time_us=-5\\nprogress=end\\n"\necho "a warning" >&2\nexit 3\n' > "$t/ff/fake"; chmod +x "$t/ff/fake"
  printf '#!/bin/sh\nprintf "frame=1\\nprogress=continue\\n"\nexec sleep 30\n' > "$t/ff/hang"; chmod +x "$t/ff/hang"
  a=$(python3 "$ROOT/tools/ci/py/cancel_checks/follow_ffmpeg.py" "$t" </dev/null 2>&1)
  [ "$a" = ok ] && ok "activity.follow_ffmpeg: every report of -progress reaches the tick, with its frame and seconds; what ffmpeg says on stderr and its exit come back; stopped by an exception, it goes too" || bad "activity.follow_ffmpeg: $a"
  if command -v ffmpeg >/dev/null; then
    ffmpeg -nostdin -v error -f lavfi -i testsrc=s=160x90:r=10:d=2 -f lavfi -i sine=d=2 -pix_fmt yuv420p -c:a aac -shortest "$p/out/film.mp4"
    rm -f "$p/.ovh/activity.jsonl"
    vh proxy "$p/out/film.mp4" >/dev/null 2>&1; rc=$?
    vh thumbs "$p/out/film.mp4" --every 0.5 >/dev/null 2>&1; b=$?
    vh deliver "$p/out/film.mp4" --matrix bt709 --psnr off >/dev/null 2>"$t/deliver.err"; c=$?
    ffmpeg -nostdin -v error -f lavfi -i testsrc2=s=640x360:r=10:d=2 -f lavfi -i sine=d=2 -crf 1 -pix_fmt yuv420p -c:a aac -shortest "$p/out/hi.mp4"   # (over the ceiling: two passes)
    vh deliver "$p/out/hi.mp4" --matrix bt709 --max-gb 0.0002 --psnr off --out "$p/out/two.mp4" >/dev/null 2>>"$t/deliver.err"; d=$?
    a=$(python3 "$ROOT/tools/ci/py/cancel_checks/progress_lines.py" "$p/.ovh/activity.jsonl" </dev/null 2>&1)
    if [ "$rc:$b:$c" = 0:0:0 ] && { [ "$d" = 0 ] || [ "$d" = 1 ]; } && [ "$a" = ok ]; then ok "progress: proxy (frames), thumbs (pictures) and deliver (percent, of its pass of passes) leave progress lines, from 0 to the whole"
    else bad "progress lines: exit $rc, $b, $c, $d: $(printf '%s' "$a" | tail -c 800) | $(tail -c 300 "$t/deliver.err")"; fi
    a=$(python3 "$ROOT/tools/ci/py/cancel_checks/progress_tts.py" "$p" </dev/null 2>&1)
    case "$a" in *"half a line"*) bad "tts: half a line under --resume: $(printf '%s' "$a" | tail -c 500)" ;; *ok) ok "progress: tts says its lines done; stopped, it says what a resume has, and a line cut short does not pass for done" ;; *) bad "tts's progress and stop: $(printf '%s' "$a" | tail -c 800)" ;; esac
    # proxy and deliver stopped in the middle of an encode (a stand-in ffmpeg that starts its output and never ends): what they began goes, what was there stays
    mkdir -p "$t/hang"
    printf '#!/bin/sh\nfor a in "$@"; do last=$a; done\n: > "$last"\n: > "$HANGMARK"\nwhile :; do sleep 0.05; done\n' > "$t/hang/ffmpeg"; chmod +x "$t/hang/ffmpeg"
    a=$(python3 "$ROOT/tools/ci/py/cancel_checks/cancel_encode.py" "$VH_BASH" "$ROOT" "$p" "$t" </dev/null 2>&1)
    [ "$a" = ok ] && ok "cancel: proxy and deliver stopped in the middle of an encode: ffmpeg goes, what they began goes, the film is as it was" || bad "cancel of proxy and deliver: $(printf '%s' "$a" | tail -c 800)"
    # thumbs --full stopped in the middle: the pictures that were there are all there, the record as it was, nothing left beside them
    vh thumbs "$p/out/film.mp4" --every 0.5 >/dev/null 2>&1
    a=$(python3 "$ROOT/tools/ci/py/cancel_checks/cancel_thumbs.py" "$VH_BASH" "$ROOT" "$p" "$t" </dev/null 2>&1)
    [ "$a" = ok ] && ok "cancel: thumbs --full stopped in the middle: the pictures that were there are all there, the record as it was, nothing left beside them" || bad "cancel of thumbs --full: $(printf '%s' "$a" | tail -c 800)"
  else skip "progress lines of proxy, thumbs, deliver and tts" "needs ffmpeg"; fi
  # a real render, cancelled with chunks kept (its page hangs after half a second), and a real patch's progress
  if ! command -v ffmpeg >/dev/null; then skip "cancel of a real render, patch's progress" "needs ffmpeg"
  else
    mkdir -p "$t/r/out"; printf '# BRIEF\n- Effort: quick\n' > "$t/r/BRIEF.md"
    sed 's|frame(t) {|frame(t) { if (t > 0.2) return new Promise(() => {});|' tools/film/fixture/blur.html > "$t/r/film.html"
    "$VH_BASH" "$ROOT/bin/vh" render "$t/r/film.html" --gop 2 --workers 1 --frame-timeout 120 --no-estimate --out "$t/r/out/film.mp4" >/dev/null 2>"$t/r/err" & pid=$!
    for _ in $(seq 1 1800); do [ -s "$t/r/out/.film.mp4.parts/part0000.mp4" ] && break; kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done   # a chunk finished, the next ones on their way to the hang
    sleep 1
    if grep -q "needs a headless Chrome" "$t/r/err"; then no_chrome "cancel of a real render, patch's progress"; rm -rf "$t"; return; fi
    a=$(vh cancel "$t/r" --json 2>/dev/null); rc=$?
    wait "$pid" 2>/dev/null; c=$?
    for _ in $(seq 1 50); do b=$(pgrep -f "$t/r" | wc -l | tr -d ' '); [ "$b" = 0 ] && break; sleep 0.1; done
    if [ "$rc" = 0 ] && [ "$c" = 130 ] && [ "$b" = 0 ] && python3 "$ROOT/tools/ci/py/cancel_checks/cancel_render.py" "$a" "$t/r/.ovh/activity.jsonl" </dev/null
    then ok "cancel: a real render stops by its own SIGINT, browser and encoder gone; its end line says cancelled, and it says the chunks it kept for a resume"
    else bad "cancel of a real render: exit $rc, render $c, left $b: $(printf '%s' "$a" | tail -c 600) | $(tail -c 300 "$t/r/err")"; fi
    cp tools/film/fixture/blur.html "$t/r/film.html"; rm -rf "$t/r/out" "$t/r/.ovh"; mkdir -p "$t/r/out"
    vh render "$t/r/film.html" --gop 3 --workers 1 --no-estimate --out "$t/r/out/film.mp4" >/dev/null 2>&1; rc=$?
    rm -f "$t/r/.ovh/activity.jsonl"
    vh patch "$t/r/out/film.mp4" --frames 2-2 --workers 1 >/dev/null 2>"$t/r/err"; c=$?
    a=$(python3 -c 'import json, sys; print([(r["done"], r["total"], r["unit"]) for r in map(json.loads, open(sys.argv[1], encoding="utf-8")) if r["event"] == "progress"])' "$t/r/.ovh/activity.jsonl" 2>&1)
    case "$rc:$c:$a" in "0:0:[(0, "[0-9]*", 'frames'), ("[0-9]*", "[0-9]*", 'frames')]") ok "progress: patch says the frames drawn again, from 0 to the whole" ;;
      *) bad "patch's progress: exit $rc, $c, $a: $(tail -c 300 "$t/r/err")" ;; esac
    # a signal while the new film goes in place (a python3 that sends it as versions.py starts): patch does not say the film is as it was
    mkdir -p "$t/pyshim"; printf '#!/bin/sh\ncase "$*" in *_commit*) kill -INT "$PPID"; sleep 0.2 ;; esac\nexec "%s" "$@"\n' "$(command -v python3)" > "$t/pyshim/python3"; chmod +x "$t/pyshim/python3"
    PATH="$t/pyshim:$PATH" vh patch "$t/r/out/film.mp4" --frames 3-3 --workers 1 >"$t/r/out.txt" 2>"$t/r/err"; c=$?
    if [ "$c" = 0 ] && ! grep -q 'the film is as it was' "$t/r/err" && grep -q 'patch: done' "$t/r/out.txt"; then ok "patch: a signal while the new film goes in place does not say the film is as it was"
    else bad "patch, a signal as the film goes in place: exit $c: $(tail -c 300 "$t/r/err")"; fi
  fi
  rm -rf "$t"
}
