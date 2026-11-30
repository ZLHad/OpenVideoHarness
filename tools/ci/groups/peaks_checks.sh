# shellcheck shell=bash

peaks_checks() {   # bin/vh peaks on a film with a known sound: the bins, the cache beside the proxies, a repeat that starts no ffmpeg, a source
  # that changed; what has no sound; bin/vh status's media: only reads, with no ffmpeg at all, each path once it exists, what is out of date
  local t p a b rc rc2 c
  command -v ffmpeg >/dev/null || { skip "bin/vh peaks and status's media" "needs ffmpeg"; return; }
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); t=$(cd "$t" && pwd); p="$t/p"
  mkdir -p "$p/out" "$p/audio" "$t/nof"; printf '# BRIEF\n- Effort: quick\n' > "$p/BRIEF.md"
  printf '#!/bin/sh\necho "this ffmpeg should not run" >&2; exit 9\n' > "$t/nof/ffmpeg"; cp "$t/nof/ffmpeg" "$t/nof/ffprobe"; chmod +x "$t/nof/ffmpeg" "$t/nof/ffprobe"
  a=$(vh status "$p" --json | python3 -c 'import json, sys; m = json.load(sys.stdin)["media"]; print(m["film"], m["proxy"], m["thumbs"], m["peaks"], m["stale"])')
  [ "$a" = "None None None None []" ] && ok "status media: all null with no film" || bad "status media with no film: $a"
  # one second of silence, one of a sine at full scale; a film with no sound
  ffmpeg -nostdin -v error -f lavfi -i "anullsrc=r=44100:cl=mono:d=1" -f lavfi -i "sine=f=440:r=44100:d=1,volume=8" -filter_complex "[0][1]concat=n=2:v=0:a=1" -c:a pcm_s16le "$p/audio/mix.wav"
  ffmpeg -nostdin -v error -f lavfi -i testsrc=s=160x90:r=10:d=2 -i "$p/audio/mix.wav" -pix_fmt yuv420p -c:a aac -shortest "$p/out/film.mp4"
  ffmpeg -nostdin -v error -f lavfi -i testsrc=s=160x90:r=10:d=1 -pix_fmt yuv420p "$t/mute.mp4"
  a=$(vh peaks "$p/audio/mix.wav" --bins 4 --json 2>&1); rc=$?
  b=$(PATH="$t/nof:$PATH" vh peaks "$p/audio/mix.wav" --bins 4 --json 2>&1); rc2=$?
  if [ $rc = 0 ] && [ $rc2 = 0 ] && python3 "$ROOT/tools/ci/py/peaks_checks/peaks_bins.py" "$a" "$b" "$p" </dev/null
  then ok "peaks: min and max per bin (the silence near 0, the sine near full scale), cached beside the proxies with its source's size and time; a repeat starts no ffmpeg"
  else bad "bin/vh peaks (exit $rc, $rc2): $(printf '%s' "$a" | tail -c 300) | $(printf '%s' "$b" | tail -c 300)"; fi
  # the source changed; another count; the default's name; a project means its film; outside a project; no sound; bad arguments
  sleep 0.01; python3 -c 'import os, sys; f = sys.argv[1]; s = os.stat(f); os.utime(f, (s.st_atime, s.st_mtime + 5))' "$p/audio/mix.wav"
  a=$(vh peaks "$p/audio/mix.wav" --bins 4 --json 2>&1 | python3 -c 'import json, sys; print(json.load(sys.stdin)["state"])')
  b=$(vh peaks "$p" --json 2>&1 | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["source"], d["bins"] > 100)')
  cp "$p/audio/mix.wav" "$t/outside.wav"
  vh peaks "$t/outside.wav" >/dev/null 2>&1; c=$?
  vh peaks "$t/mute.mp4" --json >"$t/o1" 2>/dev/null; rc=$?
  vh peaks "$t/no-such" --json >"$t/o2" 2>/dev/null; rc2=$?
  if [ "$a" = made ] && [ "$b" = "out/film.mp4 True" ] && [ -f "$p/out/proxy/film.peaks.json" ] && [ "$c" = 0 ] && [ -f "$t/proxy/outside.peaks.json" ] && [ "$rc:$rc2" = 1:2 ] && python3 "$ROOT/tools/ci/py/peaks_checks/peaks_source_changed.py" "$t" </dev/null
  then ok "peaks: a source that changed is read again; a project means its film; outside a project, proxy/ beside the file; no sound is exit 1 and no such file exit 2, in the error's shape"
  else bad "bin/vh peaks: '$a' '$b' exit $c, $rc, $rc2: $(cat "$t/o1" "$t/o2" | tail -c 300)"; fi
  # what it reads: high tones, one channel alone, two in opposite phase, more than two; a block's doubling; a record of another shape; a folder that takes no file
  a=$(python3 "$ROOT/tools/ci/py/peaks_checks/peaks_channels.py" "$VH_BASH" "$ROOT" "$t" </dev/null 2>&1)
  [ "$a" = ok ] && ok "peaks: every channel kept and 48 kHz: 6 kHz, one channel alone, opposite phase and the third of three read as they are; blocks that double keep the memory bounded and the extremes whole; a record of another shape is made again; a read-only folder still gets the record on stdout" \
    || bad "bin/vh peaks, what it reads: $(printf '%s' "$a" | tail -c 1200)"
  # status's media: the film from versions, each path once it exists; with no working ffmpeg, and it writes nothing
  vh proxy "$p/out/film.mp4" >/dev/null 2>&1; vh thumbs "$p/out/film.mp4" --every 1 >/dev/null 2>&1
  python3 "$ROOT/tools/ci/py/peaks_checks/versions_record_written.py" "$p" </dev/null
  find "$p" -type f | sort > "$t/before"
  a=$(PATH="$t/nof:$PATH" vh status "$p" --json 2>&1); rc=$?
  find "$p" -type f | sort > "$t/after"
  python3 -c 'import os, sys; f = sys.argv[1]; s = os.stat(f); os.utime(f, (s.st_atime, s.st_mtime + 5))' "$p/out/film.mp4"
  b=$(PATH="$t/nof:$PATH" vh status "$p" --json 2>&1)
  if [ $rc = 0 ] && cmp -s "$t/before" "$t/after" && python3 "$ROOT/tools/ci/py/peaks_checks/status_media.py" "$a" "$b" </dev/null
  then ok "status media: the current film from versions, its proxy, thumbs and peaks as project-relative paths, what no longer fits the film said; it only reads, with no ffmpeg"
  else bad "status media (exit $rc): $(printf '%s' "$a" | python3 -c 'import json, sys; print(json.load(sys.stdin).get("media"))' 2>&1 | tail -c 400) $(diff "$t/before" "$t/after" | head -3)"; fi
  rm -rf "$t"
}
