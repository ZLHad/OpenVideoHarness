# shellcheck shell=bash

# the page tools beyond frames: HyperFrames' adapter where its runtime is installed, the music clock's and the time map's
# pages, the canvas-film engine's template (cues, covers, fonts, readcheck), the shot tools, and a Ctrl-C to each kind
film_engine_checks() {
  local t a rc
  film_chrome || { no_chrome "page tools"; return; }
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  if node -e 'import("./tools/film/host.mjs").then((m) => process.exit(m.findRuntime(process.cwd()) ? 0 : 1))' 2>/dev/null; then
    mkdir -p "$t/hf"
    cat > "$t/hf/index.html" <<'HTML'
<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;background:#000}.clip{position:absolute;inset:0}</style></head>
<body><div id="root" data-composition-id="main" data-start="0" data-duration="2" data-width="320" data-height="180">
<div class="clip" data-start="0" data-duration="1" data-track-index="1" style="background:#c33"></div>
<div class="clip" data-start="1" data-duration="1" data-track-index="1" style="background:#3c3"></div>
</div></body></html>
HTML
    a=$(vh frames "$t/hf" --at 0.5,1.5 --out "$t/hf/out" 2>&1); rc=$?
    if [ $rc = 0 ] && printf '%s' "$a" | grep -q "HyperFrames runtime" && python3 - "$t/hf/out" <<'PY'
import sys, zlib, struct
def first_pixel(f):   # the PNG's first pixel, enough to tell the two clips apart
    d = open(f, "rb").read(); i = 8; idat = b""
    while i < len(d):
        n, kind = struct.unpack(">I4s", d[i:i + 8]); body = d[i + 8:i + 8 + n]; i += 12 + n
        if kind == b"IHDR": bpp = {2: 3, 6: 4}[body[9]]
        if kind == b"IDAT": idat += body
    row = zlib.decompress(idat)
    return tuple(row[1:1 + bpp][:3])
a, b = first_pixel(sys.argv[1] + "/index-t0000.500.png"), first_pixel(sys.argv[1] + "/index-t0001.500.png")
sys.exit(0 if a[0] > 150 and a[1] < 100 and b[1] > 150 and b[0] < 100 else 1)
PY
    then ok "frames: a HyperFrames composition without window.film is drawn by its own runtime (clips shown by their data-start)"
    else bad "frames with the HyperFrames runtime (exit $rc): $(printf '%s' "$a" | tail -c 600)"; fi
  else skip "frames on a HyperFrames composition" "no HyperFrames runtime installed (styles/_swatch: npm ci)"; fi
  # the canvas-film engine's template (engines/canvas-film): two frames draw, each the same PNG drawn first and drawn after
  # the other (12.8 s is inside a page turn); a cue whose word is gone stops it in ready at once, naming the shot and the
  # cue; its reads and captions pass textcheck
  if python3 tools/audio/test_music_clock.py --film; then ok "music clock: live cues, reads, chapters and deterministic frames"; else bad "music clock page"; fi
  if python3 tools/audio/test_time_map.py --film; then ok "time map: live event cues move with the map, a map made on other music stops ready, deterministic frames"; else bad "time map page"; fi
  local c="$ROOT/engines/canvas-film/template" s0 pid left seen alive
  a=$(vh frames "$c" --at 4.9,12.8 --out "$t/cf1" 2>&1); rc=$?
  # a machine without the template's CJK faces (the Linux runner) draws in a fallback and says so, which is exit 1; that
  # alone is fine here, as the frames are still compared
  if [ $rc = 1 ] && printf '%s' "$a" | grep -q 'fonts this machine does not have' \
    && ! printf '%s\n' "$a" | grep -E 'while loading:|^  t=[0-9.]+ s:|just after the last frame' | grep -qv 'fonts this machine does not have'; then rc=0; fi
  vh frames "$c" --at 12.8,4.9 --out "$t/cf2" >/dev/null 2>&1
  if [ $rc = 0 ] && cmp -s "$t/cf1/film-t0004.900.png" "$t/cf2/film-t0004.900.png" && cmp -s "$t/cf1/film-t0012.800.png" "$t/cf2/film-t0012.800.png"
  then ok "canvas-film: the template draws, and a frame is the same PNG drawn first or after another (one inside a transition too)"
  else bad "canvas-film template frames (exit $rc): $(printf '%s' "$a" | tail -c 800)"; fi
  mkdir "$t/cfb" && cp -R "$c/." "$t/cfb/" && sed 's/"@a2:第二张"/"@a2:第三张"/' "$c/src/50-shots.js" > "$t/cfb/src/50-shots.js"
  s0=$SECONDS; a=$(vh frames "$t/cfb" --at 1 --out "$t/cfb/out" 2>&1); rc=$?
  case "$rc:$a" in
    2:*'shot S02 (o.two), cue "@a2:第三张"'*'it now reads'*) if [ $((SECONDS - s0)) -lt 60 ]; then ok "canvas-film: a cue whose word is gone stops it in ready ($((SECONDS - s0)) s), naming the shot, the cue and the line as it reads now"
      else bad "canvas-film: the broken cue was reported after $((SECONDS - s0)) s, not at once"; fi ;;
    *) bad "canvas-film with a broken cue: exit $rc: $(printf '%s' "$a" | tail -c 800)" ;;
  esac
  # no face of film.html on this machine: each missing face is named once, the 900 serif and its face for two dashes apart
  mkdir "$t/cfn" && cp -R "$c/." "$t/cfn/" && sed 's/local("[^"]*")/local("No Such Face CI")/g' "$c/film.html" > "$t/cfn/film.html"
  a=$(vh frames "$t/cfn" --at 1 --out "$t/cfn/out" 2>&1 | grep 'fonts this machine does not have')
  if printf '%s' "$a" | python3 -c '
import re, sys
m = re.search(r"drawn in a fallback: (.*) \(film\.html", sys.stdin.read()); L = m.group(1).split(" · ") if m else []
sys.exit(0 if len(L) == len(set(L)) == 8 and {"Film Serif 900", "Film Serif 900 for U+2013, U+2212"} <= set(L) else 1)'
  then ok "canvas-film: a machine without the faces names each missing face once (a face for a few characters says which)"
  else bad "canvas-film missing faces: $a"; fi
  a=$(vh textcheck "$c" --out "$t/cftc" 2>&1); rc=$?
  [ $rc = 0 ] && ok "canvas-film: textcheck passes the template's reads and captions" || bad "textcheck on the canvas-film template (exit $rc): $(printf '%s' "$a" | tail -c 800)"
  mkdir "$t/cfq" && cp -R "$c/." "$t/cfq/"
  a=$(vh cues "$t/cfq" --save 2>&1); rc=$?
  python3 - "$t/cfq/audio/timeline.zh.json" <<'PY'
import json, sys
p = sys.argv[1]; tl = json.load(open(p, encoding="utf-8"))
for s in tl["segments"]:
    if s["id"] in ("b1", "b2"):   # a new take: the last two lines 0.4 s later
        s["start"] = round(s["start"] + 0.4, 3); s["end"] = round(s["end"] + 0.4, 3)
        for w in s.get("words", []): w["start"] = round(w["start"] + 0.4, 3); w["end"] = round(w["end"] + 0.4, 3)
tl["duration"] = round(tl["duration"] + 0.4, 3)
json.dump(tl, open(p, "w", encoding="utf-8"), ensure_ascii=False)
PY
  b=$(vh cues "$t/cfq" 2>&1); rc2=$?
  if [ $rc = 0 ] && [ $rc2 = 0 ] && grep -q '"timeline_sha256": "[0-9a-f]\{64\}"' "$t/cfq/out/cues.json" && printf '%s' "$a" | grep -q 'S02.o.one *@a2:第一张' \
    && printf '%s' "$b" | grep -q 'another take of the narration): 7 moved, 0 new, 0 gone' && printf '%s' "$b" | grep -q 'S03.at .*(+0.400)'
  then ok "cues: the template's cues in order, saved with the timeline's sha256; a new take says which moved and by how much"
  else bad "cues on the canvas-film template: exit $rc / $rc2: $(printf '%s' "$a$b" | tail -c 800)"; fi
  a=$(vh cues "$ROOT/tools/film/fixture/index.html" 2>&1); rc=$?
  [ $rc = 2 ] && printf '%s' "$a" | grep -q 'gives no window.film.cues' && ok "cues: a page without window.film.cues exits 2 and says so" || bad "cues on a page without cues: exit $rc: $a"
  # covers picked by cue: the template's cover A is drawn into out/covers; a longer opening (every line 0.4 s later) moves
  # its time with the narration, and the picture it takes stays the same (only the grain, a function of t, differs)
  mkdir "$t/cov" && cp -R "$c/." "$t/cov/"
  a=$(vh frames "$t/cov" --covers --out "$t/cov/c1" 2>&1); rc=$?
  python3 - "$t/cov/audio/timeline.zh.json" <<'PY'
import json, sys
p = sys.argv[1]; tl = json.load(open(p, encoding="utf-8"))
for s in tl["segments"]:
    s["start"] = round(s["start"] + 0.4, 3); s["end"] = round(s["end"] + 0.4, 3)
    for w in s.get("words", []): w["start"] = round(w["start"] + 0.4, 3); w["end"] = round(w["end"] + 0.4, 3)
tl["duration"] = round(tl["duration"] + 0.4, 3)
json.dump(tl, open(p, "w", encoding="utf-8"), ensure_ascii=False)
PY
  b=$(vh frames "$t/cov" --covers --out "$t/cov/c2" 2>&1)
  t1=$(printf '%s' "$a" | sed -n 's/.*(cover A at \([0-9.]*\) s.*/\1/p'); t2=$(printf '%s' "$b" | sed -n 's/.*(cover A at \([0-9.]*\) s.*/\1/p')
  same=1; if command -v ffmpeg >/dev/null; then
    p=$(ffmpeg -v info -nostdin -i "$t/cov/c1/A.png" -i "$t/cov/c2/A.png" -lavfi psnr -f null - 2>&1 | sed -n 's/.*average:\([0-9.inf]*\).*/\1/p')
    python3 -c "import sys; v = sys.argv[1]; sys.exit(0 if v == 'inf' or float(v or 0) >= 30 else 1)" "$p" || same=0
  fi
  if [ -s "$t/cov/c1/A.png" ] && [ -n "$t1" ] && python3 -c "import sys; sys.exit(0 if abs(float(sys.argv[2]) - float(sys.argv[1]) - 0.4) < 0.002 else 1)" "$t1" "$t2" && [ $same = 1 ]
  then ok "covers: drawn into out/covers by cue; a longer opening moves the cover with the narration (+0.4 s) to the same picture"
  else bad "covers on the canvas-film template (exit $rc; $t1 → $t2, psnr ${p:-}): $(printf '%s' "$a$b" | tail -c 600)"; fi
  # --no-title: the same cover without its title (a clean background): the rows above the title's band are the same picture
  # (PSNR ≥ 40 dB; a second page need not rasterise byte for byte, as GitHub's macOS runner showed), the title's rows differ. --ratios: each ratio a crop at its own size (short side 1080 at --dpr 1), and a ratio that is
  # not one stops before any browser. A page whose cover(id) takes no options (an engine copied before) is not passed off
  # as clean. s.cover: a shot that paints a mark when s.cover is set leaves the film's frames byte for byte the template's
  # (at the cover's own t too), and the mark is in the cover, titled or clean
  a=$(vh frames "$c" --covers --out "$t/cnt" 2>&1); b=$(vh frames "$c" --covers --no-title --out "$t/cnt" 2>&1); rc=$?
  if ! command -v ffmpeg >/dev/null; then skip "covers --no-title compared with the titled cover" "no ffmpeg"
  elif [ -s "$t/cnt/A.png" ] && [ -s "$t/cnt/A-clean.png" ] && printf '%s' "$b" | grep -q '(cover A at [0-9.]* s, no title)' && python3 - "$t/cnt/A.png" "$t/cnt/A-clean.png" <<'PY'
import re, struct, subprocess, sys
def psnr(y, h):   # the two covers on rows y..y+h (two pages, so the same picture to within rasterising, not always byte for byte)
    f = f"[0:v]crop=iw:{h}:0:{y}[a];[1:v]crop=iw:{h}:0:{y}[b];[a][b]psnr"
    r = subprocess.run(["ffmpeg", "-nostdin", "-i", sys.argv[1], "-i", sys.argv[2], "-filter_complex", f, "-f", "null", "-"], capture_output=True, text=True)
    m = re.search(r"average:(inf|[0-9.]+)", r.stderr)
    return None if r.returncode or not m else float(m.group(1))   # a failed or unread comparison is no comparison
hs = [struct.unpack(">I", open(p, "rb").read()[20:24])[0] for p in sys.argv[1:3]]
top, band = psnr(0, 700), psnr(880, 120)
sys.exit(0 if hs == [1080, 1080] and top is not None and band is not None and top >= 40 and band < 30 else 1)
PY
  then ok "covers --no-title: the cover without its title, the same picture above the title's band, <id>-clean.png"
  else bad "covers --no-title (exit $rc): $(printf '%s' "$a$b" | tail -c 600)"; fi
  a=$(vh frames "$c" --covers --ratios 9:16,3:4,4:3 --out "$t/crat" 2>&1); rc=$?
  [ $rc = 1 ] && printf '%s' "$a" | grep -q 'fonts this machine does not have' && ! printf '%s\n' "$a" | grep -q '^  cover A' && rc=0
  b=$(vh frames "$c" --covers --ratios 9-16 2>&1); rc2=$?
  if [ $rc = 0 ] && [ $rc2 = 2 ] && printf '%s' "$b" | grep -q 'write them as 9:16' && printf '%s' "$a" | grep -q '9:16 1080x1920: a crop of the 1920x1080 picture' \
    && python3 - "$t/crat" <<'PY'
import struct, sys
size = lambda f: struct.unpack(">II", open(f"{sys.argv[1]}/{f}", "rb").read()[16:24])
sys.exit(0 if (size("A-9x16.png"), size("A-3x4.png"), size("A-4x3.png")) == ((1080, 1920), (1080, 1440), (1440, 1080)) else 1)
PY
  then ok "covers --ratios: each ratio a crop of the cover at its own size (9:16 1080x1920, 3:4, 4:3), said to be a crop; a malformed ratio exits 2"
  else bad "covers --ratios (exit $rc / $rc2): $(printf '%s' "$a$b" | tail -c 600)"; fi
  mkdir "$t/cold" && cp -R "$c/." "$t/cold/" && sed 's/cover(id, o) { return cover(id, o || {}); }/cover(id) { cover(id); }/' "$c/src/90-main.js" > "$t/cold/src/90-main.js"
  a=$(vh frames "$t/cold" --covers --no-title --out "$t/cold/o" 2>&1); rc=$?
  case "$rc:$a" in 1:*"cover A: the page drew its cover without saying it left the title out"*) [ ! -e "$t/cold/o/A-clean.png" ] && ok "covers --no-title: a cover(id) that takes no options is named, not passed off as clean" || bad "covers --no-title on an old cover(id) still wrote a clean cover" ;;
    *) bad "covers --no-title on an old cover(id) (exit $rc): $(printf '%s' "$a" | tail -c 500)" ;; esac
  mkdir "$t/cid" && cp -R "$c/." "$t/cid/" && cat >> "$t/cid/src/50-shots.js" <<'JS'
for (const S of SHOTS) { const d = S.draw; S.draw = (t, s) => { d(t, s); if (s.cover === "A") rect(-200, -200, 400, 400, { fill: "#FF00FF" }); }; }
JS
  ct=$(vh frames "$c" --covers --out "$t/cid/x" 2>&1 | sed -n 's/.*(cover A at \([0-9.]*\) s.*/\1/p' | head -1)
  vh frames "$c" --at "4.9,${ct:-10}" --out "$t/cid/f0" >/dev/null 2>&1; vh frames "$t/cid" --at "4.9,${ct:-10}" --out "$t/cid/f1" >/dev/null 2>&1
  vh frames "$t/cid" --covers --out "$t/cid/c" >/dev/null 2>&1; vh frames "$t/cid" --covers --no-title --out "$t/cid/c" >/dev/null 2>&1
  n0=$(find "$t/cid/f0" -name '*.png' 2>/dev/null | wc -l | tr -d ' '); same=1
  for f in "$t/cid/f0"/*.png; do cmp -s "$f" "$t/cid/f1/${f##*/}" || same=0; done
  if [ "$n0" = 2 ] && [ $same = 1 ] && python3 - "$t/cid/c/A.png" "$t/cid/c/A-clean.png" "$t/cid/f1" <<'PY'
import glob, struct, sys, zlib
def first_pixel(p):   # the top-left pixel: row 0's first pixel is stored as it is under every PNG filter
    d = open(p, "rb").read(); i, z = 8, b""
    while i < len(d):
        n, k = struct.unpack(">I4s", d[i:i + 8])
        if k == b"IDAT": z += d[i + 8:i + 8 + n]
        i += 12 + n
    return tuple(zlib.decompress(z)[1:4])
m = lambda p: first_pixel(p) == (255, 0, 255)
sys.exit(0 if m(sys.argv[1]) and m(sys.argv[2]) and not any(m(f) for f in glob.glob(sys.argv[3] + "/*.png")) else 1)
PY
  then ok "s.cover: a shot sees the cover's id only while a cover is drawn; the film's frames stay the template's, byte for byte (at the cover's t too)"
  else bad "s.cover on the canvas-film template (frames $n0, same $same, cover at ${ct:-?} s)"; fi
  # the default title for a ratio is laid out at the size txt() draws (never under FILM.minText): with an 80 px floor, a
  # 20-character title that would need 48 px in 9:16 is broken onto two lines at 80 px instead of running off both sides;
  # one that cannot fit even so (a word wider than the cover) stops ready, naming the cover and the ratio
  mkdir "$t/cmt" && cp -R "$c/." "$t/cmt/" && cat >> "$t/cmt/src/50-shots.js" <<'JS'
FILM.minText = 80;
COVERS.length = 0;
COVERS.push({ id: "L", at: "@a2:第二张+0.6", title: { text: ["二十个字的标题二十个字的标题二十个字的"], size: 80, x: 960, y: 1000, align: "center" }, ratios: { "3:4": {} } });
JS
  # (a browser that stops painting is a stall of the machine, not of the page: frames says so at --frame-timeout and the run
  # is tried once more, said in the line; each run is reported on its own)
  a=$(vh frames "$t/cmt" --covers --ratios 9:16,3:4 --frame-timeout 60 --out "$t/cmt/o" 2>&1); rc=$?; again=""
  case "$rc:$a" in 2:*"(--frame-timeout)"*|2:*"the page does not answer"*) again=" (tried again: $(printf '%s\n' "$a" | tail -1))"; a=$(vh frames "$t/cmt" --covers --ratios 9:16,3:4 --frame-timeout 60 --out "$t/cmt/o" 2>&1); rc=$? ;; esac
  [ $rc = 1 ] && printf '%s' "$a" | grep -q 'fonts this machine does not have' && ! printf '%s\n' "$a" | grep -q '^  cover L' && rc=0
  mkdir "$t/cmt2" && cp -R "$t/cmt/." "$t/cmt2/" && echo 'COVERS[0].title.text = ["Supercalifragilisticexpialidocious-and-more"]; COVERS[0].title.size = 60;' >> "$t/cmt2/src/50-shots.js"
  b=$(vh frames "$t/cmt2" --at 1 --out "$t/cmt2/o" 2>&1); rc2=$?
  if [ $rc = 0 ] && [ "$(printf '%s\n' "$a" | grep -c 're-set for it on 2 lines')" = 2 ] && [ $rc2 = 2 ] \
    && printf '%s' "$b" | grep -q 'cover L (3:4): the cover.s title does not fit 1080 x 1440 at 80 px or more (FILM.minText).*give it ratios\["3:4"\].title'
  then ok "covers --ratios: the default title is laid out at the size drawn (FILM.minText), broken onto more lines when too wide; one that cannot fit stops ready$again"
  else bad "covers --ratios default title under the text floor: the covers (exit $rc$again): $(printf '%s' "$a" | tail -c 500) | the title that cannot fit (exit $rc2): $(printf '%s' "$b" | tail -c 400)"; fi
  # a page whose size is only in window.film (1080x1920, its HTML says nothing): the drawing ratio comes from that size, so
  # its 4:3 crop (1080x810) is drawn at 1.333x and not scaled up from 1x
  mkdir "$t/ctall" && cat > "$t/ctall/film.html" <<'HTML'
<!doctype html><html><head><style>html, body { margin: 0; background: #224; }</style></head><body><script>
window.film = { width: 1080, height: 1920, duration: 2, frame() {}, covers: [{ id: "A", t: 0 }],
  cover(id, o) { return o && o.ratio === "4:3" ? { id, t: 0, title: false, crop: [0, 555, 1080, 810], size: [1440, 1080] } : { id, t: 0, title: false }; } };
</script></body></html>
HTML
  a=$(vh frames "$t/ctall" --covers --ratios 4:3 --out "$t/ctall/o" 2>&1); rc=$?
  if [ $rc = 0 ] && printf '%s' "$a" | grep -q '1080x1920 (drawn @1.333x for the crops)' && ! printf '%s' "$a" | grep -q 'scaled up' \
    && python3 -c "import struct, sys; sys.exit(0 if struct.unpack('>II', open(sys.argv[1], 'rb').read()[16:24]) == (1440, 1080) else 1)" "$t/ctall/o/A-4x3.png"
  then ok "covers --ratios: the drawing ratio follows the page's own size (window.film.width and height), not its HTML's"
  else bad "covers --ratios on a page sized by window.film (exit $rc): $(printf '%s' "$a" | tail -c 600)"; fi
  mkdir "$t/chp" && cp -R "$c/." "$t/chp/"
  a=$(vh cues "$t/chp" --chapters 2>&1); rc=$?
  if [ $rc = 0 ] && printf '%s' "$a" | grep -q '^  0:00 挂在字上' && printf '%s' "$a" | grep -q '^  0:11 翻一页' && printf '%s' "$a" | grep -q 'at least three'; then ok "cues --chapters: the engine's chapters as a description's list, half a second early, with YouTube's conditions"
  else bad "cues --chapters: exit $rc: $(printf '%s' "$a" | tail -c 500)"; fi
  # bin/vh fonts check on a font with only "A" and "B" (tools/film/fixture/fonts/ab.ttf): from 1 s the canvas draws a "C" and
  # U+10FFFD, the DOM a "D"; before that everything is in the font. render says the same, without failing
  a=$(vh fonts check "$ROOT/tools/film/fixture/glyphs.html" --out "$t/fo" 2>&1); rc=$?
  b=$(vh fonts check "$ROOT/tools/film/fixture/glyphs.html" --at 0.5 --out "$t/fo" 2>&1); rc2=$?
  if [ $rc = 1 ] && printf '%s' "$a" | grep -q 'not in "Fix AB", drawn in .*: C D' && printf '%s' "$a" | grep -q 'no font on this machine has 1 character.*U+10FFFD' \
    && [ $rc2 = 0 ] && printf '%s' "$b" | grep -q 'all in "Fix AB"'
  then ok "fonts check: characters a font lacks are named, on a canvas and in the DOM (another font draws them, or none: exit 1); none, exit 0"
  else bad "fonts check on its fixture: exit $rc / $rc2: $(printf '%s' "$a$b" | tail -c 900)"; fi
  if command -v ffmpeg >/dev/null; then
    a=$(vh render "$ROOT/tools/film/fixture/glyphs.html" --workers 2 --gop 30 --out "$t/fo/g.mp4" 2>&1); rc=$?
    [ $rc = 0 ] && printf '%s' "$a" | grep -q '2 workers' && printf '%s' "$a" | grep -q 'glyphs: characters not drawn in the font' && printf '%s' "$a" | grep -q 'C D' \
      && ok "render: says which characters were drawn in another font, or in none (two workers' findings as one), and still renders" \
      || bad "render on the glyph fixture: exit $rc: $(printf '%s' "$a" | tail -c 700)"
  fi
  if command -v uv >/dev/null; then
    a=$(vh fonts subset "$ROOT/tools/film/fixture/glyphs.html" --font "$ROOT/tools/film/fixture/fonts/ab.ttf" --family "Fix AB" --out "$t/fs" 2>&1); rc=$?
    [ $rc = 0 ] && [ -s "$t/fs/OVHFixtureAB-Regular.subset.woff2" ] && printf '%s' "$a" | grep -q 'src: url(".*OVHFixtureAB-Regular.subset.woff2") format("woff2")' \
      && ok "fonts subset: a font cut to the project's characters as woff2, with its src line" || bad "fonts subset: exit $rc: $(printf '%s' "$a" | tail -c 600)"
    a=$(vh fonts list --all 2>&1); rc=$?
    [ $rc = 0 ] && printf '%s' "$a" | tail -1 | grep -q '^fonts: [0-9]* face(s)' && ok "fonts list: the faces on this machine by their local() names" || bad "fonts list: exit $rc: $(printf '%s' "$a" | tail -c 400)"
  else skip "fonts subset and list" "no uv"; fi
  mkdir "$t/cfr" && cp -R "$c/." "$t/cfr/"
  a=$(vh readcheck "$t/cfr" 2>&1); rc=$?
  if [ $rc = 0 ] && [ ! -e "$t/cfr/out/texts.json" ] && printf '%s' "$a" | grep -q 'subtitle'; then ok "canvas-film: readcheck judges the page's reads and captions using a private temporary snapshot"
  else bad "readcheck on a canvas-film project (exit $rc): $(printf '%s' "$a" | tail -c 800)"; fi
  # a HUD card over the cut S01 -> S02 (a settle), drawn by both shots with overlay: true, is one read over its whole time on
  # screen (4.4-8.6 s), not two pieces cut at the shots (the second 1.46 s, a false FAIL); an ordinary read still keeps to its
  # shot (S02's title: from the end of the settle in, 7.138 s, to the next cut, 12.283 s); textcheck samples the card on
  # both sides of the cut and finds it at each
  mkdir "$t/cfh" && cp -R "$c/." "$t/cfh/" && cat >> "$t/cfh/src/50-shots.js" <<'JS'
for (const S of SHOTS.slice(0, 2)) { const d = S.draw; S.draw = (t, s) => { d(t, s); label(t, 4.0, "跨镜头的字卡", 1300, 250, { size: 48, until: 9.0, overlay: true }); }; }
JS
  a=$(vh readcheck "$t/cfh" --out "$t/cfh-texts.json" 2>&1); rc=$?
  b=$(vh textcheck "$t/cfh" --out "$t/cfh-tc" 2>&1); rc2=$?
  if [ $rc = 0 ] && [ $rc2 = 0 ] && python3 - "$t/cfh-texts.json" "$t/cfh-tc/textcheck.json" <<'PY'
import json, sys
texts = json.load(open(sys.argv[1], encoding="utf-8"))
span = lambda s: [(x["start"], x["end"]) for x in texts if x["text"] == s]
r = next(r for r in json.load(open(sys.argv[2], encoding="utf-8"))["reads"] if r["text"] == "跨镜头的字卡")
ts = [q["t"] for q in r["samples"] if q["found"]]
sys.exit(0 if span("跨镜头的字卡") == [(4.4, 8.6)] and span("说到哪张，哪张落下") == [(7.138, 12.283)]
         and len(ts) == len(r["samples"]) and min(ts) < 6.638 < max(ts) else 1)
PY
  then ok "canvas-film: an overlay read spans the cut it is drawn across (readcheck), ordinary reads keep to their shot, and textcheck samples it on both sides"
  else bad "canvas-film overlay read (exit $rc / $rc2): $(printf '%s' "$a$b" | tail -c 800)"; fi
  # A too-short read still exports successfully; checking it fails. Outputs are independent, including concurrent runs,
  # and an existing manual snapshot is never replaced without --force. The output folder must not change the BRIEF's pace,
  # nor the check the export hint names (a file outside the project: --pace and a quoted path). A page with no texts is
  # nothing to check (2, not the 1 of a text under the floor); no browser names the remedies, not bin/vh readcheck itself.
  a=$(python3 - "$VH_BASH" "$ROOT" "$t" <<'PYREAD'
import json, pathlib, shlex, subprocess, sys
bash, root, tmp = sys.argv[1:]
p = pathlib.Path(tmp) / "readcheck args"; p.mkdir()
(p / "film.html").write_text('<!doctype html><head><meta name="viewport" content="width=320,height=180"></head><script>'
    'window.film={duration:4,frame(){},texts:[{id:"label",text:"CLAUDE.md router",start:0,end:1.6},'
    '{id:"short",text:"Too short",start:2,end:2.3}]};</script>', encoding="utf-8")
(p / "BRIEF.md").write_text("# BRIEF\n- Pace: relaxed\n", encoding="utf-8")
(p / "out").mkdir(); default = p / "out" / "texts.json"
manual = '[{"text":"hand edited","start":0,"end":3}]'; default.write_text(manual, encoding="utf-8")
cmd = [bash, str(pathlib.Path(root) / "bin" / "vh"), "readcheck"]
def run(args, code):
    r = subprocess.run(cmd + list(map(str, args)), capture_output=True, text=True)
    assert r.returncode == code, (args, r.returncode, r.stdout, r.stderr)
    return r.stdout + r.stderr
def exported(file):
    assert [i["id"] for i in json.loads(file.read_text(encoding="utf-8"))] == ["label", "short"], file
out = run([p], 1)
assert "WARN label" in out and "FAIL short" in out and "Pace in" in out, out
assert default.read_text(encoding="utf-8") == manual
run([p, "--export"], 2)
assert default.read_text(encoding="utf-8") == manual
out = run(["--export", p, "--force"], 0); exported(default)
assert "exported; check it with" in out and "FAIL short" not in out and "--pace" not in out, out
outside = pathlib.Path(tmp) / "outside export.json"
out = run([p, "--export", "--out", outside], 0); exported(outside)
hint = out.split("check it with ")[1].strip()
assert hint == "bin/vh readcheck " + shlex.quote(str(outside)) + " --pace relaxed", out
out = run(shlex.split(hint)[2:], 1)
assert "pace relaxed, --pace" in out and "WARN label" in out, out
r = subprocess.run([sys.executable, str(pathlib.Path(root) / "tools" / "readcheck.py"), "--browser", "", str(p)], capture_output=True, text=True)
assert r.returncode == 2 and "CHROME_PATH" in r.stderr and "run it as bin/vh" not in r.stderr, (r.returncode, r.stderr)
bare = pathlib.Path(tmp) / "readcheck no texts"; bare.mkdir()
(bare / "film.html").write_text('<!doctype html><head><meta name="viewport" content="width=320,height=180"></head><script>'
    'window.film={duration:2,frame(){}};</script>', encoding="utf-8")
out = run([bare], 2)
assert "gives no window.film.texts" in out and "NOT CHECKED" in out, out
saved = default.read_bytes()
custom = pathlib.Path(tmp) / "outside project.json"
out = run(["--out", custom, p], 1); exported(custom)
assert "Pace in" in out and "WARN label" in out, out
out = run([p, "--out", custom], 2)
assert "exists" in out and "--force" in out, out
run([p / "film.html", "--out", custom, "--force", "--pace", "brisk"], 1)
folder = pathlib.Path(tmp) / "export folder"; folder.mkdir()
run(["--out=" + str(folder), "--export", p], 0); exported(folder / "texts.json")
invalid = p / "invalid.json"
run([p, "--export", "--out", invalid, "--pace", "fast"], 2)
assert not invalid.exists()
# Two distinct outputs stay distinct; two writers to the same output have one success and one refusal (exclusive create).
for names, codes in ((["one.json", "two.json"], [0, 0]), (["shared.json", "shared.json"], [0, 2])):
    procs = [(p / name, subprocess.Popen(cmd + [str(p), "--export", "--out", str(p / name)],
             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)) for name in names]
    got = []
    for f, proc in procs:
        stdout, stderr = proc.communicate(); got.append(proc.returncode)
        assert proc.returncode in codes, (stdout, stderr)
        exported(f)
    assert sorted(got) == codes, got
assert default.read_bytes() == saved
print("canvas-film readcheck: export/check, custom outputs, original Pace (in the export hint too), --force, concurrent writers, a page with no texts, no browser")
PYREAD
  ); rc=$?
  if [ $rc = 0 ]; then ok "$a"; else bad "readcheck export/output regression: $a"; fi
  a=$(node "$ROOT/tools/test_film_gpu_loss.mjs" 2>&1); rc=$?
  case $rc in
    0) ok "a lost GPU (the GPU process crashed on demand, 5 times in a browser): the page is loaded again, its cached canvas with it; a page ending its own WebGL contexts, too many contexts and a canvas too large are left alone" ;;
    3) no_chrome "a lost GPU" ;;
    *) bad "a lost GPU (exit $rc): $(printf '%s' "$a" | grep -v '^ok ' | tail -c 800)" ;;
  esac
  if command -v uv >/dev/null; then
    if python3 "$ROOT/tools/test_film_shots.py"; then ok "film shots: resolved times, real frames, source precedence and errors"; else bad "film shots"; fi
  else skip "film shots" "needs uv (Pillow for storyboard/rhythm)"; fi
  # Ctrl-C while a page is loading: the browser's profile folder goes too (Node would otherwise die without cleaning up)
  printf '%s\n' '<!doctype html><title>hang</title><script>window.film = { duration: 2, ready: new Promise(() => {}), frame() {} };</script>' > "$t/hang.html"
  mkdir -p "$t/tmpd"
  TMPDIR="$t/tmpd" "$VH_BASH" "$ROOT/bin/vh" frames "$t/hang.html" --at 1 --out "$t/hang-out" >/dev/null 2>&1 & pid=$!
  for _ in $(seq 1 120); do ls -d "$t/tmpd"/vh-textcheck-* >/dev/null 2>&1 && break; sleep 0.25; done
  seen=$(ls -d "$t/tmpd"/vh-textcheck-* 2>/dev/null | wc -l | tr -d ' ')   # a browser was up: otherwise this tests nothing
  sleep 1; kill -INT "$pid" 2>/dev/null; wait "$pid"; rc=$?; sleep 1
  left=$(ls -d "$t/tmpd"/vh-textcheck-* 2>/dev/null | wc -l | tr -d ' '); alive=$(pgrep -f "$t/tmpd" | wc -l | tr -d ' ')
  [ "$seen" -ge 1 ] && [ "$rc" = 130 ] && [ "$left" = 0 ] && [ "$alive" = 0 ] && ok "frames stopped with Ctrl-C ends (exit 130), leaving no browser profile and no Chrome behind" \
    || bad "frames after Ctrl-C: a browser seen $seen, exit $rc, $left profile folder(s) and $alive Chrome process(es) left"
  pkill -KILL -f "$t/tmpd" 2>/dev/null
  # the same Ctrl-C sent to the whole process group, as a terminal sends it, while readcheck or rhythm waits for the page:
  # exit 130, no traceback, no profile and no Chrome left (Python killed node 0.25 s in; uv run could exit 2 instead)
  mkdir -p "$t/hangp" "$t/tmpc" && cp "$t/hang.html" "$t/hangp/film.html"
  for c in readcheck rhythm; do
    if [ $c = rhythm ] && ! command -v uv >/dev/null; then skip "rhythm stopped with Ctrl-C" "needs uv"; continue; fi
    a=$(python3 - "$t/tmpc" "$VH_BASH" "$ROOT/bin/vh" $c "$t/hangp" <<'PY'
import glob, os, signal, subprocess, sys, time
tmp, cmd = sys.argv[1], sys.argv[2:]
p = subprocess.Popen(cmd, start_new_session=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, env=dict(os.environ, TMPDIR=tmp))
for _ in range(120):
    if glob.glob(f"{tmp}/vh-textcheck-*") or p.poll() is not None: break
    time.sleep(0.25)
seen = len(glob.glob(f"{tmp}/vh-textcheck-*")); time.sleep(1)
try: os.killpg(p.pid, signal.SIGINT)
except OSError: pass   # it ended before the Ctrl-C: the exit code below says how
err = p.communicate(timeout=30)[1]; time.sleep(0.5)
print(seen, p.returncode, len(glob.glob(f"{tmp}/vh-textcheck-*")), "Traceback" in err, repr(err.strip()[-200:]))
PY
)
    alive=$(pgrep -f "$t/tmpc" | wc -l | tr -d ' ')
    want=130; [ $c = readcheck ] || want=-2   # rhythm runs through uv (on_ctrl_c): bin/vh ends by SIGINT itself
    case "$alive $a" in "0 1 $want 0 False "*) ok "$c stopped with Ctrl-C (to the process group) ends with $want and no traceback, leaving no browser profile and no Chrome" ;;
      *) bad "$c after Ctrl-C (Chrome left, browsers seen, exit, profiles left, traceback): $alive $a" ;; esac
    pkill -KILL -f "$t/tmpc" 2>/dev/null
  done
  # Ctrl-C while the profile folder is being removed (a preload sends SIGINT as the removal starts): the folder still goes
  # whole, and the Ctrl-C still ends the process (before, the listeners were gone by then and node died half way through)
  printf '%s\n' 'import fs from "node:fs"; const rm = fs.rmSync; let sent = false;' \
    'fs.rmSync = function (p, ...r) { if (!sent && /vh-textcheck-/.test(String(p))) { sent = true; process.kill(process.pid, "SIGINT"); } return rm.call(this, p, ...r); };' > "$t/rmsig.mjs"
  printf '%s\n' '<!doctype html><canvas id="c" width="64" height="36"></canvas><script>const x = document.getElementById("c").getContext("2d");' \
    'window.film = { duration: 2, frame() { x.fillStyle = "#345"; x.fillRect(0, 0, 64, 36); } };</script>' > "$t/one.html"
  mkdir -p "$t/tmpr"
  TMPDIR="$t/tmpr" NODE_OPTIONS="--import=$t/rmsig.mjs" "$VH_BASH" "$ROOT/bin/vh" frames "$t/one.html" --at 0.5 --out "$t/one-out" >/dev/null 2>&1; rc=$?; sleep 0.5
  left=$(ls -d "$t/tmpr"/vh-textcheck-* 2>/dev/null | wc -l | tr -d ' '); alive=$(pgrep -f "$t/tmpr" | wc -l | tr -d ' ')
  [ "$rc" = 130 ] && [ "$left" = 0 ] && [ "$alive" = 0 ] && ok "Ctrl-C while the browser profile is being removed: the folder goes whole, then the process ends (exit 130)" \
    || bad "Ctrl-C during the profile's removal: exit $rc, $left profile folder(s) and $alive Chrome process(es) left"
  pkill -KILL -f "$t/tmpr" 2>/dev/null
  # Ctrl-C after the last browser closed (determinism comparing its frames, synchronous work): the process ends at once,
  # not after the comparisons (a signal listener left in place would hold the signal until the event loop turned again).
  # 32 moments: their comparisons (an ffmpeg each, as D draws without the host's clock) take 1.6 s on an M3 Max and longer
  # on CI's runners, time enough to be caught at 0.1 s; the 95 there were took a minute to draw on GitHub's macOS runner
  printf '%s\n' '<!doctype html><canvas id="c" width="64" height="36"></canvas><script>const x = document.getElementById("c").getContext("2d");' \
    'window.film = { duration: 2, frame(t) { x.fillStyle = `rgb(${Math.floor(Math.random() * 255)},90,${Math.floor(t * 100)})`; x.fillRect(0, 0, 64, 36); } };</script>' > "$t/rnd.html"
  # Up to three tries to catch the comparisons; never caught, it is a failure on CI (CI=true) and a skip elsewhere
  seen=0
  for _ in 1 2 3; do
    "$VH_BASH" "$ROOT/bin/vh" determinism "$t/rnd.html" --at "$(seq -s, 0.02 0.06 1.9 | sed 's/,$//')" --out "$t/rnd-out" >/dev/null 2>&1 & pid=$!
    for _ in $(seq 1 600); do if pgrep -P "$pid" -f psnr >/dev/null 2>&1; then seen=1; break; fi; kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
    [ $seen = 1 ] && break
    wait "$pid" 2>/dev/null
  done
  if [ $seen = 1 ]; then kill -INT "$pid" 2>/dev/null; wait "$pid"; rc=$?
    [ "$rc" = 130 ] && ok "determinism stopped with Ctrl-C while comparing ends at once (exit 130)" || bad "determinism after Ctrl-C while comparing: exit $rc (it went on)"
  elif [ "${CI:-}" = true ]; then bad "Ctrl-C while determinism compares: the comparisons were not caught running in 3 tries (on CI a failure, not a skip)"
  else skip "Ctrl-C while determinism compares" "the comparisons were not caught running in 3 tries"; fi
  rm -rf "$t"
}
