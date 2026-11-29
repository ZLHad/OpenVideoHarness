# shellcheck shell=bash

# an edit list's chunk cache (tools/film/cache.mjs), on one small edit list (three images, a page that loads a picture,
# a clip) in five renders: a page that missed a file keeps none of its chunks; a render again takes every chunk, the same
# bytes; a chunk changed in the cache, an image changed, a byte added to the clip and the page's picture changed each draw
# their own chunk again, the rest taken; --fresh draws them all; every setting is in a key, the browser not in footage's;
# --cache-max prunes, clean clears. Few renders: a macOS runner starts each browser cold
edit_cache_checks() {
  local t q a b c d e key rc rc2 rc3 rc4 rc5
  command -v ffmpeg >/dev/null || { skip "an edit list's chunk cache" "no ffmpeg"; return; }
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); q="$t/k"
  mkdir -p "$q/img" "$q/assets/footage/cam" && printf '# BRIEF\n' > "$q/BRIEF.md"
  png() { python3 -c 'import struct, sys, zlib; c = bytes.fromhex(sys.argv[2]); raw = b"".join(b"\x00" + c * 160 for _ in range(90))
k = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
open(sys.argv[1], "wb").write(b"\x89PNG\r\n\x1a\n" + k(b"IHDR", struct.pack(">IIBBBBB", 160, 90, 8, 2, 0, 0, 0)) + k(b"IDAT", zlib.compress(raw)) + k(b"IEND", b""))' "$1" "$2"; }
  png "$q/img/a.png" c83c3c; png "$q/img/b.png" 3cb43c; png "$q/img/c.png" 3c50c8; png "$t/logo.png" ffffff
  ffmpeg -v error -y -f lavfi -i testsrc2=s=160x90:r=30:d=1 -vf "format=yuv420p,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv" \
    -c:v libx264 -crf 18 -g 30 -keyint_min 30 -sc_threshold 0 -flags +cgop -color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709 \
    -movflags +faststart "$q/assets/footage/cam/clip.mp4"
  printf '{"v": 1, "id": "cam", "file": "clip.mp4", "rate": "30", "frames": 30, "duration": 1.0, "size": [160, 90], "color": ["tv", "bt709", "bt709", "bt709"], "assumed": [], "audio": null, "words": null}\n' > "$q/assets/footage/cam/clip.json"
  printf '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=160, height=90"><style>html,body{margin:0}canvas{display:block}</style></head><body><canvas id="c" width="160" height="90"></canvas><img id="logo" src="img/logo.png" style="display:none"><script>const x = document.getElementById("c").getContext("2d"), im = document.getElementById("logo");
window.film = { duration: 1, ready() { return new Promise((ok) => { if (im.complete) ok(); else { im.onload = ok; im.onerror = ok; } }); },
  frame(t) { x.fillStyle = "#123"; x.fillRect(0, 0, 160, 90); if (im.naturalWidth) x.drawImage(im, 40, 20, 40, 40); } };</script></body></html>\n' > "$q/logo.html"
  printf '{"v": 1, "fps": 30, "size": [160, 90], "sources": {"a": {"image": "img/a.png"}, "b": {"image": "img/b.png"}, "c": {"image": "img/c.png"}, "logo": {"page": "logo.html", "clock": "local"}, "cam": {"clip": "assets/footage/cam"}}, "tracks": [{"id": "V1", "entries": [{"id": "S01", "src": "a", "dur": 0.2}, {"id": "S02", "src": "b", "dur": 0.2}, {"id": "S03", "src": "c", "dur": 0.2}, {"id": "S04", "src": "logo", "dur": 0.4}, {"id": "S05", "src": "cam", "dur": 0.2}]}]}\n' > "$q/edit.json"
  flags() { python3 -c 'import json, sys; d = json.load(open(sys.argv[1])); print(d.get("cached_chunks"), " ".join(r["entry"] + ":" + "".join("c" if c.get("cached") else "d" for c in r["chunks"]) for r in d["runs"]))' "$1"; }
  same() { python3 - "$1" "$2" <<'PY'
import re, subprocess, sys
md5 = lambda f: [l.split(",")[-1].strip() for l in subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "framemd5", "-"], capture_output=True, text=True).stdout.splitlines() if l and not l.startswith("#")]   # noqa: E731
a, b = md5(sys.argv[1]), md5(sys.argv[2])
ok = a == b and len(a) > 0
if not ok and len(a) == len(b) > 0:   # a browser that rasterises a page differently twice: the same picture is 45 dB or more
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", sys.argv[1], "-i", sys.argv[2], "-lavfi", "psnr", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = re.findall(r"min:(inf|[\d.]+)", r)
    ok = bool(m) and (m[-1] == "inf" or float(m[-1]) >= 45)
sys.exit(0 if ok else 1)
PY
  }
  # 1: the logo is missing (said, exit 1): its page keeps none of its chunks · 2: with it there, the page is drawn again,
  # the rest taken · 3: nothing changed, every chunk taken, the same bytes
  a=$(vh render "$q" --gop 6 --workers 1 --out "$q/out/1.mp4" 2>&1); rc=$?
  case "$rc:$a" in 2:*"needs a headless Chrome"*) no_chrome "an edit list's chunk cache"; rm -rf "$t"; return ;; esac
  cp "$t/logo.png" "$q/img/logo.png"
  vh render "$q" --gop 6 --workers 1 --out "$q/out/2.mp4" >/dev/null 2>&1; rc2=$?
  b=$(vh render "$q" --gop 6 --workers 1 --out "$q/out/3.mp4" 2>&1); rc3=$?
  # 4: S01's chunk changed in the cache, S02's image, the clip a byte longer, the page's picture another: each drawn again, S03 taken
  key=$(python3 -c 'import json, sys; print([r for r in json.load(open(sys.argv[1]))["runs"] if r["entry"] == "S01"][0]["chunks"][0]["key"])' "$q/out/3.mp4.render.json")
  python3 -c 'import sys; f = sys.argv[1]; d = bytearray(open(f, "rb").read()); n = len(d) // 2; d[n:n + 64] = bytes(x ^ 0xFF for x in d[n:n + 64]); open(f, "wb").write(d)' "$q/out/cache/chunks/$key.mp4"
  png "$q/img/b.png" 808080; printf 'x' >> "$q/assets/footage/cam/clip.mp4"; png "$q/img/logo.png" 000000
  vh render "$q" --gop 6 --workers 1 --out "$q/out/4.mp4" >/dev/null 2>&1; rc4=$?
  # 5: --fresh draws every chunk; with --cache-max of a byte, none stays in the cache after
  vh render "$q" --gop 6 --workers 1 --fresh --cache-max 0.000000001 --out "$q/out/5.mp4" >/dev/null 2>&1; rc5=$?
  a=$(flags "$q/out/1.mp4.render.json"); c=$(flags "$q/out/2.mp4.render.json"); d=$(flags "$q/out/3.mp4.render.json"); e=$(flags "$q/out/4.mp4.render.json")
  if [ "$rc:$rc2:$rc3:$rc4:$rc5" = 1:0:0:0:0 ] && [ "$a" = "0 S01:d S02:d S03:d S04:dd S05:d" ] && [ "$c" = "4 S01:c S02:c S03:c S04:dd S05:c" ] \
     && [ "$d" = "6 S01:c S02:c S03:c S04:cc S05:c" ] && printf '%s' "$b" | grep -q 'cache: 6 of 6 chunks taken from' && cmp -s "$q/out/2.mp4" "$q/out/3.mp4" \
     && [ "$e" = "1 S01:d S02:d S03:c S04:dd S05:d" ] && [ "$(flags "$q/out/5.mp4.render.json")" = "0 S01:d S02:d S03:d S04:dd S05:d" ] && same "$q/out/4.mp4" "$q/out/5.mp4" \
     && [ "$(find "$q/out/cache/chunks" -name '*.mp4' | wc -l | tr -d ' ')" = 0 ]
  then ok "the chunk cache: a page that missed a file keeps none of its chunks; a render again takes every chunk (the same bytes); a chunk changed in the cache, an image, the clip and the page's picture each draw theirs again, the rest taken; --fresh draws them all; --cache-max prunes"
  else bad "the chunk cache (exit $rc:$rc2:$rc3:$rc4:$rc5): [$a] [$c] [$d] [$e] [$(flags "$q/out/5.mp4.render.json")] | $(printf '%s' "$b" | tail -c 300)"; fi
  # every setting is in a page's key, and all but the browser's in footage's; bin/vh clean takes the cache as made again
  e=$(node --input-type=module -e 'import { chunkKey } from "./tools/film/edit.mjs";
const s = { width: 320, height: 180, dpr: 1, fps: 30, gop: 30, crf: 16, preset: "medium", ffmpeg: "f", tools: "t", platform: "p", capture: "jpeg q95", vf: "v", vfRaw: "r", browser: "A", real_clock: false, soft_gl: false };
const other = { width: 640, height: 360, dpr: 2, fps: 25, gop: 15, crf: 18, preset: "slow", ffmpeg: "g", tools: "u", platform: "q", capture: "png", vf: "w", vfRaw: "s", browser: "B", real_clock: true, soft_gl: true };
const page = { draw: "page", clock: "film", path: "a.html", frames: [0, 30] }, clip = { draw: "clip", path: "c.mp4", sha256: "2", rate: "30", color: ["tv"], j0: 0, speed: 1, frames: [0, 30] };
const changes = (r) => Object.keys(s).filter((k) => chunkKey(r, 0, 30, s) !== chunkKey(r, 0, 30, { ...s, [k]: other[k] })).join(",");
console.log(changes(page), "|", changes(clip))' 2>&1)
  c=$(vh clean "$q" 2>&1)
  if [ "$e" = "width,height,dpr,fps,gop,crf,preset,ffmpeg,tools,platform,capture,vf,browser,real_clock,soft_gl | width,height,dpr,fps,gop,crf,preset,ffmpeg,tools,platform,vfRaw" ] \
     && printf '%s' "$c" | grep -q 'out/cache/'
  then ok "a chunk's key holds every setting, footage's all but the browser's; bin/vh clean takes the cache as made again"
  else bad "the cache's keys and clean (keys: $e): $(printf '%s' "$c" | tail -c 300)"; fi
  # --motion-blur in an edit list: a colour, then tools/film/fixture/blur.html on its own clock. The page is drawn as
  # sub-frames and the colour is not; the page's first frame (its entry's start: a cut) has no sub-frame from before it (the
  # page would paint it white); a render again takes both chunks, the same bytes; one without the blur takes the colour's
  # and draws the page's again: the blur is in a page's key, not a colour's
  q="$t/mb"; mkdir -p "$q" && printf '# BRIEF\n' > "$q/BRIEF.md" && cp tools/film/fixture/blur.html "$q/blur.html"
  printf '{"v": 1, "fps": 30, "size": [160, 90], "sources": {"grey": {"color": "#808080"}, "sq": {"page": "blur.html", "clock": "local"}}, "tracks": [{"id": "V1", "entries": [{"id": "S01", "src": "grey", "dur": 0.2}, {"id": "S02", "src": "sq", "dur": 0.2}]}]}\n' > "$q/edit.json"
  vh render "$q" --gop 6 --workers 1 --motion-blur 4 --out "$q/out/1.mp4" >/dev/null 2>&1; rc=$?
  b=$(vh render "$q" --gop 6 --workers 1 --motion-blur 4 --out "$q/out/2.mp4" 2>&1); rc2=$?
  vh render "$q" --gop 6 --workers 1 --out "$q/out/3.mp4" >/dev/null 2>&1; rc3=$?
  a=$(flags "$q/out/1.mp4.render.json"); c=$(flags "$q/out/2.mp4.render.json"); d=$(flags "$q/out/3.mp4.render.json")
  if [ "$rc:$rc2:$rc3" = 0:0:0 ] && [ "$a" = "0 S01:d S02:d" ] && [ "$c" = "2 S01:c S02:c" ] && [ "$d" = "1 S01:c S02:d" ] && cmp -s "$q/out/1.mp4" "$q/out/2.mp4" \
     && python3 - "$q/out" <<'PY'
import json, subprocess, sys
d = sys.argv[1]; W, H = 160, 90
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f"{d}/1.mp4", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"], capture_output=True).stdout
n = W * H * 3 // 2
Y = [raw[i * n:i * n + W * H] for i in range(len(raw) // n)]
ok = len(Y) == 12 and min(Y[5]) >= 124 and max(Y[5]) <= 128 and max(Y[6][10 * W:11 * W]) <= 18 and any(38 < v < 213 for v in Y[7][45 * W:46 * W])
mb = json.load(open(f"{d}/1.mp4.render.json")).get("motion_blur") or {}
ok = ok and (mb.get("samples"), mb.get("shutter"), len(mb.get("version") or "")) == (4, 0.5, 64) and "motion_blur" not in json.load(open(f"{d}/3.mp4.render.json"))
sys.exit(0 if ok else 1)
PY
  then ok "an edit list with --motion-blur: its page is blurred, not its colour; no sub-frame reaches before the page's entry; a render again takes every chunk, the same bytes; without it, the colour's chunk is taken and the page's drawn again"
  else bad "an edit list with --motion-blur (exit $rc:$rc2:$rc3): [$a] [$c] [$d] | $(printf '%s' "$b" | tail -c 300)"; fi
  rm -rf "$t"
}
