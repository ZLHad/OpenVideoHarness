# shellcheck shell=bash

footage_checks() {   # bin/vh footage (tools/assets/footage.py) from recorded answers: the three sites parsed and their
  # licences classed by the sites' rules; with ffmpeg, a range taken from the keyframe before it and conformed frame for
  # frame, a whole file conformed, strict refusing before a download, the sync table, frames baked by film frame number
  # (slow motion too); with Chrome, a page that loads those frames rendered, checked against the ledger and delivered
  # with its credits. doctor --probe answers the key-less sites from recordings
  local t fr fp a b rc rc2 rc3 rc4 rc5 rc6
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); fr="$t/fr"; cp -R tools/assets/fixtures/footage/responses "$fr"
  if a=$(python3 "$ROOT/tools/ci/py/assets_checks/footage_site_answers.py" "$fr" </dev/null); then ok "footage: the three sites' answers parsed; licences by the sites' rules (a YouTube re-upload, Commons' \"No restrictions\" and an item crediting another holder unknown; NASA public domain though a description names a CSA astronaut; CC's old public-domain deed pd); refs; the frame grid; search --json"
  else bad "footage, parsing and licences: $a"; fi
  if command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null && ffmpeg -hide_banner -encoders 2>/dev/null | grep -q libvpx; then
    mkdir -p "$fr/media"
    ffmpeg -v error -y -f lavfi -i "color=c=black:s=64x36:r=30000/1001,format=gray,geq=lum='mod(N*2\,256)'" -f lavfi -i sine=f=440:r=48000 -t 6 \
      -c:v libx264 -g 60 -keyint_min 60 -sc_threshold 0 -pix_fmt yuv420p -c:a aac -shortest -f mp4 "$fr/media/nasa-orig.mp4.bin"
    ffmpeg -v error -y -f lavfi -i "color=c=black:s=64x36:r=25,format=gray,geq=lum='mod(N*4\,256)'" -t 6 -pix_fmt yuv420p \
      -c:v libvpx -b:v 200k -deadline realtime -cpu-used 8 -f webm "$fr/media/commons-crs35.webm.bin"
    fp="$t/fp"; cp -R tools/assets/fixtures/footage/project "$fp"
    a=$(vh footage get "$fp" nasa:KSC-04012026-C4829 --id cam-pad --range 2.5:4.5 --offline "$fr" 2>&1); rc=$?
    b=$(vh footage get "$fp" "commons:File:SpaceX CRS-35 launch and jellyfish cloud.webm" --id cam-crs --offline "$fr" 2>&1); rc2=$?
    vh footage get "$fp" "commons:File:Streichholzrakete (SSR-2, Steigflug).webm" --offline "$fr" >/dev/null 2>"$t/e3"; rc3=$?
    vh footage get "$fp" "commons:File:SpaceX CRS-35 launch and jellyfish cloud.webm" --id cam-big --max-mb 0.001 --offline "$fr" >/dev/null 2>"$t/e4"; rc4=$?
    vh footage get "$fp" nasa:KSC-04012026-C4829 --id cam-pad --offline "$fr" >/dev/null 2>"$t/e5"; rc5=$?
    if [ "$rc:$rc2:$rc3:$rc4:$rc5" = "0:0:1:1:2" ] && grep -q "Assets: strict (BRIEF) does not take it: nothing downloaded" "$t/e3" && grep -q "over the 1 kB cap: nothing downloaded" "$t/e4" \
       && [ ! -e "$fp/assets/footage/wc-streichholzrakete-ssr-2-steigflug" ] && [ ! -e "$fp/assets/footage/cam-big/orig.webm" ] && python3 "$ROOT/tools/ci/py/assets_checks/footage_get_range.py" "$fp" </dev/null
    then ok "footage get --offline: --range from the keyframe before it (stream-copied into Matroska, its first frame kept), conformed frame for frame (CFR at 30000/1001, keyframes ≤ 1 s, BT.709 tv, sound at 48 kHz); a WebM conformed to H.264 with the tags it lacked assumed; one record a clip folder; strict refuses BY-SA and --max-mb refuses before downloading; an id on record is exit 2"
    else bad "footage get (exits $rc:$rc2:$rc3:$rc4:$rc5): $(printf '%s | %s' "$a" "$b" | tail -c 600) $(cat "$t/e3" "$t/e4" "$t/e5" | tail -c 400)"; fi
    # an orig a get left behind is used again only when its mark says it is that file, whole: another file's (a --file
    # that failed after its download) is downloaded over, never registered as this one
    cu=https://upload.wikimedia.org/wikipedia/commons/8/88/SpaceX_CRS-35_launch_and_jellyfish_cloud.webm
    fq="$t/fq"; cp -R tools/assets/fixtures/footage/project "$fq"; mkdir -p "$fq/assets/footage/cam-x" "$fq/assets/footage/cam-y"
    cp "$fr/media/nasa-orig.mp4.bin" "$fq/assets/footage/cam-x/orig.webm"
    printf '{"file_url": "https://example.org/another.webm", "bytes": %s}\n' "$(wc -c < "$fr/media/nasa-orig.mp4.bin")" > "$fq/assets/footage/cam-x/.orig.json"
    cp "$fr/media/commons-crs35.webm.bin" "$fq/assets/footage/cam-y/orig.webm"
    printf '{"file_url": "%s", "bytes": %s}\n' "$cu" "$(wc -c < "$fr/media/commons-crs35.webm.bin")" > "$fq/assets/footage/cam-y/.orig.json"
    a=$(vh footage get "$fq" "commons:File:SpaceX CRS-35 launch and jellyfish cloud.webm" --id cam-x --offline "$fr" 2>&1); rc=$?
    b=$(vh footage get "$fq" "commons:File:SpaceX CRS-35 launch and jellyfish cloud.webm" --id cam-y --offline "$fr" 2>&1); rc2=$?
    if [ "$rc:$rc2" = "0:0" ] && case "$a|$b" in *"kept, not downloaded again"*"|"*) false ;; *"|"*"kept, not downloaded again"*) true ;; *) false ;; esac && python3 "$ROOT/tools/ci/py/assets_checks/footage_orig_reuse.py" "$fq" "$fr/media/commons-crs35.webm.bin" </dev/null
    then ok "footage get: an orig a get left behind is used again only when its mark names that file, whole; another file's is downloaded over, not registered as this one"
    else bad "footage get, an orig left behind (exits $rc:$rc2): $(printf '%s | %s' "$a" "$b" | tail -c 500)"; fi
    # --license / --license-url are the user's word over the site's record: on record as given, the note keeps what the
    # site said; an Archive rights text with no licence link is the uploader's own words (unknown); CJK titles get ids apart
    a=$(vh footage get "$fq" "commons:File:SpaceX CRS-35 launch and jellyfish cloud.webm" --id cam-z --license "CC BY 4.0" \
      --license-url https://creativecommons.org/licenses/by/4.0/ --offline "$fr" 2>&1); rc=$?
    if [ "$rc" = 0 ] && python3 "$ROOT/tools/ci/py/assets_checks/footage_license.py" "$fq" </dev/null
    then ok "footage get --license: on record as given, the site's own reading in the note; an Archive rights text with no licence link is unknown; two CJK titles get ids apart"
    else bad "footage get --license, judge, default_id (exit $rc): $(printf '%s' "$a" | tail -c 400)"; fi
    vh footage sync "$fp" cam-pad --group launch --c 1.0 --by "fixture" >/dev/null 2>&1; rc=$?
    a=$(vh footage sync "$fp" cam-crs --group launch --c 2.5 --k 2.5 2>&1); rc2=$?
    vh footage frames "$fp" cam-pad --film 0:2 --t0 1.0 >/dev/null 2>"$t/e1"; rc3=$?
    vh footage frames "$fp" cam-crs --film 0:2 --t0 1.0 >/dev/null 2>"$t/e2"; rc4=$?
    vh footage frames "$fp" cam-crs --film 0:2 --t0 1.0 --png --name crs-png >/dev/null 2>"$t/e3"; rc5=$?
    vh footage frames "$fp" cam-crs --film 0:3 --t0 1.0 >/dev/null 2>"$t/e4"; rc6=$?
    b=$(vh assets check "$fp" 2>&1)
    if [ "$rc:$rc2:$rc3:$rc4:$rc5:$rc6" = "0:0:0:0:0:1" ] && grep -q "fall outside cam-crs" "$t/e4" \
       && case "$a|$b" in *"cam-crs"*"s = 2.5·M + 2.5"*"cam-pad"*"s = 1·M + 1"*"|"*"pass (0 fail"*) true ;; *) false ;; esac && python3 "$ROOT/tools/ci/py/assets_checks/footage_sync_frames.py" "$fp" </dev/null
    then ok "footage sync and frames: s = k·M + c in clip.json, the record's hash taken again; frames named by film frame number, slow motion picking ⌊s·rate⌋ frame for frame; frames outside the clip are exit 1; each bake on record, derived from its clip; assets check passes"
    else bad "footage sync and frames (exits $rc:$rc2:$rc3:$rc4:$rc5:$rc6): $(printf '%s | %s' "$a" "$b" | tail -c 500) $(cat "$t/e1" "$t/e2" "$t/e3" "$t/e4" | tail -c 300)"; fi
    vh assets remove "$fp" crs-png.frames >/dev/null 2>&1; rm -rf "$fp/assets/frames/crs-png"
    a=$(vh render "$fp" --out "$fp/out/film.mp4" --workers 1 2>&1); rc=$?
    case "$rc:$a" in
      *"needs a headless Chrome"*) no_chrome "footage end to end (render, assets check, deliver's credits)" ;;
      0:*) a=$(vh assets check "$fp" 2>&1); rc=$?
        b=$(vh deliver "$fp/out/film.mp4" --psnr off 2>&1); rc2=$?
        case "$rc:$rc2|$a|$b" in "0:0|"*"121 files their pages loaded"*"pass (0 fail, 0 warn)"*"|"*"credits: 1 line(s) the licences ask for, 1 courtesy"*'- “SpaceX CRS-35 launch and jellyfish cloud”, The Eloquent Peasant, Wikimedia Commons'*"CC BY 4.0"*'- “Artemis II Launch from OSB II Balcony - Slo Mo”'*"NASA ("*)
            ok "footage end to end: two clips got offline, synced and baked; the page that loads their frames rendered; assets check finds every frame on record; deliver prints the CC BY credit and the NASA courtesy line once each (the frames credited through their clips)" ;;
          *) bad "footage end to end (exits $rc:$rc2): $(printf '%s | %s' "$a" "$b" | tail -c 700)" ;; esac ;;
      *) bad "footage end to end, render (exit $rc): $(printf '%s' "$a" | tail -c 500)" ;;
    esac
  else skip "footage get, sync and frames" "no ffmpeg with libx264 and libvpx"; fi
  # doctor --probe: the key-less sites from recordings (no key; an answer without the path footage reads fails); --only
  mkdir -p "$t/rec"
  printf '{"collection": {"items": [{"data": [{"nasa_id": "x"}]}]}}' > "$t/rec/nasa.json"; printf '{"query": {"search": []}}' > "$t/rec/commons.json"
  printf '{"v": 1, "responses": [{"url": "https://images-api.nasa.gov/search?q=Apollo%%2011&media_type=video&page_size=1", "status": 200, "body": "nasa.json"}, {"url": "https://commons.wikimedia.org/w/api.php?action=query&format=json&list=search&srsearch=Apollo%%2011&srnamespace=6&srlimit=1", "status": 200, "body": "commons.json"}]}' > "$t/rec/responses.json"
  a=$(python3 tools/doctor.py --json --probe --only nasa-images,wikimedia-commons --offline "$t/rec" 2>&1); rc=$?
  b=$(python3 tools/doctor.py --json --probe --only no-such-module --offline "$t/rec" 2>&1); rc2=$?
  if [ "$rc:$rc2" = "0:2" ] && python3 -c '
import json, sys
m = {x["name"]: x["probe"] for x in json.loads(sys.argv[1])["modules"]}
ok = (m["nasa-images"]["state"] == "ok" and "no key" in m["nasa-images"]["note"]
      and m["wikimedia-commons"]["state"] == "failed" and "no query.search in the answer" in m["wikimedia-commons"]["note"] and m["internet-archive"] is None and m["gemini"] is None)
sys.exit(0 if ok else 1)' "$a"
  then ok "doctor --probe: footage's sites answered from recordings with no key (an answer without the path footage reads fails); --only probes those alone, an unknown name is exit 2"
  else bad "doctor --probe, key-less (exits $rc:$rc2): $(printf '%s | %s' "$a" "$b" | tail -c 500)"; fi
  # HDR: after --tonemap, the conform's scale reads what zscale made (BT.709, tv), not the source's matrix again (that
  # once turned (93,100,192) into (86,103,192)); where ffmpeg has zscale, the clip's pixels are the tone map's own
  mkdir -p "$t/hdr"
  ffmpeg -v error -y -f lavfi -i "color=c=0x5d64c0:s=320x180:r=30:d=1" -c:v ffv1 \
    -vf "format=yuv420p10le,setparams=color_trc=smpte2084:color_primaries=bt2020:colorspace=bt2020nc:range=tv" "$t/hdr/orig.mkv"
  if a=$(python3 "$ROOT/tools/ci/py/assets_checks/footage_tonemap.py" "$t/hdr" </dev/null); then ok "footage --tonemap: the scale after the tone map reads BT.709 tv, not the HDR source's matrix$( [ "$a" = compared ] && echo '; the clip'"'"'s pixels are the tone map'"'"'s own' || echo ' (no zscale here, so the pixels are not compared)'); HDR without --tonemap is refused"
  else bad "footage --tonemap: $a"; fi
  # a download is the working clip as it is only when it is what a conform makes: H.264 High, and every GOP closed (an
  # open one's leading frames, shown before their keyframe, lean on the GOP before it: a cut there cannot decode them)
  for k in closed open main; do
    case $k in main) pr=main; xp="" ;; open) pr=high; xp=":open-gop=1" ;; *) pr=high; xp="" ;; esac
    ffmpeg -v error -y -f lavfi -i "testsrc2=s=160x90:r=30:d=2" -vf "format=yuv420p,setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709" \
      -c:v libx264 -profile:v "$pr" -x264-params "keyint=15:min-keyint=15:bframes=3:scenecut=0$xp" -movflags +faststart "$t/hdr/$k.mp4"
  done
  if a=$(python3 "$ROOT/tools/ci/py/assets_checks/footage_conform.py" "$t/hdr" </dev/null); then ok "footage: a download is kept as the working clip only when it is H.264 High with every GOP closed; an open GOP and a Main profile are conformed"
  else bad "footage, what is kept as it is: $a"; fi
  if a=$(python3 "$ROOT/tools/ci/py/assets_checks/download_max_mb.py" "$t/hdr" </dev/null); then ok "fetch.download: --max-mb holds when the server says no length too: stopped at the cap, nothing kept"
  else bad "fetch.download's cap without a Content-Length: $a"; fi
  rm -rf "$t"
}

image_checks() {   # bin/vh image (tools/assets/image.py) from the answer recorded live (gemini-nano-banana-2.1,
  # 2026-10-26: every field kept, its picture and thought signature replaced by small ones; the blocked one documented)
  # and a stand-in codex writing the events the real one wrote: the estimate and what a call cost by its usage; no
  # budget, or one it would go over, and nothing is called; a
  # dry run calls nothing; a picture on record (aigc, model, prompt, seed, inputs); a replay holds and spends nothing; a paid
  # call (a stand-in API on this machine) is held and settled as it was billed; --alpha cuts out the chroma green; codex on
  # the plan's quota holds no budget
  local t p r a b rc rc2 rc3 rc4 rc5 rc6
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); r="$t/r"; cp -R tools/assets/fixtures/image/responses "$r"
  if a=$(python3 "$ROOT/tools/ci/py/assets_checks/image_cost_estimate.py" </dev/null); then ok "image: the estimate (picture, references, prompt, thinking) and the cost by either API's usage; both answer shapes read, a blocked one says why; a key scrubbed from messages and never sent over http"
  else bad "image, prices and answers: $a"; fi
  if command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null; then
    p="$t/p"; mkdir -p "$p"; printf '# BRIEF\n\n## Spec\n- Output: 1920x1080, 30 fps\n- Assets: strict\n' > "$p/BRIEF.md"
    vh image gen "$p" --prompt "a yellow square on blue" --offline "$r" >/dev/null 2>"$t/e1"; rc=$?
    a=$(vh image gen "$p" --prompt "a yellow square on blue" --tier final --size 4K --dry-run 2>&1); rc2=$?
    printf -- '- Budget: $0.20\n' >> "$p/BRIEF.md"
    b=$(env -u GEMINI_API_KEY "$VH_BASH" "$ROOT/bin/vh" image gen "$p" --prompt "x" 2>&1); rc3=$?
    vh image gen "$p" --prompt "a yellow square on blue" --seed 7 --id sq --offline "$r" >/dev/null 2>"$t/e4"; rc4=$?
    if [ "$rc:$rc2:$rc3:$rc4" = "1:0:2:0" ] && grep -q "no budget" "$t/e1" && grep -qF 'write - Budget: $0.0487' "$t/e1" \
       && case "$a|$b" in *"4K 16:9: about \$0.2641"*"nothing called (--dry-run)"*"|"*"set GEMINI_API_KEY"*) true ;; *) false ;; esac \
       && [ ! -e "$p/assets/genimg/img-a-yellow-square-on" ] && python3 "$ROOT/tools/ci/py/assets_checks/image_gen_offline.py" "$p" </dev/null
    then ok "image gen --offline: no budget and nothing is called (with the line to write); --dry-run calls nothing; no key is exit 2 by its name; a picture on record (aigc, model, prompt file, seed), request.json without the key; a replay holds and spends nothing and says what a call would cost"
    else bad "image gen (exits $rc:$rc2:$rc3:$rc4): $(printf '%s | %s' "$a" "$b" | tail -c 500) $(cat "$t/e1" "$t/e4" | tail -c 300)"; fi
    python3 -c 'import json,sys; f=sys.argv[1]+"/responses.json"; d=json.load(open(f)); d["responses"][0]["body"]="answer-green.json"; json.dump(d, open(f, "w"))' "$r"
    vh image gen "$p" --prompt "a red sticker" --alpha --id sticker --offline "$r" >/dev/null 2>"$t/e1"; rc=$?
    a=$(vh image cutout "$p" assets/genimg/sticker/image.jpg --json 2>/dev/null); rc2=$?
    vh image cutout "$p" assets/genimg/sticker/image.jpg --id other >/dev/null 2>"$t/e3"; rc3=$?
    python3 -c 'import json,sys; f=sys.argv[1]+"/responses.json"; d=json.load(open(f)); d["responses"][0]["body"]="answer-blocked.json"; json.dump(d, open(f, "w"))' "$r"
    vh image gen "$p" --prompt "blocked" --id blocked --offline "$r" >/dev/null 2>"$t/e4"; rc4=$?
    python3 -c 'import json,sys; f=sys.argv[1]+"/responses.json"; d=json.load(open(f)); d["responses"][0]["body"]="answer-plain.json"; json.dump(d, open(f, "w"))' "$r"
    vh image gen "$p" --prompt "two" --n 2 --id two --offline "$r" >/dev/null 2>"$t/e5"; rc5=$?
    vh image gen "$p" --prompt "one too many" --n 5 --offline "$r" >/dev/null 2>"$t/e6"; rc6=$?
    if [ "$rc:$rc2:$rc3:$rc4:$rc5:$rc6" = "0:0:2:1:0:1" ] && grep -q "the request was blocked" "$t/e4" && grep -q "short" "$t/e6" \
       && [ ! -e "$p/assets/genimg/blocked/image.jpg" ] && [ -s "$p/assets/genimg/sticker/image.cutout-check.png" ] && [ -s "$p/assets/genimg/two/sheet.png" ] \
       && python3 "$ROOT/tools/ci/py/assets_checks/image_gen_alpha.py" "$p" "$a" </dev/null
    then ok "image gen --alpha: the chroma green measured and cut out (straight RGBA, a check on three grounds, on record and derived); cut out again, the same record; a blocked answer leaves no picture; --n 2 with a sheet; a call the budget cannot take is refused with the shortfall"
    else bad "image gen --alpha, blocked, --n (exits $rc:$rc2:$rc3:$rc4:$rc5:$rc6): $(printf '%s' "$a" | tail -c 300) $(cat "$t/e1" "$t/e3" "$t/e4" "$t/e5" "$t/e6" | tail -c 500)"; fi
    # a paid call, against a stand-in Interactions API on this machine (post_json takes http only there): held at the
    # estimate and settled by the answer's usage; a blocked answer by its usage too (its input); an error answer at 0; an
    # answer cut off after the request left keeps the estimate ("may have been billed"); a request that never left at 0
    if a=$(python3 "$ROOT/tools/ci/py/assets_checks/image_gen_paid_call.py" "$t" </dev/null); then ok "image gen, a paid call (a stand-in API on this machine): held, settled by the answer's usage; a blocked answer by its usage; an error answer and a request that never left at 0; an answer cut off keeps the estimate, said as maybe billed"
    else bad "image gen, settling a paid call: $a"; fi
    mkdir -p "$t/codex"
    a=$(PATH="$ROOT/tools/assets/fixtures/image/bin:$PATH" CODEX_HOME="$t/codex" FAKE_CODEX_PNG="$p/assets/genimg/sticker/image.cutout.png" vh image gen "$p" --prompt "a tile" --provider codex --alpha --id tile 2>&1); rc=$?
    PATH="$ROOT/tools/assets/fixtures/image/bin:$PATH" vh image gen "$p" --prompt "x" --provider codex --size 2K >/dev/null 2>&1; rc2=$?
    b=$(PATH="$ROOT/tools/assets/fixtures/image/bin:$PATH" CODEX_HOME="$t/codex" FAKE_CODEX_FAIL=1 vh image gen "$p" --prompt "y" --provider codex --id nomodel 2>&1); rc3=$?
    if [ "$rc:$rc2:$rc3" = "0:2:1" ] && case "$a" in *"made tile"*"the ChatGPT plan's quota"*) true ;; *) false ;; esac \
       && case "$b" in *"codex said: The 'some-model' model is not supported when using Codex with a ChatGPT account. [model_not_found]"*"a newer codex CLI may know it"*) true ;; *) false ;; esac \
       && ! grep -q '"nomodel"' "$p/assets/ledger.json" && python3 "$ROOT/tools/ci/py/assets_checks/image_gen_codex.py" "$p" </dev/null
    then ok "image gen --provider codex (a stand-in CLI): the picture found under CODEX_HOME by its thread, on record as AI-generated with no cost and no budget held; gemini's options refused; a turn that failed on its model is said in codex's own words, with what to change"
    else bad "image gen --provider codex (exits $rc:$rc2:$rc3): $(printf '%s | %s' "$a" "$b" | tail -c 600)"; fi
  else skip "image gen and cutout" "no ffmpeg"; fi
  rm -rf "$t"
}

library_checks() {   # the sound library (tools/audio/library.py: bin/vh sfx search|pick, bgm search|pick, sound add|list)
  # from Openverse's recorded answers, with sounds made by ffmpeg: results and their licence classes under either policy;
  # a pack registered where it is (a copy skipped); a pick from the library and from Openverse into the project (takes
  # named _a, the site's credit line verbatim, strict refusing NC before a download); bgm cut on a downbeat of the grid
  local t r l p a b rc rc2 rc3 rc4 rc5 rc6
  if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then skip "sound library (sfx|bgm search and pick, sound add)" "no ffmpeg"; return; fi
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); r="$t/r"; l="$t/lib"; p="$t/p"; cp -R tools/audio/fixtures/library/responses "$r"; mkdir -p "$r/media" "$p" "$t/q" "$t/pack/doors"
  for id in eab8a6e2 f340c2c6 aec0904a e8978d57; do ffmpeg -v error -y -f lavfi -i "sine=f=440:r=44100:d=0.8" -f wav "$r/media/$id.bin"; done
  ffmpeg -v error -y -f lavfi -i "sine=f=220:r=44100:d=20" -ac 2 -f wav "$r/media/5f7af4b0.bin"
  ffmpeg -v error -y -f lavfi -i "sine=f=300:r=48000:d=0.6" "$t/pack/doors/wood_door_close.wav"
  ffmpeg -v error -y -f lavfi -i "sine=f=500:r=48000:d=0.9" "$t/pack/doors/metal_door_slam.wav"
  cp "$t/pack/doors/wood_door_close.wav" "$t/pack/wood_copy.wav"   # the same bytes, after doors/ in path order: skipped
  printf '# BRIEF\n\n## Spec\n- Assets: strict\n- Language: en\n' > "$p/BRIEF.md"; printf '# BRIEF\n\n## Spec\n- Assets: record\n' > "$t/q/BRIEF.md"
  lv() { OVH_SOUND_LIB="$l" vh "$@"; }
  a=$(lv sfx search whoosh --top 5 --project "$p" --offline "$r" --json 2>/dev/null); rc=$?
  b=$(lv sfx search whoosh --top 6 --where openverse --project "$t/q" --offline "$r" --json 2>/dev/null); rc2=$?
  lv sound add "$t/pack" --source kenney --license "CC0 1.0" >"$t/o3" 2>&1; rc3=$?
  lv sound add "$t/pack/doors" --source kenney --license "CC0 1.0" >"$t/o4" 2>&1; rc4=$?
  c=$(lv sfx search "door close" --where library --dur 0.5-1 --json 2>/dev/null); rc5=$?
  if [ "$rc:$rc2:$rc3:$rc4:$rc5" = "0:0:0:0:0" ] && grep -q "2 file(s) into" "$t/o3" && grep -q "1 on record already" "$t/o3" && grep -q "0 file(s) into.*2 on record already" "$t/o4" \
     && python3 "$ROOT/tools/ci/py/assets_checks/sfx_search_licences.py" "$a" "$b" "$c" "$l" </dev/null
  then ok "sfx search: Openverse's results with their licence classes (strict asks for CC0 and CC BY; record takes NC and says so); sound add registers a pack where it is, one record a file, a copy skipped; the library found by name and tag first, --dur kept"
  else bad "sfx search, sound add (exits $rc:$rc2:$rc3:$rc4:$rc5): $(printf '%s | %s' "$a" "$c" | tail -c 400) $(cat "$t/o3" "$t/o4" | tail -c 300)"; fi
  lv sfx search whoosh --top 5 --project "$p" --offline "$r" >/dev/null 2>&1
  lv sfx pick "$p" openverse:eab8a6e2 --as whoosh --offline "$r" >/dev/null 2>"$t/e1"; rc=$?
  lv sfx pick "$p" openverse:f340c2c6 --as whoosh --offline "$r" >/dev/null 2>"$t/e2"; rc2=$?
  lv sfx pick "$p" lib:kenney-wood_door_close --as door --used-by S03 >/dev/null 2>"$t/e3"; rc3=$?
  lv sfx search whoosh --top 6 --where openverse --project "$t/q" --offline "$r" >/dev/null 2>&1
  lv sfx pick "$p" openverse:e8978d57 --as hit --offline "$r" >/dev/null 2>"$t/e4"; rc4=$?
  lv bgm search "calm piano" --top 4 --offline "$r" >/dev/null 2>&1
  lv bgm pick "$p" openverse:5f7af4b0 --len 9 --fade 1 --beats tools/audio/fixtures/library/grid.beats.json --offline "$r" >/dev/null 2>"$t/e5"; rc5=$?
  lv bgm pick "$p" openverse:5f7af4b0 --as bed --len 7.3 --no-beats --offline "$r" >/dev/null 2>"$t/e6"; rc6=$?
  a=$(vh assets credits "$p" --lang en 2>/dev/null); b=$(vh assets check "$p" 2>&1)
  if [ "$rc:$rc2:$rc3:$rc4:$rc5:$rc6" = "0:0:0:1:0:0" ] && grep -q "cc-by-nc: Assets: strict (BRIEF) does not take it: nothing downloaded" "$t/e4" \
     && ! compgen -G "$l/sfx/openverse/e8978d57-*" >/dev/null && case "$a|$b" in *'"whoosh motron very low.wav" by melissapons is licensed under CC BY 4.0'*'"Intro" by zero-project is licensed under CC BY 3.0'*"|"*"pass (0 fail"*) true ;; *) false ;; esac \
     && python3 "$ROOT/tools/ci/py/assets_checks/sfx_bgm_pick.py" "$p" "$l" </dev/null
  then ok "sfx and bgm pick: an Openverse item into the library first, then the project at 48 kHz (a second take named _a), on record with the site's credit line verbatim (none for CC0); a library pick keeps its source; strict refuses NC before a download; bgm cut on the grid's last downbeat before --len with its beats up to the cut, or at --len with --no-beats; credits and check pass"
  else bad "sfx and bgm pick (exits $rc:$rc2:$rc3:$rc4:$rc5:$rc6): $(printf '%s | %s' "$a" "$b" | tail -c 500) $(cat "$t/e1" "$t/e2" "$t/e3" "$t/e4" "$t/e5" "$t/e6" | tail -c 500)"; fi
  # the hit point: an effect with 300 ms of silence before it is on record with where it hits (added, then picked); placed at
  # t = 1 s its peak lands within a frame of 1 s, not 300 ms late; "hit": 0 starts it on its t
  mkdir -p "$t/late"; ffmpeg -v error -y -f lavfi -i "anullsrc=r=44100:cl=mono:d=0.3" -f lavfi -i "sine=f=880:r=44100:d=0.4,afade=t=out:st=0.02:d=0.38" \
    -filter_complex "[0][1]concat=n=2:v=0:a=1" "$t/late/late_hit.wav"
  lv sound add "$t/late" --source own --class own --kind sfx >/dev/null 2>&1; rc=$?
  lv sfx pick "$p" lib:own-late_hit --as late >/dev/null 2>&1; rc2=$?
  printf '[{"t": 1.0, "sfx": "%s"}, {"t": 2.0, "sfx": "%s", "hit": 0}]\n' "$p/audio/sfx/late.wav" "$p/audio/sfx/late.wav" > "$p/ev.json"
  vh sfx place "$p/ev.json" "$p/out.wav" 3 >/dev/null 2>"$t/e7"; rc3=$?
  if [ "$rc:$rc2:$rc3" = 0:0:0 ] && a=$(python3 "$ROOT/tools/ci/py/assets_checks/sfx_hit_point.py" "$p" "$l" </dev/null 2>&1)
  then ok "sound add and sfx pick keep an effect's hit point (the middle of its loudest 50 ms); sfx place lands it on t (300 ms of silence before it: its peak within a frame of t), and \"hit\": 0 starts it on t"
  else bad "an effect's hit point (exits $rc:$rc2:$rc3): ${a:-} $(tail -c 300 "$t/e7")"; fi
  # an ambience recording (a name with rain in it) starts on its t: a bed whose loudest moment is 1 s in, placed at t = 0, keeps
  # its first second; the same file as a hero ("role": "hero") lands that moment on t
  ffmpeg -v error -y -f lavfi -i "anoisesrc=d=1:c=pink:r=44100:a=0.02:seed=3" -f lavfi -i "sine=f=1000:r=44100:d=0.2,afade=t=out:st=0:d=0.2" \
    -f lavfi -i "anoisesrc=d=0.8:c=pink:r=44100:a=0.02:seed=4" -filter_complex "[1]volume=0.5[b];[0][b][2]concat=n=3:v=0:a=1" "$t/late/rain_bed.wav"
  printf '[{"t": 0, "sfx": "%s"}]\n' "$t/late/rain_bed.wav" > "$t/bed.json"; printf '[{"t": 1.5, "sfx": "%s", "role": "hero"}]\n' "$t/late/rain_bed.wav" > "$t/hero.json"
  vh sfx place "$t/bed.json" "$t/bed.wav" 3 >/dev/null 2>"$t/e8"; rc=$?; vh sfx place "$t/hero.json" "$t/hero.wav" 3 >/dev/null 2>>"$t/e8"; rc2=$?
  if [ "$rc:$rc2" = 0:0 ] && a=$(python3 "$ROOT/tools/ci/py/assets_checks/sfx_ambience_start.py" "$t/bed.wav" "$t/hero.wav" </dev/null 2>&1)
  then ok "sfx place: an ambience recording (rain) starts on its t, its loudest moment 1 s in kept where it is; the same file as a hero lands that moment on t"
  else bad "an ambience recording's start (exits $rc:$rc2): ${a:-} $(tail -c 300 "$t/e8")"; fi
  a=$(vh sfx lib "$t/builtin" 2>&1); rc=$?; b=$(vh sfx search -h 2>&1); rc2=$?
  mkdir -p "$t/rec"; printf '{"results": [{"id": "x"}]}' > "$t/rec/ov.json"
  printf '{"v": 1, "responses": [{"url": "https://api.openverse.org/v1/audio/?q=whoosh&source=freesound&license=cc0&page_size=1", "status": 200, "body": "ov.json"}]}' > "$t/rec/responses.json"
  c=$(python3 tools/doctor.py --json --probe --only openverse --offline "$t/rec" 2>&1); rc3=$?
  if [ "$rc:$rc2:$rc3" = "0:0:0" ] && [ -f "$t/builtin/sfx-lib.json" ] && case "$a|$b" in *"21 SFX"*"|"*"usage: bin/vh sfx search"*) true ;; *) false ;; esac \
     && python3 -c 'import json,sys; m={x["name"]: x["probe"] for x in json.loads(sys.argv[1])["modules"]}; sys.exit(0 if m["openverse"]["state"] == "ok" and m["gemini"] is None else 1)' "$c"
  then ok "sfx: the built-in library and its old subcommands as before beside search and pick; doctor --probe asks Openverse with no key (from a recording)"
  else bad "sfx old and new, openverse probe (exits $rc:$rc2:$rc3): $(printf '%s | %s | %s' "$a" "$b" "$c" | tail -c 400)"; fi
  # a link in a search's answer is other people's data: only http(s) is taken (urllib would read a file:// one off this
  # machine), and no more than the cap, also from a server that says no length
  if a=$(python3 "$ROOT/tools/ci/py/assets_checks/pick_link_safety.py" "$t" </dev/null); then ok "sfx|bgm pick: only an http(s) link from a search's answer is taken (no file://), and no more than the cap, also with no length said"
  else bad "the library's downloads: $a"; fi
  rm -rf "$t"
}

lyria_checks() {   # bin/vh music --provider lyria (tools/audio/lyria.py) from answers in the documented shape and one
  # recorded live (lyria-3-clip-preview, 2026-10-26: every field kept, its 30 s of MP3 replaced by 0.5 s of tone): no
  # budget and nothing is called; a dry run calls nothing; no key is said by its name; a track on record (the answer as it
  # came and the 48 kHz WAV made from it), its price held and settled, the length and the instrumental asked for in words;
  # a blocked answer settles at 0 and leaves no track; the recorded clip read as it came (text and audio in two steps)
  local t r p a b rc rc2 rc3 rc4 rc5 rc6 rc7
  if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then skip "music --provider lyria" "no ffmpeg"; return; fi
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); r="$t/r"; p="$t/p"; cp -R tools/audio/fixtures/lyria/responses "$r"; mkdir -p "$p"
  printf '# BRIEF\n\n## Spec\n- Assets: strict\n- Language: en\n' > "$p/BRIEF.md"
  vh music --provider lyria "$p" --prompt "calm piano" --offline "$r" --no-beats >/dev/null 2>"$t/e1"; rc=$?
  a=$(vh music --provider lyria "$p" --prompt "calm piano" --dry-run 2>&1); rc2=$?
  printf -- '- Budget: $0.10\n' >> "$p/BRIEF.md"
  b=$(env -u GEMINI_API_KEY "$VH_BASH" "$ROOT/bin/vh" music --provider lyria "$p" --prompt "x" 2>&1); rc3=$?
  vh music --provider lyria "$p" --prompt "calm piano for an explainer" --len 30 --instrumental --no-beats --offline "$r" >/dev/null 2>"$t/e4"; rc4=$?
  python3 -c 'import json,sys; f=sys.argv[1]+"/responses.json"; d=json.load(open(f)); d["responses"][0]["body"]="answer-blocked.json"; json.dump(d, open(f, "w"))' "$r"
  printf -- '- Budget: $1\n' >> "$p/BRIEF.md"; sed 's/^- Budget: \$0.10$//' "$p/BRIEF.md" > "$t/b" && mv "$t/b" "$p/BRIEF.md"
  vh music --provider lyria "$p" --prompt "in the voice of a famous singer" --as other --no-beats --offline "$r" >/dev/null 2>"$t/e5"; rc5=$?
  vh music --provider lyria "$p" --prompt "again" --no-beats --offline "$r" >/dev/null 2>"$t/e6"; rc6=$?
  python3 -c 'import json,sys; f=sys.argv[1]+"/responses.json"; d=json.load(open(f)); d["responses"][0]["body"]="answer-clip.json"; json.dump(d, open(f, "w"))' "$r"
  vh music --provider lyria "$p" --model lyria-3-clip-preview --prompt "a calm, warm acoustic guitar piece" --instrumental --as clip --id clip --no-beats --offline "$r" >/dev/null 2>"$t/e7"; rc7=$?
  if [ "$rc:$rc2:$rc3:$rc4:$rc5:$rc6:$rc7" = "1:0:2:0:1:2:0" ] && grep -qF 'write - Budget: $0.08' "$t/e1" && grep -q "a named artist's voice" "$t/e5" && grep -q "audio/music.wav is there already" "$t/e6" \
     && case "$a|$b" in *'lyria-3.5, $0.08 a track'*"nothing called (--dry-run)"*"|"*"set GEMINI_API_KEY"*) true ;; *) false ;; esac \
     && [ ! -e "$p/audio/other.wav" ] && python3 "$ROOT/tools/ci/py/assets_checks/lyria_offline.py" "$p" </dev/null
  then ok "music --provider lyria --offline: no budget and nothing is called; --dry-run calls nothing; no key is exit 2 by its name; the track on record as AI-generated with the 48 kHz WAV made from it, a replay holding and spending nothing, length and instrumental asked in words; a blocked answer leaves no track; a name taken is exit 2; the answer recorded from lyria-3-clip-preview read as it came (MP3, text and audio in two steps)"
  else bad "music --provider lyria (exits $rc:$rc2:$rc3:$rc4:$rc5:$rc6:$rc7): $(printf '%s | %s' "$a" "$b" | tail -c 400) $(cat "$t/e1" "$t/e4" "$t/e5" "$t/e6" "$t/e7" | tail -c 500)"; fi
  # a paid call against a stand-in Interactions API on this machine: held and settled at the model's price per track (the
  # clip's, the whole track's); a blocked answer made no track (0); an error answer at 0; an answer cut off keeps the price
  if a=$(python3 "$ROOT/tools/ci/py/assets_checks/lyria_paid_call.py" "$t" </dev/null); then ok "music --provider lyria, a paid call (a stand-in API on this machine): settled at the model's price per track (\$0.08 whole, \$0.04 the clip); a blocked answer and an error answer at 0; an answer cut off keeps the price, said as maybe billed"
  else bad "music --provider lyria, settling a paid call: $a"; fi
  rm -rf "$t"
}

sound_tools_checks() {   # check's loudness (tools/loudcheck.py), qa --listen and --picture (tools/audio/listen.py), and
  # beats --check's judgement (offbeat and verdict in tools/audio/beats.py, numpy only: the kicks themselves need librosa)
  local t p a b c rc rc2 rc3
  if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then skip "check's loudness, qa --listen, beats --check" "no ffmpeg"; return; fi
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  # lavfi's sine is at 1/8 of full scale (−21.07 LUFS at 1 kHz): +7.07 dB is −14 LUFS, −11 dB about −32
  ffmpeg -v error -y -f lavfi -i color=c=gray:s=160x90:r=30 -f lavfi -i "sine=f=1000:r=48000,volume=7.07dB" -t 4 -c:v libx264 -pix_fmt yuv420p -c:a aac -b:a 192k -shortest "$t/ok.mp4"
  ffmpeg -v error -y -f lavfi -i color=c=gray:s=160x90:r=30 -f lavfi -i "sine=f=1000:r=48000,volume=-11dB" -t 4 -c:v libx264 -pix_fmt yuv420p -c:a aac -b:a 192k -shortest "$t/quiet.mp4"
  ffmpeg -v error -y -f lavfi -i color=c=gray:s=160x90:r=30 -t 4 -c:v libx264 -pix_fmt yuv420p "$t/silent.mp4"
  a=$(python3 tools/loudcheck.py "$t/ok.mp4" --json "$t/ok.json"); rc=$?
  b=$(python3 tools/loudcheck.py "$t/quiet.mp4" --json "$t/quiet.json"); rc2=$?
  c=$(python3 tools/loudcheck.py "$t/silent.mp4" --json "$t/silent.json"); rc3=$?
  if [ "$rc:$rc2:$rc3" = "0:0:0" ] && case "$a|$b|$c" in "loudness: -14.0 LUFS integrated"*"|WARN loudness: -32."*"quieter than asked"*"|loudness: no sound"*) true ;; *) false ;; esac \
     && python3 "$ROOT/tools/ci/py/assets_checks/check_loudness.py" "$t" </dev/null
  then ok "check's loudness: a film's sound measured as uploaded (ebur128): on the mix's −14 LUFS it is info, a quiet one a warning saying what to do, a silent film nothing; a finding of its own in the check record"
  else bad "check's loudness (exits $rc:$rc2:$rc3): $a | $b | $c"; fi
  # the target is what the film was mixed to: bin/vh mix keeps lufs= and tp= in its record (<out>.mix.json); a film mixed
  # to −16 is on target, read from that record; an older record's arguments say it too; else the BRIEF's Loudness line
  ffmpeg -v error -y -f lavfi -i color=c=gray:s=160x90:r=30 -f lavfi -i "sine=f=1000:r=48000,volume=5.07dB" -t 4 -c:v libx264 -pix_fmt yuv420p -c:a aac -b:a 192k -shortest "$t/m16.mp4"
  ffmpeg -v error -y -f lavfi -i "sine=f=440:r=48000:d=3" "$t/voice.wav"
  for d in rec old brief; do mkdir -p "$t/$d/audio"; printf '# BRIEF\n\n## Spec\n- Language: en\n' > "$t/$d/BRIEF.md"; done
  printf -- '- Loudness: -16 LUFS\n' >> "$t/brief/BRIEF.md"
  printf '{"version": 1, "status": "complete", "args": ["voice=v.wav", "lufs=-16"]}\n' > "$t/old/audio/mix.wav.mix.json"
  vh mix "$t/rec/audio/mix.wav" voice="$t/voice.wav" lufs=-16 >/dev/null 2>&1; rc=$?
  a=$(python3 tools/loudcheck.py "$t/m16.mp4" --project "$t/rec"); rc2=$?
  b=$(python3 tools/loudcheck.py "$t/m16.mp4" --project "$t/old"); rc3=$?
  c=$(python3 tools/loudcheck.py "$t/m16.mp4" --project "$t/brief"); rc4=$?
  d=$(python3 tools/loudcheck.py "$t/m16.mp4"); rc5=$?
  if [ "$rc:$rc2:$rc3:$rc4:$rc5" = "0:0:0:0:0" ] && python3 -c 'import json,sys; t=json.load(open(sys.argv[1])).get("target"); sys.exit(0 if t == {"lufs": -16.0, "tp": -1.5} else 1)' "$t/rec/audio/mix.wav.mix.json" \
     && case "$a|$b|$c|$d" in "loudness: -16."*"target -16 ±1"*"audio/mix.wav.mix.json)|loudness: -16."*"target -16 ±1"*"audio/mix.wav.mix.json)|loudness: -16."*"target -16 ±1"*"BRIEF.md)|WARN loudness: -16."*"target -14 ±1"*) true ;; *) false ;; esac
  then ok "check's loudness: the target is what the film was mixed to: bin/vh mix keeps lufs= and tp= in its record, read back (an older record by its arguments), else the BRIEF's Loudness line, else −14"
  else bad "check's loudness target (exits $rc:$rc2:$rc3:$rc4:$rc5): $a | $b | $c | $d"; fi
  p="$t/p"; mkdir -p "$p/audio/stems" "$p/out/review"; printf '# BRIEF\n\n## Spec\n- Language: en\n' > "$p/BRIEF.md"
  printf '{"gate": "3", "summary": "draft", "decisions": [], "assets": [{"path": "audio/mix.wav", "caption": "the mix"}]}' > "$p/out/review/gate-3.json"
  if uv run -q --no-project --with numpy python "$ROOT/tools/ci/py/assets_checks/qa_listen_stems.py" "$p" </dev/null
  then
    a=$(vh qa "$p/audio/mix.wav" "$p/audio/music.beats.json" "$p/audio/events.json" --listen 5 --stems "$p/audio/stems" --gate 3 --picture "$p/out/sound.png" --json 2>/dev/null); rc=$?
    if [ $rc = 0 ] && [ -s "$p/out/sound.png" ] && python3 "$ROOT/tools/ci/py/assets_checks/qa_listen_picks.py" "$p" "$a" </dev/null
    then ok "qa --listen: the weakest line (by the stems), the loudest hit (the AAC risk folded into it), the biggest turn, the ending and one more weak line, 6 s each; into the gate's listen and assets; --picture draws the sound"
    else bad "qa --listen (exit $rc): $(printf '%s' "$a" | tail -c 600)"; fi
  else skip "qa --listen" "uv cannot run numpy here"; fi
  if a=$(uv run -q --no-project --with numpy --with scipy python "$ROOT/tools/ci/py/assets_checks/beats_check_grid.py" 2>&1 </dev/null); then ok "beats --check: kicks on the grid are on the beat; half a beat off is the off-beat with the shift to make; another steady offset says how much; too few kicks, or ones that agree on nothing, say nothing"
  else bad "beats --check's judgement: $a"; fi
  rm -rf "$t"
}

assets_checks() {   # the asset ledger (tools/assets): the record and its fixtures, the licence table, the ledger's writes on a
  # copy of the fixture project, the budget, a download from recorded responses (no network), the credits, and end to end
  # with a render (bin/vh render's .render.json against the ledger, status, the review page, deliver, patch)
  local t p q e x a b c d rc rc2 rc3 rc4 rc5 r1 r2 r3 r4 r5 tone
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  # the validator takes every valid record and the fixture ledger, and refuses every invalid one; JSON Schema agrees
  if a=$(python3 "$ROOT/tools/ci/py/assets_checks/record_validator.py" </dev/null); then ok "assets: the record's validator takes the valid fixtures and the fixture ledger, and refuses each invalid one"
  else bad "assets: the record validator on tools/assets/fixtures: $a"; fi
  if command -v uv >/dev/null 2>&1; then
    if a=$(uv run -q --no-project --with "jsonschema==4.25.1" python "$ROOT/tools/ci/py/assets_checks/asset_schema_vs_jsonschema.py" 2>&1 </dev/null); then ok "assets: asset.schema.json is a valid JSON Schema and agrees with the validator on every fixture"
    else bad "assets: JSON Schema on the fixtures: $(printf '%s' "$a" | tail -c 600)"; fi
  else skip "assets: the JSON Schema check" "no uv"; fi
  if a=$(python3 "$ROOT/tools/ci/py/assets_checks/licence_table.py" </dev/null); then ok "assets: the licence table classifies its $a lines (CC by name, legal name, code and deed; PD, permissive, agreements, own, generated; anything else unknown)"
  else bad "assets: the licence table: $a"; fi
  # the ledger's writes on a copy of the fixture project; its generated clip from before v1 gets its bytes here (no video in git)
  p="$t/p"; cp -R tools/assets/fixtures/project "$p"; printf 'fixture clip\n' > "$p/assets/genclips/gc-0001/clip.mp4"
  a=$(vh assets check "$p" 2>&1); rc=$?
  b=$(vh assets check "$p" --policy strict 2>&1); rc2=$?
  case "$rc:$rc2|$a|$b" in "0:1|"*"6 record(s) in assets/ledger.json and 1 from generated clips' ledgers"*"! loop"*"non-commercial (taken: Assets: record)"*"pass (0 fail, 1 warn)"*"|"*"✗ loop"*"fail (1 fail"*)
      ok "assets check: a project's records and a generated clip's ledger from before v1, read as it is; NC listed under Assets: record, failed under strict" ;;
    *) bad "assets check on the fixture (exit $rc, $rc2): $a | $b" ;; esac
  printf 'x' > "$p/assets/img/new.png"
  vh assets add "$p" "$p/assets/img/new.png" >/dev/null 2>"$t/e1"; r1=$?
  vh assets add "$p" "$p/assets/img/new.png" --license "CC BY-SA 4.0" --source-url https://example.org/new --author Someone --cost '$0.25' >"$t/o2" 2>&1; r2=$?
  vh assets add "$p" "$p/assets/img/new.png" --license own >/dev/null 2>"$t/e3"; r3=$?
  vh assets add "$p" "$p/assets/img/new.png" --update --class own >"$t/o4" 2>&1; r4=$?
  vh assets remove "$p" loop --why "a CC0 loop instead" >/dev/null 2>&1; r5=$?
  vh assets remove "$p" gc-0001 >/dev/null 2>&1; r6=$?
  printf 'y' > "$p/assets/img/again.png"; vh assets add "$p" "$p/assets/img/again.png" --class own --id loop >/dev/null 2>"$t/e7"; r7=$?
  printf 'more' >> "$p/assets/sfx/knock.wav"; rm "$p/assets/frames/f0002.png"
  a=$(vh assets check "$p" --json 2>/dev/null); rc=$?
  if [ "$r1:$r2:$r3:$r4:$r5:$r6:$r7:$rc" = "2:0:2:0:0:0:2:1" ] && grep -q "where it came from is not said" "$t/e1" && grep -q "on record already as new" "$t/e3" \
     && grep -q "the id loop is taken" "$t/e7" && grep -q 'spent $0.79 of $1.00' "$t/o2" && grep -q "updated new" "$t/o4" \
     && python3 "$ROOT/tools/ci/py/assets_checks/assets_add_remove.py" "$p" "$a" </dev/null
  then ok "assets add and remove: where it came from is required, a path or an id on record is refused (ids never reused), --update keeps the rest, a cost goes into spend.jsonl, a removed record stays (a clip's from before v1 moved in); check fails a changed file and a changed folder"
  else bad "assets add/remove (exits $r1:$r2:$r3:$r4:$r5:$r6:$r7:$rc): $(cat "$t/e1" "$t/e3" "$t/e7" "$t/o2" "$t/o4" | tail -c 600)"; fi
  # the ledger's edges: a class that is no string and an entry that is no object are findings, not tracebacks; a file
  # made from another keeps its licence; a path is found from here or in the project; a URL keeps no secret; a cost that
  # cannot be written is exit 1
  q="$t/q"; cp -R tools/assets/fixtures/project "$q"; printf 'fixture clip\n' > "$q/assets/genclips/gc-0001/clip.mp4"
  cp "$q/assets/music/loop.wav" "$q/assets/music/loop-cut.wav"
  python3 "$ROOT/tools/ci/py/assets_checks/ledger_made_invalid.py" "$q" </dev/null
  a=$(vh assets check "$q" 2>&1); rc=$?
  b=$(vh assets list "$q" 2>&1; vh assets credits "$q" 2>&1); rc2=$?
  printf 'x' > "$q/assets/img/far.png"
  c=$(cd "$t" && "$VH_BASH" "$ROOT/bin/vh" assets add "$q" assets/img/far.png --class own --source-url 'https://u:p@example.org/page?sig=secret#x' 2>&1); rc3=$?
  d=$(vh assets add "$q" 'https://example.org/files/tone.wav?token=secret' --license CC0 --offline tools/assets/fixtures/responses 2>&1); rc4=$?
  rm -f "$q/assets/spend.jsonl"; mkdir "$q/assets/spend.jsonl"; printf 'y' > "$q/assets/img/paid.png"
  e=$(vh assets add "$q" "$q/assets/img/paid.png" --class managed --origin purchased --cost '$2' 2>&1); rc5=$?
  if [ "$rc:$rc2:$rc3:$rc4:$rc5" = "1:0:0:1:1" ] && ! printf '%s' "$a$b$c$d$e" | grep -q 'Traceback\|secret\|u:p@' \
     && case "$a" in *"grey-square"*"license.class is not one of"*) true ;; *) false ;; esac \
     && case "$a" in *"assets[5] is not a record"*) true ;; *) false ;; esac \
     && case "$a" in *"hero"*"derived_from names nothing-by-this-id"*) true ;; *) false ;; esac \
     && case "$a" in *"loop-cut"*"made from loop (cc-by-nc) but on record as own"*) true ;; *) false ;; esac \
     && grep -q '"url": "https://example.org/page?sig=…#…"' "$q/assets/ledger.json" \
     && case "$e" in *"paid is on record, but its cost could not go into assets/spend.jsonl"*) true ;; *) false ;; esac
  then ok "assets: a class that is no string and an entry that is no object are findings (no traceback); a file made from another keeps its licence; a path is found in the project too; URLs keep no secret; a cost that cannot be written is exit 1"
  else bad "assets edges (exits $rc:$rc2:$rc3:$rc4:$rc5): $(printf '%s | %s | %s | %s | %s' "$a" "$b" "$c" "$d" "$e" | tail -c 900)"; fi
  if a=$(python3 "$ROOT/tools/ci/py/assets_checks/record_url_credential.py" </dev/null) && [ -z "$a" ]; then ok "assets: Record refuses a URL that carries a credential, before it opens anything"
  else bad "assets Record: $a"; fi
  # the budget: the BRIEF's line, else LOCAL.md's 默认预算 (one line each: an empty Budget is not the line below it);
  # amounts with their currency, one a currency, never guessed; spent per currency (spend.jsonl, a clip's cost_usd from
  # before v1); a hold over it, in a currency it lacks, or with no budget is refused, and two at once cannot both pass
  cp -R tools/assets/fixtures/project "$t/b"
  if a=$(OVH_LOCAL_MD="$t/LOCAL.md" python3 "$ROOT/tools/ci/py/assets_checks/assets_budget.py" "$t/b" "$t/LOCAL.md" </dev/null); then ok "assets budget: the BRIEF's Budget, else LOCAL.md's 默认预算, one line each; amounts need a currency, one a currency, \$1,000 is a thousand, 不限 no cap; a hold over it says how much is short, two at once cannot both pass, an exception counts its estimate; ledger.add records only what the log lacks"
  else bad "assets budget: $a"; fi
  # a download from recorded responses (fetch.Replay, no network): whole, resumed from a .part, a server that ignores
  # ranges, a 404, a sha256 that does not match, a rate cap; and add <url> --offline registers what it got
  tone=5fce37f3129150ce7ec3939b54016d9c1fd01364e27b0a788dc634064aec76b1
  if a=$(python3 "$ROOT/tools/ci/py/assets_checks/download_replay.py" "$t/dl" "$tone" </dev/null); then ok "assets download from recorded responses: whole, resumed with Range, over a server that ignores ranges, a complete .part; 404, unrecorded and sha256 mismatch fail with nothing left; a rate cap; get_json"
  else bad "assets download (tools/assets/fetch.py): $a"; fi
  # stand-in servers, no network: get_json tries again after no answer, a 503 or a 429 (1, 2, 4 s apart, counted here, not
  # slept), never after a 404; a download resumed against a file that changed on the server since its .part began (the
  # length a 206 gives is not the one kept beside the part) starts over and says why, in the same run or the next
  if a=$(python3 "$ROOT/tools/ci/py/assets_checks/fetch_retries.py" "$t/dl2" </dev/null 2>&1); then ok "fetch: get_json tries again after no answer, a 503 or a 429 (1, 2, 4 s), not after a 404; a resumed download whose file changed on the server starts over and says so, in one run or the next; the same file still resumes"
  else bad "fetch's tries and resumes: $a"; fi
  a=$(vh assets add "$p" https://example.org/files/tone.wav --license "CC0" --title Tone --offline tools/assets/fixtures/responses --sha256 "$tone" --to assets/sfx/tone.wav 2>&1); rc=$?
  b=$(vh assets add "$p" https://example.org/files/missing.wav --license CC0 --offline tools/assets/fixtures/responses 2>&1); rc2=$?
  if [ "$rc:$rc2" = "0:1" ] && [ ! -e "$p/assets/missing.wav" ] && python3 "$ROOT/tools/ci/py/assets_checks/assets_add_url.py" "$p" </dev/null
  then ok "assets add <url> --offline: downloaded from the recording, then registered (origin download, the URL, the day); a 404 is exit 1 with nothing left"
  else bad "assets add <url> (exit $rc, $rc2): $a | $b"; fi
  # credits: the BY lines with their author, source and deed; public domain as courtesy; the AI notice counts what is generated
  cp -R tools/assets/fixtures/project "$t/c"
  a=$(vh assets credits "$t/c" --lang zh 2>/dev/null); b=$(vh assets credits "$t/c" --json 2>/dev/null); rc=$?
  case "$a" in *"素材署名"*"《Knock》，Fixture Author，example-sounds（https://example.org/sounds/knock），CC BY 4.0（https://creativecommons.org/licenses/by/4.0/）"*"致谢"*"《A grey square》"*"AI 生成内容"*"图片 1 件、视频 1 件"*)
      if [ $rc = 0 ] && python3 -c 'import json,sys; c=json.loads(sys.argv[1]); sys.exit(0 if c["lang"]=="en" and c["aigc"]["count"]==2 and [x["id"] for x in c["required"]]==["knock","loop"] and [x["id"] for x in c["courtesy"]]==["grey-square"] and not c["missing"] else 1)' "$b"
      then ok "assets credits: the lines a licence asks for (title, author, source, licence and their pages), courtesy for public domain, the AI-content notice with what it covers; --json; the BRIEF's language"
      else bad "assets credits --json: $b"; fi ;;
    *) bad "assets credits: $a" ;; esac
  # what to paste has no word for the publisher (that goes to stderr); lines become one only when no words are lost: the same
  # words, or, from one source, one's inside the other's; what was dropped is said; another author, title or licence stays apart
  q="$t/cm"; cp -R tools/assets/fixtures/project "$q"; mkdir -p "$q/out"
  for n in a b c d e f g h; do printf "$n" > "$q/assets/img/$n.png"; done; printf x > "$q/assets/img/t.csv"
  vh assets add "$q" assets/img/a.png --license 'CC BY 4.0' --author Ann --source-url https://example.org/p --attribution 'Ann, CC BY 4.0' >/dev/null 2>&1
  vh assets add "$q" assets/img/b.png --license 'CC BY 4.0' --author Ann --source-url https://example.org/p --attribution 'Ann (CC BY 4.0)' >/dev/null 2>&1
  vh assets add "$q" assets/img/c.png --license 'CC BY 4.0' --author Bea --source-url https://example.org/p --attribution 'Bea, CC BY 4.0' >/dev/null 2>&1
  vh assets add "$q" assets/img/d.png --license 'CC BY 4.0' --origin download --attribution 'Same words, CC BY 4.0' >/dev/null 2>&1
  vh assets add "$q" assets/img/e.png --license 'CC BY 4.0' --origin download --attribution 'Same words, CC BY 4.0' >/dev/null 2>&1
  vh assets add "$q" assets/img/t.csv --license 'CC BY 4.0' --origin self --derived-from a --attribution 'Data from Ann, CC BY 4.0' >/dev/null 2>&1
  vh assets add "$q" assets/img/g.png --license 'CC BY 3.0' --author Cy --source-url https://example.org/q --title One >/dev/null 2>&1
  vh assets add "$q" assets/img/h.png --license 'CC BY 4.0' --author Cy --source-url https://example.org/q --title Two >/dev/null 2>&1
  a=$(vh assets credits "$q" --lang zh 2>"$t/cm.err"); rc=$?; b=$(cat "$t/cm.err")
  case "$rc|$a|$b" in 0"|"*"- Ann, CC BY 4.0"*"- Bea, CC BY 4.0"*"- Same words, CC BY 4.0"*"《One》，Cy"*"CC BY 3.0"*"《Two》，Cy"*"CC BY 4.0"*"本片含 AI 生成的内容"*"|"*"for you, not for the text: 发布时"*"merged, same source: "*"Ann (CC BY 4.0)"*"merged, same source: "*"Data from Ann, CC BY 4.0"*)
      if printf '%s' "$a" | grep -Eq '发布时|Ann \(CC BY|Data from Ann' || [ "$(printf '%s' "$a" | grep -c 'Same words')" != 1 ]; then bad "assets credits, one line a source: $a"
      else ok "assets credits: text to paste without the publisher's note (stderr); one line only when no words are lost, what was dropped said; another author, title or licence version apart"; fi ;;
    *) bad "assets credits, one line a source (rc $rc): $a | $b" ;; esac
  # --film: what that film's page loaded, any mix's inputs and what they came from; a data file stays; the rest is listed. Against
  # PACKAGING.md's numbers either count will do; another is said
  printf x > "$q/out/film.mp4"; printf '%s' '{"page": "../index.html", "files": {"assets/img/a.png": null, "assets/img/stray.png": null}}' > "$q/out/film.mp4.render.json"
  a=$(vh assets credits "$q" --film out/film.mp4 --lang zh 2>"$t/cm.err"); rc=$?; b=$(cat "$t/cm.err"); c=$(vh assets credits "$q" --film out/nope.mp4 2>&1); rc2=$?
  d=$(vh assets credits "$q" --film out/film.mp4 --json 2>/dev/null)
  if [ $rc = 0 ] && [ $rc2 = 2 ] && printf '%s' "$a" | grep -q '^- Ann, CC BY 4.0' && ! printf '%s' "$a" | grep -Eq 'Bea|Same words|本片含' \
    && printf '%s' "$b" | grep -q 'left out, not in what out/film.mp4 used: .*knock' \
    && python3 -c 'import json,sys; c=json.loads(sys.argv[1]); sys.exit(0 if c["film"]=="out/film.mp4" and "hero" in c["left_out"] and c["aigc"]["count"]==0 and "t" not in c["left_out"] else 1)' "$d"
  then ok "assets credits --film: only what the film used, a data file kept, the rest listed on stderr; a film with no list of files is a usage error"
  else bad "assets credits --film (rc $rc / $rc2): $a | $b | $c"; fi
  printf '%s\n' '- AI 生成内容：有。图片 9 件。' > "$q/PACKAGING.md"; a=$(python3 "$ROOT/tools/packcheck.py" "$q/PACKAGING.md" 2>&1)
  printf '%s\n' '- AI 生成内容：有。图片 1 件，视频 1 段。' > "$q/PACKAGING.md"; b=$(python3 "$ROOT/tools/packcheck.py" "$q/PACKAGING.md" 2>&1)
  printf '%s\n' '<!-- 图片 9 件 -->' '- AI 生成内容：有。' > "$q/PACKAGING.md"; c=$(python3 "$ROOT/tools/packcheck.py" "$q/PACKAGING.md" 2>&1)
  printf '%s\n' '- AI 生成内容：有。图片 1 幅，分辨率 1080p。' > "$q/PACKAGING.md"; e=$(python3 "$ROOT/tools/packcheck.py" "$q/PACKAGING.md" 2>&1)
  printf '%s\n' '- AI 生成内容：有。图片 9 件。' > "$q/PACKAGING.md"; python3 "$ROOT/tools/packcheck.py" "$q/PACKAGING.md" --json "$t/cm.pack.json" >/dev/null 2>&1
  case "$a|$b|$c" in *"says {'image': 9}, bin/vh assets credits says {'image': 1, 'video': 1}"*"|"*"|"*)
      if printf '%s%s%s' "$b" "$c" "$e" | grep -q 'says {' || ! grep -q "says {'image': 9}" "$t/cm.pack.json"; then bad "packcheck's AI count, a false alarm or a note lost: $b | $c | $e"
      else ok "packcheck: the AI count on PACKAGING.md's line against bin/vh assets credits, only the kinds it gives, said when it differs and on record with no 发布文案"; fi ;;
    *) bad "packcheck's AI count: $a | $b | $c" ;; esac
  # the commands write their notes into the project's activity log, list and check do not log
  if grep -q '"cmd":"assets"' "$p/.ovh/activity.jsonl" 2>/dev/null && grep -q '"summary":"added new' "$p/.ovh/activity.jsonl" \
     && ! grep -q '"args":\["check"' "$p/.ovh/activity.jsonl"; then ok "assets add and remove are in the activity log with what they did; check and list are not logged"
  else bad "assets in the activity log: $(tail -c 400 "$p/.ovh/activity.jsonl" 2>&1)"; fi
  # end to end: the fixture's page loads two pictures on record and assets/img/stray.png, which is not. bin/vh render puts
  # every file the page was sent into the film's .render.json; assets check compares it with the ledger both ways (a mix
  # record counts as a use too); status, the review page and deliver read the ledger; a patch keeps the table
  e="$t/e"; cp -R tools/assets/fixtures/project "$e"; printf 'fixture clip\n' > "$e/assets/genclips/gc-0001/clip.mp4"
  a=$(vh render "$e" --out "$e/out/film.mp4" --workers 1 2>&1); rc=$?
  case "$rc:$a" in
    *"needs a headless Chrome"*) no_chrome "assets end to end (render, check both ways, status, review, deliver, patch)" ;;
    0:*)
      mkdir -p "$e/audio"; printf 'mix' > "$e/audio/mix.wav"; printf 'voice' > "$e/audio/voiceover.zh.wav"
      python3 "$ROOT/tools/ci/py/assets_checks/mix_record_written.py" "$e" </dev/null
      a=$(vh assets check "$e" --json 2>/dev/null); rc=$?
      b=$(vh status "$e" --json 2>/dev/null)
      if [ $rc = 1 ] && python3 "$ROOT/tools/ci/py/assets_checks/end_to_end_render_files.py" "$e" "$a" "$b" </dev/null
      then ok "assets end to end: render lists every file the page loaded (.render.json files); check finds the picture the ledger lacks (fail), the records nothing uses (warn) and, in one line, the mix's sound the ledger lacks, while the mix's loop counts as used; status --json gives the counts and the spend"
      else bad "assets end to end, check (exit $rc): $(printf '%s' "$a" | tail -c 500)"; fi
      # under Assets: strict a failing check stops deliver before the encode; under record (the fixture's) it is only said
      sed 's/^- Assets: record/- Assets: strict/' "$e/BRIEF.md" > "$e/BRIEF.tmp" && mv "$e/BRIEF.tmp" "$e/BRIEF.md"
      a=$(vh deliver "$e/out/film.mp4" --psnr off 2>&1); rc=$?
      sed 's/^- Assets: strict/- Assets: record/' "$e/BRIEF.md" > "$e/BRIEF.tmp" && mv "$e/BRIEF.tmp" "$e/BRIEF.md"
      case "$rc:$a" in 2:*"✗ assets check: fail"*"Assets: strict, and bin/vh assets check"*"no copy made"*)
          if [ -e "$e/out/film.upload.mp4" ] || ls "$e/out/".film.upload.mp4.* >/dev/null 2>&1; then bad "deliver under Assets: strict left a file behind"
          else ok "deliver under Assets: strict stops before the encode when assets check fails (exit 2, no copy, no part file)"; fi ;;
        *) bad "deliver under Assets: strict with a failing check: exit $rc: $(printf '%s' "$a" | tail -c 500)" ;; esac
      vh assets add "$e" "$e/assets/img/stray.png" --class own >/dev/null 2>&1
      vh assets add "$e" assets/genimg/hero/image.png --update --derived-from frames >/dev/null 2>&1   # hero was made from frames: frames is used
      a=$(vh assets check "$e" 2>&1); rc=$?
      printf 'z' >> "$e/assets/img/grey-square.png"; vh assets add "$e" "$e/assets/img/grey-square.png" --update >/dev/null 2>&1
      b=$(vh assets check "$e" 2>&1); rc2=$?
      case "$rc:$rc2|$a|$b" in "0:0|"*"pass (0 fail, 2 warn)"*"|"*"grey-square"*"out/film.mp4 was made with other bytes of it than the ledger has"*)
          case "$a" in *"frames  assets/frames/: on record"*) bad "assets end to end: frames is unused though hero, made from it, is loaded" ;;
            *) ok "assets end to end: registered, the check passes; what a used record was made from is used too; a file changed (and its record updated) after the render says the film was made with other bytes" ;; esac ;;
        *) bad "assets end to end after registering (exit $rc, $rc2): $(printf '%s' "$a$b" | tail -c 600)" ;; esac
      mkdir -p "$e/out/review"; printf '{"gate": "3", "summary": "draft", "decisions": []}' > "$e/out/review/gate-3.json"
      vh review "$e" 3 >/dev/null 2>&1
      a=$(vh deliver "$e/out/film.mp4" --psnr off 2>&1); rc=$?
      if [ $rc = 0 ] && grep -q '<span class="spend">已花 $0.54 / 预算 $1.00</span>' "$e/out/review/gate-3.html" \
         && case "$a" in *"credits: 2 line(s) the licences ask for, 1 courtesy"*"AI-generated: 2 asset(s)"*"1 asset(s) with a licence not cleared"*) true ;; *) false ;; esac \
         && case "$a" in *"assets check: pass (0 fail, "*"said, not stopping the delivery"*) true ;; *) false ;; esac \
         && python3 -c 'import json,sys; d=json.load(open(sys.argv[1]))["assets"]; c=d.pop("check"); sys.exit(0 if d=={"records": 7, "credits": 2, "aigc": 2, "uncleared": 1} and c["verdict"]=="pass" and c["fail"]==0 else 1)' "$e/out/film.upload.mp4.deliver.json"
      then ok "assets end to end: the review page shows spent / budget; deliver says assets check's verdict without stopping, what the upload owes (credits, the AI-content notice, the licences not cleared), and keeps the counts in its record"
      else bad "assets end to end, review page and deliver (exit $rc): $(printf '%s' "$a" | tail -c 500)"; fi
      a=$(vh patch "$e/out/film.mp4" --frames 3-5 --in-place --workers 1 2>&1); rc=$?
      if [ $rc = 0 ] && python3 "$ROOT/tools/ci/py/assets_checks/end_to_end_patch.py" "$e" </dev/null
      then ok "assets end to end: a patch keeps the film's table of files, with the bytes its new frames loaded"
      else bad "assets end to end, patch (exit $rc): $(printf '%s' "$a" | tail -c 500)"; fi
      # a newer film of the same page: an older film's files are history; --film and --all-films compare it; a patch on a
      # film whose sidecar has no files writes none (a few frames are not the film's files)
      vh assets remove "$e" stray >/dev/null 2>&1
      sed 's|, "assets/img/stray.png"||' "$e/index.html" > "$e/index.tmp" && mv "$e/index.tmp" "$e/index.html"
      vh render "$e" --out "$e/out/new.mp4" --workers 1 >/dev/null 2>&1; rc=$?
      a=$(vh assets check "$e" --json 2>/dev/null); r1=$?
      b=$(vh assets check "$e" --all-films 2>&1); r2=$?
      c=$(vh assets check "$e" --film "$e/out/film.mp4" 2>&1); r3=$?
      d=$(vh assets check "$e" --film "$e/out/nope.mp4" 2>&1); r4=$?
      python3 -c 'import json,sys; f=sys.argv[1]; s=json.load(open(f)); s.pop("files"); json.dump(s, open(f, "w"))' "$e/out/new.mp4.render.json"
      vh patch "$e/out/new.mp4" --frames 2-4 --in-place --workers 1 >/dev/null 2>&1; r5=$?
      x=$(vh assets check "$e" --json 2>/dev/null)
      if [ "$rc:$r1:$r2:$r3:$r4:$r5" = "0:0:1:1:2:0" ] && python3 "$ROOT/tools/ci/py/assets_checks/end_to_end_films.py" "$e" "$a" "$x" </dev/null
      then case "$b|$c" in *"✗ assets/img/stray.png: loaded by out/film.mp4"*"|"*"✗ assets/img/stray.png: loaded by out/film.mp4"*)
          ok "assets end to end: of a page's films only the newest is compared (an older one's files are history; --all-films and --film compare it); a patch on a film with no table of files writes none, and the film counts as not known" ;;
        *) bad "assets end to end, older films: $(printf '%s' "$b$c" | tail -c 500)" ;; esac
      else bad "assets end to end, older films (exits $rc:$r1:$r2:$r3:$r4:$r5): $(printf '%s' "$a$d" | tail -c 500)"; fi ;;
    *) bad "assets end to end: render (exit $rc): $(printf '%s' "$a" | tail -c 500)" ;;
  esac
  rm -rf "$t"
  # --origin: the common words for an origin are taken and said; another word is a usage error that names the closest
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); cp -R tools/assets/fixtures/project "$t/fx"; printf 'a' > "$t/fx/o1.png"; printf 'b' > "$t/fx/o2.png"; printf 'c' > "$t/fx/o3.png"
  a=$(vh assets add "$t/fx" "$t/fx/o1.png" --origin self-made --id o1 --json 2>"$t/e1"); rc=$?
  b=$(vh assets add "$t/fx" "$t/fx/o2.png" --origin 'Self Made' --id o2 --json 2>/dev/null); r1=$?
  c=$(vh assets add "$t/fx" "$t/fx/o3.png" --origin download --source-url https://example.com/x --id o3 --json 2>"$t/e3"); r2=$?
  d=$(vh assets add "$t/fx" "$t/fx/o3.png" --origin selfy --id o4 2>&1); r3=$?
  e=$(vh assets add "$t/fx" "$t/fx/o3.png" --origin zzzqqq --id o5 2>&1); r4=$?
  if [ "$rc:$r1:$r2:$r3:$r4" = 0:0:0:2:2 ] && grep -q 'self-made is read as self' "$t/e1" && ! grep -q 'is read as' "$t/e3" && case "$d" in *"--origin selfy: one of download, generated, self"*"the closest is self"*) true ;; *) false ;; esac \
    && case "$e" in *"--origin zzzqqq: one of"*"closest"*) false ;; *"--origin zzzqqq: one of"*) true ;; *) false ;; esac && python3 "$ROOT/tools/ci/py/assets_checks/assets_add_origin.py" "$a" "$b" "$c" </dev/null
  then ok "assets add --origin: self-made and other common words are taken and said; a word it does not know is a usage error, with the closest when there is one"
  else bad "assets add --origin ($rc/$r1/$r2/$r3/$r4): $a | $d | $e | $(cat "$t/e1")"; fi
  # own and stock could be two origins: a usage error that says which to write, and nothing on record
  a=$(vh assets add "$t/fx" "$t/fx/o3.png" --origin own --id o6 2>&1); rc=$?; b=$(vh assets add "$t/fx" "$t/fx/o3.png" --origin stock --id o7 2>&1); r1=$?
  c=$(vh assets add "$t/fx" "$t/fx/o2.png" --origin user --class own --update --id o2 --json 2>/dev/null); r2=$?
  if [ "$rc:$r1:$r2" = 2:2:0 ] && case "$a" in *"--origin own could mean two things"*"--origin user --class own"*"--origin self"*) true ;; *) false ;; esac && case "$b" in *"--origin stock could mean two things"*"--origin download"*"--origin purchased"*) true ;; *) false ;; esac \
    && ! grep -q '"o6"\|"o7"' "$t/fx/assets/ledger.json" && case "$c" in *'"origin": "user"'*) true ;; *) false ;; esac
  then ok "assets add --origin: own and stock are not guessed: it says what to write, and --origin user --class own, as the photo recap's doc has it, is on record"
  else bad "assets add --origin own or stock ($rc/$r1/$r2): $a | $b | $c"; fi
  rm -rf "$t"
  footage_checks   # bin/vh footage: its records are the ledger's
  image_checks     # bin/vh image: so are its pictures, and its spend the budget's
  library_checks   # the sound library's picks: on record in the project's ledger
  lyria_checks     # a generated track: on record, its price the budget's
  paid_speech_checks   # a voice billed per use: each request held against the budget
  sound_tools_checks   # check's loudness, qa --listen and --picture, beats --check
  cast_checks      # bin/vh cast: the references image gen sends with --ref cast:<id>
}

paid_speech_checks() {   # a voice billed per use (tools/audio/speechcost.py, through tools/audio/tts.py): ElevenLabs, DashScope
  # and MiniMax with the pay-as-you-go key alone are held against the film's budget, from stand-in answers (no network,
  # no key): no budget and nothing is called or deleted (the key said first when both are missing); the Token Plan key
  # and the free providers are not metered; each request held, then settled at what the answer says was billed (MiniMax's
  # usage_characters, DashScope's usage.characters; ElevenLabs' estimate, an upper bound, said); an error answer and a
  # request that never left at 0, a timeout at its estimate; over the budget, by how much; yuan for China's endpoints; an
  # endpoint or model the table lacks needs a Budget line and is recorded as cost not known; end to end, a stand-in T2A
  # server and bin/vh tts' end line; an audition outside a film refused
  local t p a b c d e rc rc2 rc3 rc4 rc5
  if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then skip "a voice billed per use" "no ffmpeg"; return; fi
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); p="$t/k"; mkdir -p "$p/audio/vo/zh"
  printf '# BRIEF\n\n## Spec\n\n' > "$p/BRIEF.md"; printf '卫星飞过去了。\n\n夏天你也在呼气。\n' > "$p/audio/script.txt"; echo keep > "$p/audio/vo/zh/01.wav"
  ptts() { env -u MINIMAX_TOKEN_PLAN_KEY -u NO_PROXY -u no_proxy OVH_KEYSTORE=none OVH_LOCAL_MD="$t/none.md" HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 "$@"; }
  a=$(ptts env -u MINIMAX_API_KEY python3 "$ROOT/tools/audio/tts.py" "$p" --provider minimax 2>&1); rc=$?
  b=$(ptts env MINIMAX_API_KEY=ci python3 "$ROOT/tools/audio/tts.py" "$p" --provider minimax 2>&1); rc2=$?
  c=$(ptts env ELEVENLABS_API_KEY=ci python3 "$ROOT/tools/audio/tts.py" "$p" --provider elevenlabs --voice v 2>&1); rc3=$?
  d=$(ptts env DASHSCOPE_API_KEY=ci python3 "$ROOT/tools/audio/tts.py" "$p" --provider dashscope 2>&1); rc4=$?
  if [ "$rc:$rc2:$rc3:$rc4" = 1:1:1:1 ] && case "$a" in *"no MiniMax API Key"*) ! case "$a" in *Budget*) true ;; *) false ;; esac ;; *) false ;; esac \
    && case "$b" in *"MiniMax pay-as-you-go (MINIMAX_API_KEY) · speech-2.8-hd · 2 request(s)"*"no budget"*"write - Budget:"*) true ;; *) false ;; esac \
    && case "$c" in *"ElevenLabs · eleven_multilingual_v2 · 2 request(s)"*"no budget"*"write - Budget:"*) true ;; *) false ;; esac \
    && case "$d" in *"Alibaba Cloud Model Studio (DashScope) · qwen3-tts-flash · 2 request(s)"*"no budget"*"write - Budget: ¥"*) true ;; *) false ;; esac \
    && [ "$(cat "$p/audio/vo/zh/01.wav")" = keep ] && [ ! -e "$p/assets" ]
  then ok "a voice billed per use: with no key the key is said first; with no budget (minimax pay-as-you-go, elevenlabs, dashscope) nothing is called, deleted or recorded, exit 1, and what to write is said"
  else bad "a voice billed per use, refused ($rc/$rc2/$rc3/$rc4): $a | $b | $c | $d"; fi
  # the estimate is of the body each request carries: a pause mark written <#0.5#> goes as <#0.50#>, one character more,
  # so a budget of exactly the text as written ($0.0037 here, $0.0038 as sent) is refused before anything
  mkdir -p "$t/m/audio"; printf '# BRIEF\n\n- Budget: $0.0037\n' > "$t/m/BRIEF.md"; printf '卫星<#0.5#>飞过去了。\n\n夏天你也在呼气。\n' > "$t/m/audio/script.txt"
  e=$(ptts env MINIMAX_API_KEY=ci python3 "$ROOT/tools/audio/tts.py" "$t/m" --provider minimax 2>&1); rc5=$?
  if [ "$rc5" = 1 ] && case "$e" in *"about 38 characters"*"short"*) true ;; *) false ;; esac && [ ! -e "$t/m/assets/spend.jsonl" ]
  then ok "a voice billed per use: the estimate counts the body as sent (a pause mark rewritten to two decimals), so a budget for the text as written is refused"
  else bad "a voice billed per use, the body as sent (exit $rc5): $e"; fi
  # --candidates N: the run's estimate counts N takes of each block (uv for numpy; the dead proxy only inside it, so uv
  # can still reach its index): one take of each fits the budget, two do not, so nothing is called or deleted
  if command -v uv >/dev/null; then
    printf -- '- Budget: $0.004\n' >> "$p/BRIEF.md"   # one take of the two blocks: 30 characters, $0.003; two takes: $0.006
    e=$(env -u MINIMAX_TOKEN_PLAN_KEY -u NO_PROXY -u no_proxy OVH_KEYSTORE=none OVH_LOCAL_MD="$t/none.md" MINIMAX_API_KEY=ci uv run -q --no-project --with numpy -- \
      env HTTPS_PROXY=http://127.0.0.1:9 HTTP_PROXY=http://127.0.0.1:9 python "$ROOT/tools/audio/tts.py" "$p" --provider minimax --join block --candidates 2 2>&1); rc5=$?
    if [ "$rc5" = 1 ] && case "$e" in *"· 4 request(s)"*"short"*) true ;; *) false ;; esac && [ "$(cat "$p/audio/vo/zh/01.wav")" = keep ] && [ ! -e "$p/assets/spend.jsonl" ]
    then ok "a voice billed per use: --candidates 2 counts two takes of each block in the run's estimate, and a budget for one is refused before anything"
    else bad "a voice billed per use, --candidates (exit $rc5): $e"; fi
  else skip "a voice billed per use, --candidates" "no uv"; fi
  a=$(python3 "$ROOT/tools/ci/py/assets_checks/paid_voice_hold_settle.py" "$ROOT" "$t/u" </dev/null 2>&1)
  case "$a" in *ok) ok "a voice billed per use: held and settled at what the answer billed (ElevenLabs at its estimate, an upper bound, said), errors and never-sent at 0, a timeout at its estimate, over the budget by how much, yuan for China's endpoints, the Token Plan key and the free providers not metered, an unknown endpoint needs a Budget line" ;;
    *) bad "a voice billed per use, the requests: $(printf '%s' "$a" | tail -c 900)" ;; esac
  a=$(python3 "$ROOT/tools/ci/py/assets_checks/paid_voice_end_to_end.py" "$ROOT" "$t/e" </dev/null 2>&1)
  case "$a" in *ok) ok "a voice billed per use, end to end: a stand-in T2A server, cost not known needs a Budget line, two requests on record, the run's end line, --resume asks nothing more; an audition outside a film refused" ;;
    *) bad "a voice billed per use, end to end: $(printf '%s' "$a" | tail -c 900)" ;; esac
  rm -rf "$t"
}

cast_checks() {   # bin/vh cast (tools/cast.py): a project's settled references, one folder an entry, and image gen
  # --ref cast:<id> (dry runs, and a replay of a recorded answer with --offline: nothing is sent, nothing spent)
  local t p a b c d rc rc2 rc3 rc4 rc5 rc6
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); p="$t/p"
  mkdir -p "$p/assets/genimg/x" && printf '# BRIEF\n\n- Budget: $0.20\n' > "$p/BRIEF.md"
  png() { python3 -c 'import struct, sys, zlib; c = bytes.fromhex(sys.argv[2]); raw = b"".join(b"\x00" + c * 16 for _ in range(8))
k = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
open(sys.argv[1], "wb").write(b"\x89PNG\r\n\x1a\n" + k(b"IHDR", struct.pack(">IIBBBBB", 16, 8, 8, 2, 0, 0, 0)) + k(b"IDAT", zlib.compress(raw)) + k(b"IEND", b""))' "$1" "$2"; }
  png "$p/assets/genimg/x/a.png" c83c3c; png "$p/assets/genimg/x/b.png" 3cb43c; png "$t/sheet.png" 3c50c8
  # an entry from two of image gen's pictures (front, left), then a sheet from elsewhere with its source and licence, and
  # settled; list and check; a picture changed since fails, recorded again passes; status sums it up, in its text too
  vh cast add "$p" fox --kind character --name 小狐狸 --ref assets/genimg/x/a.png=front --ref assets/genimg/x/b.png=left >/dev/null; rc=$?
  vh cast add "$p" fox --ref "$t/sheet.png=sheet" --source "drawn for the test" --license "own work" --final >/dev/null; rc2=$?
  a=$(vh cast list "$p" --json)
  png "$p/cast/fox/front.png" 000000; b=$(vh cast check "$p" 2>&1); rc3=$?
  vh cast add "$p" fox --ref cast/fox/front.png=front >/dev/null && vh cast check "$p" >/dev/null; rc4=$?
  c=$(vh status "$p" --json | python3 -c 'import json, sys; print(json.load(sys.stdin)["cast"])'); d=$(vh status "$p" 2>&1)
  if [ "$rc:$rc2:$rc3:$rc4" = 0:0:1:0 ] && grep -q "front.png is not the picture on record" <<<"$b" && [ "$c" = "{'entries': 1, 'by_kind': {'character': 1}, 'final': 1, 'failures': 0}" ] \
     && grep -q "^cast: 1 entry (1 character), 1 settled (bin/vh cast)" <<<"$d" && python3 "$ROOT/tools/ci/py/assets_checks/cast_entry.py" "$a" "$p" </dev/null
  then ok "cast: an entry's pictures copied in with their views and where they came from (a file from outside by its name only); a picture changed since it was recorded fails check, recorded again it passes; a settled character without four views is said; status sums the cast up"
  else bad "cast add/list/check (exit $rc:$rc2:$rc3:$rc4): $(printf '%s' "$a$b$c" | tail -c 500)"; fi
  # image gen --ref cast:<id>: the entry's pictures in its order (cast:<id>:<view>: that one), said whose they are; an id
  # or a view that is not there is a usage error, and so is an entry whose picture changed since it was recorded
  a=$(vh image gen "$p" --prompt "the fox" --ref cast:fox --ref "$t/sheet.png" --dry-run --json 2>"$t/err"); rc=$?
  b=$(vh image gen "$p" --prompt "the fox" --ref cast:fox:left --dry-run --json 2>/dev/null)
  vh image gen "$p" --prompt x --ref cast:wolf --dry-run >/dev/null 2>&1; rc2=$?
  vh image gen "$p" --prompt x --ref cast:fox:back --dry-run >/dev/null 2>&1; rc3=$?
  vh cast add "$p" Bad --kind prop --name x >/dev/null 2>&1; rc4=$?
  vh cast add "$p" owl --name x >/dev/null 2>&1; rc5=$?
  cp "$p/cast/fox/left.png" "$t/left.keep"; png "$p/cast/fox/left.png" 101010
  c=$(vh image gen "$p" --prompt x --ref cast:fox --dry-run 2>&1); rc6=$?; cp "$t/left.keep" "$p/cast/fox/left.png"
  if [ "$rc:$rc2:$rc3:$rc4:$rc5:$rc6" = 0:2:2:2:2:2 ] && grep -q "references 1–3: cast:fox (character: 小狐狸)" "$t/err" && grep -q "left.png is not the picture on record" <<<"$c" \
     && python3 -c 'import json, sys; a, b = json.loads(sys.argv[1]), json.loads(sys.argv[2]); sys.exit(0 if a["refs"][:3] == ["cast/fox/front.png", "cast/fox/left.png", "cast/fox/sheet.png"] and len(a["refs"]) == 4 and b["refs"] == ["cast/fox/left.png"] else 1)' "$a" "$b"
  then ok "image gen --ref cast:<id> sends the entry's pictures in its order (cast:<id>:<view> one), says whose they are; an unknown entry or view, a picture changed since it was recorded, a bad id, a new entry with no kind exit 2"
  else bad "image gen --ref cast: (exit $rc:$rc2:$rc3:$rc4:$rc5:$rc6): $(printf '%s' "$a" | tail -c 300) | $(tail -c 300 "$t/err") | $(printf '%s' "$c" | tail -c 200)"; fi
  # a picture is taken by its bytes, not its name: a JPEG named .png and a text file named .png are refused by image gen
  # --ref and cast add --ref, and a picture swapped for a JPEG under its PNG name fails cast check (on the extension alone
  # they passed, and the JPEG would have gone to the vendor as a PNG)
  printf '\377\330\377\340\000\020JFIF\000' > "$t/jpeg.png"; printf 'not a picture\n' > "$t/text.png"
  a=$(vh image gen "$p" --prompt x --ref "$t/jpeg.png" --dry-run 2>&1); rc=$?
  b=$(vh cast add "$p" owl2 --kind prop --name x --ref "$t/text.png" 2>&1); rc2=$?
  cp "$p/cast/fox/sheet.png" "$t/sheet.keep"; cp "$t/jpeg.png" "$p/cast/fox/sheet.png"
  c=$(vh cast check "$p" 2>&1); rc3=$?; cp "$t/sheet.keep" "$p/cast/fox/sheet.png"
  if [ "$rc:$rc2:$rc3" = 2:2:1 ] && grep -q 'named .png, but its bytes are a JPEG: convert it to a PNG, or name it .jpg' <<<"$a" \
     && grep -q 'its bytes are no PNG, JPEG or WebP: save it as one of them, then cast add it again' <<<"$b" \
     && grep -q 'sheet.png: named .png, but its bytes are a JPEG: convert it to a PNG, or name it .jpg; then bin/vh cast add fox' <<<"$c" \
     && grep -q 'sheet.png is not the picture on record (its bytes changed)' <<<"$c" && [ ! -e "$p/cast/owl2" ]
  then ok "image gen --ref and cast take a picture by its bytes: a JPEG named .png and text named .png are refused (exit 2) with what to do, a picture swapped for a JPEG fails cast check, its bytes said to have changed too"
  else bad "pictures by their bytes (exit $rc:$rc2:$rc3): $(printf '%s | %s | %s' "$a" "$b" "$c" | tail -c 400)"; fi
  # a call made (a recorded answer replayed: --offline, nothing sent) says whose the pictures are too, and the ledger keeps
  # what it was made from; a picture recorded again with other bytes makes check say what was made from the older one. The
  # same picture twice is said, and so is a draft entry
  if command -v ffprobe >/dev/null; then
  cp -R tools/assets/fixtures/image/responses "$t/r"
  vh image gen "$p" --prompt "the fox" --ref cast:fox --ref cast:fox:left --id fox-made --offline "$t/r" >"$t/err" 2>&1; rc=$?
  png "$p/cast/fox/left.png" 3cb43d; vh cast add "$p" fox --ref cast/fox/left.png=left >/dev/null; b=$(vh cast check "$p" 2>&1); rc2=$?
  png "$t/owl.png" 777777; vh cast add "$p" owl --kind prop --name 猫头鹰 --ref "$t/owl.png" >/dev/null 2>&1
  c=$(vh image gen "$p" --prompt "the owl" --ref cast:owl --dry-run 2>&1)
  if [ "$rc:$rc2" = 0:0 ] && grep -q "references 1–4: cast:fox (character: 小狐狸)" "$t/err" && grep -q "the same picture is sent more than once: cast/fox/left.png" "$t/err" \
     && grep -q "cast/fox/left.png: fox-made (assets/genimg/fox-made/image.jpg) was made from an older version of it" <<<"$b" && grep -q "cast:owl is a draft" <<<"$c" \
     && python3 "$ROOT/tools/ci/py/assets_checks/image_gen_cast_ref.py" "$p" </dev/null
  then ok "image gen with --ref cast:<id>, a call replayed: whose the pictures are said, what it was made from on record; check names what was made from an older version of a picture; a picture sent twice and a draft entry are said"
  else bad "image gen --ref cast:, a call (exit $rc:$rc2): $(tail -c 400 "$t/err") | $(printf '%s' "$b" | tail -c 300) | $(printf '%s' "$c" | tail -c 200)"; fi
  else skip "image gen --ref cast:, a call replayed" "no ffprobe"; fi
  # where a picture came from: one the ledger has (bin/vh assets add) is linked by its id; one on record nowhere is said by
  # add and check. add itself: a picture that takes a side over leaves the other in refs without a view; another kind needs
  # --force; a hidden file's copy is named plainly, a hidden one in the folder refused with nothing changed; a new entry
  # whose picture is not there leaves no folder
  png "$t/lake.png" 2050a0; png "$t/lake2.png" 2050a1; png "$t/.dot.png" 404040
  vh assets add "$p" "$t/lake.png" --license CC0 --origin self >/dev/null 2>&1; rc=$?
  vh cast add "$p" lake --kind set --name 湖 --ref "$t/lake.png=front" >/dev/null; rc2=$?
  a=$(vh cast add "$p" lake --ref "$t/lake2.png=front" 2>&1); rc3=$?
  vh cast add "$p" lake --kind prop >/dev/null 2>&1; rc4=$?
  vh cast add "$p" lake --kind prop --force >/dev/null 2>&1 && vh cast add "$p" lake --kind set --force >/dev/null 2>&1; rc5=$?
  vh cast add "$p" lake --ref "$t/.dot.png" >/dev/null; cp "$t/.dot.png" "$p/cast/lake/.inner.png"; cp "$p/cast/lake/cast.json" "$t/lake.json"
  vh cast add "$p" lake --ref cast/lake/.inner.png >/dev/null 2>&1; rc6=$?
  vh cast add "$p" ghost --kind prop --name g --ref "$t/no-such.png" >/dev/null 2>&1; b=$?
  c=$(vh cast check "$p" 2>&1); d=$?
  if [ "$rc:$rc2:$rc3:$rc4:$rc5:$rc6:$b:$d" = 0:0:0:2:0:2:2:0 ] && [ ! -e "$p/cast/ghost" ] && cmp -s "$t/lake.json" "$p/cast/lake/cast.json" \
     && grep -q "front-2.png is the front view now; front.png keeps its place among the pictures, without a view" <<<"$a" && grep -q "front-2.png: where it came from and on what terms is on record nowhere" <<<"$a" \
     && grep -q "dot.png: where it came from and on what terms is on record nowhere" <<<"$c" && ! grep -q "cast/lake/cast.json: refs\[0\]: front.png: where it came from" <<<"$c" && python3 "$ROOT/tools/ci/py/assets_checks/cast_add_ledger.py" "$p" </dev/null
  then ok "cast add: a picture the ledger has is linked by its id, one on record nowhere is said; a side taken over leaves the other picture without a view; another kind needs --force; a hidden file's copy named plainly, a hidden picture in the folder refused with nothing changed; nothing left of a refused new entry"
  else bad "cast add's records (exit $rc:$rc2:$rc3:$rc4:$rc5:$rc6:$b, check $d): $(printf '%s' "$a" | tail -c 300) | $(printf '%s' "$c" | tail -c 400)"; fi
  # a hand-written cast.json check did not foresee (a view that is a list): a failure of that entry, said, no traceback;
  # list --json still answers; a fault of the tool itself exits 3, not 1
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["views"]["back"] = ["a"]; json.dump(d, open(f, "w"))' "$p/cast/fox/cast.json"
  a=$(vh cast check "$p" 2>&1); rc=$?; vh cast list "$p" --json >/dev/null 2>"$t/err"; rc2=$?
  b=$(python3 -c 'import sys; sys.path.insert(0, "tools"); import cast; cast.gather = lambda p: 1 / 0; sys.exit(cast.main(["check", sys.argv[1]]))' "$p" 2>&1); rc3=$?
  if [ "$rc:$rc2:$rc3" = 1:0:3 ] && grep -q "views.back: a picture's file name, not list" <<<"$a" && ! grep -q Traceback <<<"$a" && [ ! -s "$t/err" ] \
     && grep -q "an error in this tool itself, not in the cast (ZeroDivisionError" <<<"$b"
  then ok "cast check: a cast.json of a shape it did not foresee fails that entry and says why (no traceback); a fault of the tool itself exits 3"
  else bad "cast check on a hand-written view (exit $rc:$rc2:$rc3): $(printf '%s' "$a" | tail -c 300) | $(printf '%s' "$b" | head -c 200)"; fi
  # cast frames: the settled cast over frames spread evenly through a film, one picture (pillow through uv); the entries
  # named or every character, costume and prop; an unknown id or a film with no cast pictures is bad usage
  if ! command -v uv >/dev/null || ! command -v ffmpeg >/dev/null; then skip "cast frames" "needs uv and ffmpeg"
  else
    q="$t/cf"; mkdir -p "$q"; printf '# BRIEF\n' > "$q/BRIEF.md"
    ffmpeg -nostdin -v error -y -f lavfi -i "color=c=0x3C50C8:s=320x180:d=4:r=24" -pix_fmt yuv420p "$q/film.mp4"
    ffmpeg -nostdin -v error -y -f lavfi -i "color=c=0xC83C3C:s=100x100" -frames:v 1 "$t/red.png"
    vh cast add "$q" hero --kind character --name h --ref "$t/red.png=front" --source t --license own >/dev/null
    vh cast add "$q" hall --kind set --name s --ref "$t/red.png=front" --source t --license own >/dev/null
    a=$(vh cast frames "$q" film.mp4 --n 8 --json 2>&1); rc=$?
    b=$(vh cast frames "$q" film.mp4 --id hall --n 4 --out "$t/hall.png" 2>&1); rc2=$?
    vh cast frames "$q" film.mp4 --id owl >/dev/null 2>&1; rc3=$?
    mkdir -p "$t/cf2"; printf '# BRIEF\n' > "$t/cf2/BRIEF.md"; vh cast frames "$t/cf2" "$q/film.mp4" >/dev/null 2>&1; rc4=$?
    if [ "$rc:$rc2:$rc3:$rc4" = 0:0:2:2 ] && [ -s "$t/hall.png" ] && uv run -q --no-project --with pillow python "$ROOT/tools/ci/py/assets_checks/cast_frames_layout.py" "$a" </dev/null
    then ok "cast frames: the cast's pictures on top (a set only when named), frames spread evenly below at the middle of each share, in the project's out/check; an unknown id or no cast picture is bad usage"
    else bad "cast frames ($rc:$rc2:$rc3:$rc4): $(printf '%s' "$a" | tail -c 300) | $b"; fi
    # a cutout whose transparent pixels still hold the chroma green it was keyed from is laid on grey, not shown green;
    # the video's path in --json is absolute, as project and out are
    ffmpeg -nostdin -v error -y -f lavfi -i "color=c=0x00ff00@0.0:s=100x100,format=rgba" -frames:v 1 "$t/clear.png"
    vh cast add "$q" ghost --kind prop --name g --ref "$t/clear.png=front" --source t --license own >/dev/null
    a=$(cd "$q" && vh cast frames . film.mp4 --id ghost --n 4 --json 2>&1); rc=$?
    if [ "$rc" = 0 ] && uv run -q --no-project --with pillow python "$ROOT/tools/ci/py/assets_checks/cast_frames_alpha.py" "$a" </dev/null
    then ok "cast frames: a transparent reference laid on grey, not on the green kept in its clear pixels; --json's paths all absolute"
    else bad "cast frames on a transparent reference ($rc): $(printf '%s' "$a" | tail -c 300)"; fi
  fi
  rm -rf "$t"
}
