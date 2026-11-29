# shellcheck shell=bash

# an edit list's footage (engines/EDIT.md): a clip picked frame by frame into another rate, its chunks joined to a page's
# (JPEG and PNG), patched; a colour chart drawn as a page, an image and a clip; the clip's sound in the mix, its words in
# the captions; what build refuses of footage and sound entries. Small and short: macOS runners draw a frame in a second
edit_footage_checks() {
  local t p a b c d e rc rc2 rc3 rc4
  command -v ffmpeg >/dev/null || { skip "an edit list's footage" "no ffmpeg"; return; }
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); p="$t/f"
  # a clip as bin/vh footage get makes one (24000/1001 fps, BT.709 tv with its tags, closed GOPs a second apart, its sound
  # as audio.wav, its words): each frame shows its own number in binary, eight squares along the top
  mkdir -p "$p/assets/footage/cam" "$p/audio" && cp tools/film/fixture/edit/title.html "$p/" && printf '# BRIEF\n' > "$p/BRIEF.md"
  if ! python3 "$ROOT/tools/ci/py/edit_footage_checks/footage_test_clip.py" "$p" </dev/null
  then bad "an edit list's footage: the test clip could not be made"; rm -rf "$t"; return; fi
  # 24000/1001 into 30: film frame k of S02 shows clip frame 11 + ⌊(k − 15)·800/1001⌋ (11: the frame on screen at 0.5 s),
  # read back from the film; the page's chunk and the clip's are one SPS/PPS, and the film decodes to the end; the same
  # with the page captured as PNG (--png: frames 9–20, a page chunk and a clip chunk)
  a=$(vh render "$p" --gop 15 --workers 2 2>&1); rc=$?
  case "$rc:$a" in 2:*"needs a headless Chrome"*) no_chrome "an edit list's footage"; rm -rf "$t"; return ;; esac
  b=$(vh render "$p" --png --frames 9:21 --gop 15 --workers 1 --out "$p/out/png.mp4" 2>&1); rc2=$?
  if [ "$rc:$rc2" = 0:0 ] && printf '%s' "$a" | grep -q 'S02 cam: 24000/1001 fps into 30 fps: one frame shown twice' && python3 "$ROOT/tools/ci/py/edit_footage_checks/footage_rate_frames.py" "$p" </dev/null
  then ok "footage at 24000/1001 in a 30 fps edit list: each film frame shows the clip frame j_in + ⌊(k − K0)·rate/fps⌋; its chunks and the page's join into a film that decodes to the end, the page's as JPEG and as PNG"
  else bad "an edit list's footage drawn (exit $rc:$rc2): $(printf '%s' "$a" | tail -c 400) | $(printf '%s' "$b" | tail -c 400)"; fi
  # its sound in the mix (the voice bus), its words in the merged timeline (a word mostly past the cut left out) and in
  # the captions; an events.json header with "edit" takes "@|S02"; the muxed film keeps its picture's render record
  printf '{"refs": {"edit": "../out/edit.resolved.json"}, "events": [{"t": "@|S02", "sfx": "a.wav"}, {"t": "@|S02>-0.2", "sfx": "a.wav"}]}\n' > "$p/audio/events.json"
  a=$(vh mix "$p/audio/mix.wav" edit="$p" 2>&1); rc=$?
  b=$(vh mux "$p/out/edit.mp4" "$p/audio/mix.wav" "$p/out/final.mp4" 2>&1); rc2=$?
  c=$(vh captions "$p" 2>&1); rc3=$?
  if [ "$rc:$rc2:$rc3" = 0:0:0 ] && printf '%s' "$a" | grep -q 'edit: 1 sound of footage on the voice bus (S02)' && printf '%s' "$c" | grep -q 'out/edit.timeline.zh.json' \
     && python3 "$ROOT/tools/ci/py/edit_footage_checks/clip_sound_words.py" "$p" </dev/null
  then ok "the clip's sound goes on the voice bus; its words join the narration in film seconds (one mostly past the cut left out), and captions and \"@|S02\" in events.json follow them; the muxed film keeps its picture's render record"
  else bad "an edit list's footage sound (mix $rc, mux $rc2, captions $rc3): $(printf '%s' "$a" | tail -c 300) | $(printf '%s' "$b" | tail -c 300) | $(printf '%s' "$c" | tail -c 300)"; fi
  # the clip's clip.json changed (its sync): mux refuses the mix made before; S02 starts 0.1 s later in the clip: patch
  # --shot S02 draws it again, the frames a render of them makes (S02's alone: footage, no browser; clip frame 14 first);
  # determinism holds for its frames
  python3 -c 'import json, sys; f = sys.argv[1]; c = json.load(open(f)); c["sync"]["c"] = 0.52; json.dump(c, open(f, "w"))' "$p/assets/footage/cam/clip.json"
  a=$(vh mux "$p/out/edit.mp4" "$p/audio/mix.wav" "$p/out/final2.mp4" 2>&1); rc=$?
  python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); d["tracks"][0]["entries"][1]["in"] = 0.6; json.dump(d, open(sys.argv[1], "w"))' "$p/edit.json"
  b=$(vh patch "$p/out/edit.mp4" --shot S02 --in-place 2>&1); rc2=$?
  vh render "$p" --frames 15:45 --gop 15 --workers 1 --fresh --out "$p/out/fresh.mp4" >/dev/null 2>&1
  c=$(vh determinism "$p" --out "$t/det" 2>&1); rc3=$?
  if [ "$rc" != 0 ] && [ "$rc2:$rc3" = 0:0 ] && printf '%s' "$a" | grep -q 'clip.json' && [ ! -e "$p/out/final2.mp4" ] && printf '%s' "$c" | grep -q 'determinism: holds' \
     && python3 "$ROOT/tools/ci/py/edit_footage_checks/clip_changed.py" "$p" </dev/null
  then ok "a clip's clip.json changed: mux refuses the mix made before; a clip entry moved in its clip: patch --shot draws it again as a whole render does; determinism holds for its frames"
  else bad "a clip entry changed (mux $rc, patch $rc2, determinism $rc3): $(printf '%s' "$a" | tail -c 300) | $(printf '%s' "$b" | tail -c 300) | $(printf '%s' "$c" | tail -c 300)"; fi
  # one colour chart as a page (canvas), an image (PNG) and a lossless clip (BT.709 tv), two frames each: each patch's
  # mean within 1 level and every channel within 3 between any two of them
  if python3 "$ROOT/tools/ci/py/edit_footage_checks/colour_chart_sources.py" "$t/chart" </dev/null
  then a=$(vh render "$t/chart" --workers 1 2>&1); rc=$?
  else a="the chart could not be made"; rc=9; fi
  if [ $rc = 0 ] && python3 "$ROOT/tools/ci/py/edit_footage_checks/colour_chart_levels.py" "$t/chart/out/edit.mp4" </dev/null
  then ok "a colour chart drawn as a page, an image and a BT.709 clip: within 1 level on average and 3 at most, any two of them"
  else bad "the colour chart's three paths (exit $rc): $(printf '%s' "$a" | tail -c 400)"; fi
  # what build refuses or mends without a browser: a video file with no colour tags (edit check fails it), one whose
  # pixels are not square, one that drops a frame (off the constant grid), a sync time before the clip's start; a bg of
  # three digits spelt out; a sound entry's dur that is not a number, end and dur both; sound entries out of order that
  # do not overlap are taken; footage spoken in English in a Chinese film: its line in "en", its words spaced
  mkdir -p "$t/raw" && ffmpeg -v error -y -f lavfi -i testsrc2=s=160x90:r=25:d=1 -c:v libx264 -pix_fmt yuv420p "$t/raw/plain.mp4" \
    && ffmpeg -v error -y -f lavfi -i testsrc2=s=160x90:r=25:d=1 -vf setsar=4/3 -c:v libx264 -pix_fmt yuv420p "$t/raw/wide.mp4" \
    && ffmpeg -v error -y -f lavfi -i testsrc2=s=160x90:r=30:d=4 -vf "select='not(eq(n\,60))',setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv" \
      -fps_mode passthrough -c:v libx264 -pix_fmt yuv420p -color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709 "$t/raw/drop.mp4"
  printf '{"v": 1, "fps": 25, "size": [160, 90], "sources": {"a": {"clip": "plain.mp4"}}, "tracks": [{"id": "V1", "entries": [{"id": "S01", "src": "a", "dur": 1, "bg": "#0a0"}]}]}\n' > "$t/raw/edit.json"
  vh edit build "$t/raw" >/dev/null 2>&1; a=$(vh edit check "$t/raw" 2>&1); rc=$?
  b=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["entries"][0]["bg"])' "$t/raw/out/edit.resolved.json" 2>&1)
  sed 's/plain.mp4/wide.mp4/' "$t/raw/edit.json" > "$t/raw/e2" && mv "$t/raw/e2" "$t/raw/edit.json"; c=$(vh edit build "$t/raw" 2>&1); rc2=$?
  sed 's/wide.mp4/drop.mp4/' "$t/raw/edit.json" > "$t/raw/e2" && mv "$t/raw/e2" "$t/raw/edit.json"; d=$(vh edit build "$t/raw" 2>&1); rc3=$?
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); E = d["tracks"][0]["entries"]; E[1]["in"] = {"sync": -1.0}
d["sources"]["wind"] = {"sound": "assets/footage/cam/audio.wav", "role": "ambience"}
d["tracks"].append({"id": "A1", "entries": [{"id": "K01", "src": "wind", "start": 1.0, "dur": 0.3}, {"id": "K02", "src": "wind", "start": 0.0, "dur": 0.5},
                                           {"id": "K03", "src": "wind", "start": 1.5, "end": 1.7, "dur": 0.2}, {"id": "K04", "src": "wind", "start": 0.6, "dur": "1"}]})
json.dump(d, open(f, "w"))' "$p/edit.json"
  e=$(vh edit build "$p" 2>&1); rc4=$?
  if [ "$rc:$rc2:$rc3:$rc4" = 1:2:2:2 ] && [ "$b" = "#00aa00" ] && printf '%s' "$a" | grep -q 'plain.mp4 has no colour tags' && printf '%s' "$c" | grep -q 'wide.mp4 cannot be drawn as it is (pixels not square (4:3))' \
     && printf '%s' "$c" | grep -q 'setsar=1' && printf '%s' "$d" | grep -q 'frames off a constant 30 fps grid' && printf '%s' "$e" | grep -q 'falls before the start of' \
     && printf '%s' "$e" | grep -q 'K04: dur "1": seconds' && printf '%s' "$e" | grep -q 'K03: end or dur, not both' && ! printf '%s' "$e" | grep -q 'overlaps'
  then ok "build refuses footage that is untagged (check), stretched, missing a frame, or asked for before its start; spells out a bg of three digits; refuses a sound entry's dur that is not a number, end and dur both, and takes sound entries out of order"
  else bad "what build refuses of footage and sounds (exit $rc:$rc2:$rc3:$rc4, bg $b): $(printf '%s' "$a$c$d" | tail -c 500) | $(printf '%s' "$e" | tail -c 500)"; fi
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); E = d["tracks"][0]["entries"]; E[1]["in"] = 0.5; d["tracks"] = d["tracks"][:1]; json.dump(d, open(f, "w"))' "$p/edit.json"
  printf '{"lang": "en", "segments": [{"id": "1", "start": 0.6, "end": 1.3, "text": "one small step", "words": [{"w": "one", "start": 0.6, "end": 0.8}, {"w": "small", "start": 0.85, "end": 1.05}, {"w": "step", "start": 1.1, "end": 1.3}]}]}\n' > "$p/assets/footage/cam/words.json"
  a=$(vh edit build "$p" 2>&1); rc=$?
  if [ "$rc" = 0 ] && printf '%s' "$a" | grep -q 'S02_1 is spoken in en, with no zh for it' && python3 -c 'import json, sys; L = [s for s in json.load(open(sys.argv[1]))["segments"] if s["id"] == "S02_1"]
sys.exit(0 if L and L[0]["text"] == "one small step" and L[0]["en"] == "one small step" and L[0]["zh"] == "one small step" else 1)' "$p/out/edit.timeline.zh.json"
  then ok "footage spoken in English in a Chinese film: its words spaced, its line under en, and shown as spoken in the zh captions (said, for want of a translation)"
  else bad "footage in another language (exit $rc): $(printf '%s' "$a" | tail -c 400)"; fi
  rm -rf "$t"
}
