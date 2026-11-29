# shellcheck shell=bash

# bin/vh render and patch (tools/film) on the same fixtures: chunks and keyframes, motion blur and alpha, the queue and
# its resume, the disk floor, patch's windows, versions, --in-place, proxy and thumbs (where ffmpeg and ffprobe are)
render_checks() {
  local t a rc pid
  film_chrome || { no_chrome "render"; return; }
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  if command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null; then
    a=$(vh render tools/film/fixture --workers 2 --gop 30 --out "$t/r/film.mp4" 2>&1); rc=$?
    if [ $rc = 0 ] && python3 - "$t/r/film.mp4" <<'PY'
import json, subprocess, sys
f = sys.argv[1]
st = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=nb_frames,width,height,pix_fmt,color_range,color_space",
                                "-of", "json", f], capture_output=True, text=True).stdout)["streams"][0]
keys = [l.split(",")[0] for l in subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time,flags", "-of", "csv=p=0", f],
                                                capture_output=True, text=True).stdout.split() if "K" in l.split(",")[1]]
side = json.load(open(f + ".render.json"))
ok = (st["nb_frames"], st["width"], st["height"], st["pix_fmt"], st["color_range"], st["color_space"]) == ("90", 320, 180, "yuv420p", "tv", "bt709")
ok = ok and [round(float(k), 3) for k in keys] == [0.0, 1.0, 2.0] and side["frames"] == 90 and side["encoder"]["gop"] == 30
sys.path.insert(0, "tools")
import schemalite
ok = ok and side["version"] == 1 and not schemalite.problems(schemalite.load("tools/schemas/render.schema.json"), side)
sys.exit(0 if ok else 1)
PY
    then ok "render: every frame, BT.709 tv range, a keyframe exactly every --gop frames across the chunks, and how it was made beside it (version 1, fits its schema)"
    else bad "render on its fixture (exit $rc): $(printf '%s' "$a" | tail -c 700)"; fi
    # --motion-blur (tools/film/blur.mjs) on tools/film/fixture/blur.html, a white square moving 16 px a frame. render, 4
    # sub-frames over a whole frame (--shutter 1) centred on each frame's time: frame 2's edges are ramps of 1/4, 2/4 and
    # 3/4, 4 px each (12 px a side), its light kept (30 px of white across); frame 5, the last before the page's hard cut
    # 0.1 frame after it, has none of the next shot's grey; frame 0 none of before the film, frame 14 none of after the
    # page's end (the page paints those white; its last shot ends before the page does, so the page's end is what cuts
    # that shutter short). patch draws frame 2's GOP again in a fresh browser with the film's shutter, the frames around it
    # identical (PSNR ∞); --motion-blur 1 is the render without it, packet for packet (the fixture's first GOP, just
    # rendered). frames, 4 sub-frames over the default half frame: frame 2's levels exact (2 px steps), frame 5 none of the
    # grey, frame 14 none of the white, as render draws them
    mkdir -p "$t/mb"
    a=$(vh render tools/film/fixture/blur.html --motion-blur 4 --shutter 1 --gop 5 --workers 1 --out "$t/mb/film.mp4" 2>&1); rc=$?
    b=$(vh patch "$t/mb/film.mp4" --frames 2-2 --workers 1 2>&1); rc2=$?
    c=$(vh render tools/film/fixture --frames 0:30 --gop 30 --workers 1 --motion-blur 1 --out "$t/mb/one.mp4" 2>&1); rc3=$?
    d=$(vh frames tools/film/fixture/blur.html --at 0.0667,0.1667,0.4667 --motion-blur 4 --out "$t/mb/f" 2>&1); rc4=$?
    if [ "$rc:$rc2:$rc3:$rc4" = "0:0:0:0" ] && grep -q "6 of the 15 frames drawn moved" <<<"$a" && grep -q "reach the keyframes at least ∞ dB ✓" <<<"$b" \
       && python3 - "$t/mb" "$t/r/film.mp4" <<'PY'
import json, subprocess, sys
d, ref = sys.argv[1], sys.argv[2]
W, H = 160, 90
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f"{d}/film.mp4", "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"], capture_output=True).stdout
n = W * H * 3 // 2
Y = [raw[i * n:i * n + W * H] for i in range(len(raw) // n)]
row = lambda k, r: Y[k][r * W:(r + 1) * W]   # noqa: E731
ramp = [x for x, v in enumerate(row(2, 45)) if 38 < v < 213]   # luma between 10 % and 90 % of white
light = sum(min(1, max(0, (v - 16) / 219)) for v in row(2, 45))
ok = len(Y) == 15 and ramp == list(range(36, 48)) + list(range(66, 78)) and abs(light - 30) < 0.6
ok = ok and max(row(5, 10)) <= 18 and max(row(0, 10)) <= 18 and min(Y[6]) >= 124 and max(Y[14]) <= 128
mb = json.load(open(f"{d}/film.mp4.render.json")).get("motion_blur") or {}
ok = ok and (mb.get("samples"), mb.get("shutter"), len(mb.get("version") or "")) == (4, 1, 64) and "motion_blur" not in json.load(open(f"{d}/one.mp4.render.json"))
pk = lambda f: [l.split(",")[-1].strip() for l in subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-map", "0:v:0", "-c", "copy", "-f", "framemd5", "-"],   # noqa: E731
                                                                     capture_output=True, text=True).stdout.splitlines() if l and not l.startswith("#")]
one, whole = pk(f"{d}/one.mp4"), pk(ref)
ok = ok and len(one) == 30 and one == whole[:30]
png = lambda t: subprocess.run(["ffmpeg", "-v", "error", "-i", f"{d}/f/blur-t{t}.png", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout   # noqa: E731
g = png("0000.067")
steps = [v for v in g[45 * W:46 * W] if 0 < v < 255]   # 1/4, 2/4, 3/4 of white (an ffmpeg that truncates the mean: one less)
ok = ok and len(steps) == 12 and all(abs(v - e) <= 1 for v, e in zip(steps, [64, 64, 128, 128, 191, 191, 191, 191, 128, 128, 64, 64]))
cut, end = png("0000.167"), png("0000.467")   # frame 5 (before the cut) on black, frame 14 (the last) grey
ok = ok and len(cut) == W * H and max(cut[10 * W:11 * W]) == 0 and len(end) == W * H and set(end) <= {127, 128, 129}
sys.exit(0 if ok else 1)
PY
    then ok "render --motion-blur: 4 sub-frames over a whole frame blur a moving edge into steps of 1/4, 2/4, 3/4, 12 px a side, its light kept; no frame mixes in the next shot across the page's hard cut, nor a time before or after the page; patch draws a GOP again with the film's shutter (PSNR ∞); --motion-blur 1 is the render without it, packet for packet; frames --motion-blur draws the frames before the cut and at the end as render does"
    else bad "render --motion-blur ($rc, $rc2, $rc3, $rc4): $(printf '%s' "$a" | tail -c 300) | $(printf '%s' "$b" | tail -c 300) | $(printf '%s' "$c" | tail -c 200) | $(printf '%s' "$d" | tail -c 200)"; fi
    # a render stopped with blurred chunks kept, then the same command without the blur, or with --motion-blur 1: those
    # chunks are not taken, it starts over (the record compares the keys either render has). The page hangs on a time off
    # the frame grid after 0.1 s: the blurred render finishes its first chunk (frames 0-2) and waits on frame 3's
    # sub-frames, while an unblurred one draws only grid times. It is stopped as a Ctrl-C would stop it (SIGTERM, which
    # keeps the finished chunks) once its first chunk is on disk, not by a timeout, so a slow machine stops it at the same
    # place (a --frame-timeout of 2 s failed on CI's macOS when the first chunk took longer). bin/vh execs node, so $! is
    # the render. One stopped render: its chunk and record copied back before each of the two
    sed 's|frame(t) {|frame(t) { if (t > 0.1 \&\& Math.abs(t * 30 - Math.round(t * 30)) > 1e-6) return new Promise(() => {});|' tools/film/fixture/blur.html > "$t/mb/stops.html"
    "$VH_BASH" "$ROOT/bin/vh" render "$t/mb/stops.html" --motion-blur 4 --gop 3 --workers 1 --frame-timeout 600 --no-estimate --out "$t/mb/resume.mp4" >/dev/null 2>"$t/mb/stop.err" & pid=$!
    for _ in $(seq 1 3000); do [ -s "$t/mb/.resume.mp4.parts/part0000.mp4" ] && break; kill -0 "$pid" 2>/dev/null || break; sleep 0.1; done
    kill -TERM "$pid" 2>/dev/null; wait "$pid"; rc=$?
    cp -R "$t/mb/.resume.mp4.parts" "$t/mb/stopped" 2>/dev/null
    for flag in "" "--motion-blur 1"; do
      say=${flag:-"no --motion-blur"}
      rm -rf "$t/mb/.resume.mp4.parts"; cp -R "$t/mb/stopped" "$t/mb/.resume.mp4.parts" 2>/dev/null
      # shellcheck disable=SC2086
      a=$(vh render "$t/mb/stops.html" $flag --gop 3 --workers 1 --no-estimate --out "$t/mb/resume.mp4" 2>&1); rc2=$?
      if [ "$rc:$rc2" = 143:0 ] && [ -s "$t/mb/stopped/part0000.mp4" ] && [ ! -e "$t/mb/stopped/part0001.mp4" ] \
         && grep -q "the 1 chunks kept from an earlier render are not used (changed: the motion blur); starting over" <<<"$a" \
         && python3 -c 'import subprocess, sys
y = subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-vf", "select=eq(n\\,2)", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout
sys.exit(0 if len(y) == 160 * 90 and not [v for v in y[45 * 160:46 * 160] if 38 < v < 213] else 1)' "$t/mb/resume.mp4"
      then ok "render, $say: the blurred chunk a stopped render kept is not taken (the motion blur changed), the film drawn sharp"
      else bad "render, $say, over a blurred chunk a stopped render kept (exit $rc:$rc2; kept: $(ls "$t/mb/stopped" 2>/dev/null | tr '\n' ' ')): $(printf '%s' "$a" | grep -v '^render: ' | head -c 400) | the stopped render: $(tail -c 300 "$t/mb/stop.err")"; fi
    done
    # canvas-film's fadeOut reaches black on the last frame, which is drawn one frame before the film's end; the frames before it are not black yet
    vh new short fo --engine canvas-film --dir "$t" >/dev/null 2>&1; p=$(ls -d "$t"/*-fo 2>/dev/null)
    printf '%s\n' 'Object.assign(FILM, { width: 160, height: 90, timeline: false, duration: 2, grain: 0, fadeOut: 0.5, images: {} });' \
      'const SHOTS = [{ id: "S01", at: 0, draw() { X.fillStyle = "#e0e0e0"; X.fillRect(0, 0, W, H); } }];' > "$p/src/50-shots.js"
    a=$(vh frames "$p" --at 1.8,1.966667 --motion-blur 4 --out "$t/fo" 2>&1); rc=$?
    # a machine without the template's faces (the Linux runner) draws in a fallback and says so, which is exit 1; that alone is fine here
    if [ $rc = 1 ] && printf '%s' "$a" | grep -q 'fonts this machine does not have' \
      && ! printf '%s\n' "$a" | grep -E 'while loading:|^  t=[0-9.]+ s:|just after the last frame' | grep -qv 'fonts this machine does not have'; then rc=0; fi
    if [ $rc = 0 ] && python3 - "$t/fo" <<'PY'
import glob, subprocess, sys
fs = sorted(glob.glob(sys.argv[1] + "/*.png"))
top = [max(subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout) for f in fs]
sys.exit(0 if len(top) == 2 and top[0] > 20 and top[1] == 0 else 1)
PY
    then ok "canvas-film: fadeOut is black on the last frame, shutter and all, and not on the frames before it"
    else bad "canvas-film fadeOut on the last frame (exit $rc): $(printf '%s' "$a" | tail -c 300)"; fi
    # --alpha: a page that leaves its background clear gives ProRes 4444 with that alpha; a page that paints one is told so;
    # an .mp4 is refused (no alpha there), and patch refuses an alpha film
    mkdir -p "$t/al"
    printf '%s\n' '<!doctype html><html><head><meta name="viewport" content="width=320, height=180"><style>html,body{margin:0;background:transparent}</style></head>' \
      '<body><canvas id="c" width="320" height="180"></canvas><script>const X = document.getElementById("c").getContext("2d");' \
      'window.film = { duration: 2.5, fps: 30, frame(t) { X.clearRect(0, 0, 320, 180); X.fillStyle = "#dc3c28"; X.fillRect(20 + 100 * t, 50, 60, 60); } };</script></body></html>' > "$t/al/clear.html"
    sed -e 's/background:transparent/background:#123/' "$t/al/clear.html" > "$t/al/opaque.html"
    a=$(vh render "$t/al/clear.html" --alpha --workers 2 --gop 30 --out "$t/al/clear.mov" 2>&1); rc=$?
    b=$(vh render "$t/al/opaque.html" --alpha --workers 1 --out "$t/al/opaque.mov" 2>&1); rc2=$?
    c=$(vh render "$t/al/clear.html" --alpha --out "$t/al/clear.mp4" 2>&1); rc3=$?
    d=$(vh patch "$t/al/clear.mov" --frames 10-20 2>&1); rc4=$?
    if [ "$rc:$rc2:$rc3:$rc4" = "0:0:2:2" ] && grep -q "every pixel of the frames looked at is opaque" <<<"$b" && ! grep -q "opaque" <<<"$a" \
       && grep -q "goes in a .mov" <<<"$c" && grep -q "transparent film" <<<"$d" && python3 - "$t/al/clear.mov" <<'PY'
import json, subprocess, sys
f = sys.argv[1]
st = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name,profile,nb_frames,pix_fmt,color_space",
                                "-of", "json", f], capture_output=True, text=True).stdout)["streams"][0]
px = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vf", "select=eq(n\\,30)", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True).stdout
at = lambda x, y: tuple(px[(y * 320 + x) * 4:(y * 320 + x) * 4 + 4])   # noqa: E731
side = json.load(open(f + ".render.json"))
ok = (st["codec_name"], st["profile"], st["nb_frames"], st["color_space"]) == ("prores", "4444", "75", "bt709") and st["pix_fmt"].startswith("yuva444p")
ok = ok and at(5, 5)[3] == 0 and at(150, 80)[3] == 255 and abs(at(150, 80)[0] - 0xdc) <= 2 and side.get("alpha") is True and side["encoder"]["codec"] == "prores_ks"
ok = ok and "crf" not in side["encoder"] and "preset" not in side["encoder"]   # x264's settings do not apply to ProRes
ok = ok and side["encoder"]["qscale"] == 6 and side["encoder"]["alpha_bits"] == 8   # without these, prores_ks gives colour 20 times its budget and alpha 16 lossless bits
sys.exit(0 if ok else 1)
PY
    then ok "render --alpha: ProRes 4444 with the page's own alpha (clear where it draws nothing, opaque where it does), joined over chunks; a page that paints its background is told, an .mp4 refused, patch refuses it"
    else bad "render --alpha ($rc, $rc2, $rc3, $rc4): $(printf '%s' "$a" | tail -c 300) | $(printf '%s' "$b" | tail -c 300) | $c | $d"; fi
    # --alpha --motion-blur: the trail of a red square on a clear page keeps its red while its alpha ramps (the mean of the
    # premultiplied colours), not a darker red where the clear pixels' black would count
    printf '%s\n' '<!doctype html><html><head><meta name="viewport" content="width=160, height=90"><style>html,body{margin:0;background:transparent}</style></head>' \
      '<body><canvas id="c" width="160" height="90"></canvas><script>const X = document.getElementById("c").getContext("2d");' \
      'window.film = { duration: 0.2, fps: 30, frame(t) { X.clearRect(0, 0, 160, 90); X.fillStyle = "#dc3c28"; X.fillRect(10 + 480 * t, 30, 30, 30); } };</script></body></html>' > "$t/al/trail.html"
    a=$(vh render "$t/al/trail.html" --alpha --motion-blur 4 --workers 1 --out "$t/al/trail.mov" 2>&1); rc=$?
    if [ $rc = 0 ] && python3 - "$t/al/trail.mov" <<'PY'
import subprocess, sys
px = subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-vf", "select=eq(n\\,2)", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True).stdout
ramp = [tuple(px[(45 * 160 + x) * 4:(45 * 160 + x) * 4 + 4]) for x in range(39, 45)]   # the trailing edge of frame 2
ok = len(ramp) == 6 and all(abs(p[3] - a) <= 2 and abs(p[0] - 0xdc) <= 3 and abs(p[1] - 0x3c) <= 3 and abs(p[2] - 0x28) <= 3 for p, a in zip(ramp, [64, 64, 128, 128, 192, 192]))
sys.exit(0 if ok else 1)
PY
    then ok "render --alpha --motion-blur: a moving edge's alpha ramps while its colour stays (the premultiplied mean)"
    else bad "render --alpha --motion-blur (exit $rc): $(printf '%s' "$a" | tail -c 400)"; fi
    # what reads a transparent film: mux keeps it (and its alpha) in a .mov and says so for an .mp4; deliver makes no upload of it
    ffmpeg -v error -f lavfi -i "sine=frequency=440:duration=2.5" -ac 2 -ar 48000 "$t/al/mix.wav"
    e=$(vh mux "$t/al/clear.mov" "$t/al/mix.wav" "$t/al/final.mp4" 2>&1); rc=$?
    vh mux "$t/al/clear.mov" "$t/al/mix.wav" "$t/al/final.mov" >/dev/null 2>&1; rc2=$?
    f=$(vh deliver "$t/al/clear.mov" --psnr off 2>&1); rc3=$?
    if [ "$rc:$rc2:$rc3" = "2:0:2" ] && grep -q "name the output .mov" <<<"$e" && grep -q "alpha channel" <<<"$f" && [ ! -e "$t/al/clear.upload.mp4" ] \
       && ffprobe -v error -select_streams v:0 -show_entries stream=pix_fmt -of csv=p=0 "$t/al/final.mov" | grep -q '^yuva'
    then ok "a transparent film: mux keeps it, alpha and all, in a .mov and refuses an .mp4; deliver makes no upload copy of it"
    else bad "mux / deliver on an alpha film ($rc, $rc2, $rc3): $e | $f"; fi
    a=$(vh render tools/film/fixture --out "$t/r/film.mp4" 2>&1); rc=$?
    [ $rc = 0 ] && printf '%s' "$a" | grep -q '^render: done · the sound goes on with bin/vh mux$' \
      && ok "render: a second render of the same file after the first one ended is not locked out, and ends with its done line" || bad "render again (exit $rc): $(printf '%s' "$a" | tail -c 400)"
    a=$(OVH_FREE_BYTES=1000 vh render tools/film/fixture --out "$t/r/full.mp4" 2>&1); rc=$?
    case "$rc:$a" in 2:*"needed at the peak"*"GB free on that disk"*) ok "render: a disk too full for even a flat film stops it before a frame is drawn (exit 2)" ;;
      *) bad "render on a full disk: exit $rc: $(printf '%s' "$a" | tail -c 400)" ;; esac
    # the queue and the resume, on a page whose frames cost unevenly (tools/film/fixture/uneven.html: from 2 s on 30 ms
    # each, frame 75 12 s): chunks of one GOP, so 3 workers make the video 1 makes (PSNR: separate browsers). A render
    # whose frame 75 passes --frame-timeout 8 keeps the 5 chunks it finished; with the page edited they are not used;
    # the same command then draws only the last chunk, and the video is the one a whole render makes. The disk floor of a
    # resume is what it writes: the chunk left and the joined copy, the kept chunks' bytes in it (a disk 1000 bytes over
    # those refuses it, the chunks kept); its glyph check (the page writes a word) says the kept chunks' frames were not checked
    mkdir -p "$t/q" && sed 's|x.fillStyle = "#fc0";|x.font = "16px sans-serif"; x.fillStyle = "#fff"; x.fillText("chunk", 8, 24); x.fillStyle = "#fc0";|' tools/film/fixture/uneven.html > "$t/q/u.html"
    vh render "$t/q/u.html" --workers 1 --gop 15 --out "$t/q/one.mp4" >/dev/null 2>&1
    a=$(vh render "$t/q/u.html" --workers 3 --gop 15 --out "$t/q/three.mp4" 2>&1); rc=$?
    b=$(vh render "$t/q/u.html" --workers 2 --gop 15 --frame-timeout 8 --out "$t/q/r.mp4" 2>&1); rc2=$?
    kb=$(python3 -c 'import os, sys; d = sys.argv[1]; print(sum(os.path.getsize(os.path.join(d, f)) for f in os.listdir(d) if f.startswith("part")))' "$t/q/.r.mp4.parts" 2>/dev/null || echo 0)
    e=$(OVH_FREE_BYTES=$((kb + 1000)) vh render "$t/q/u.html" --workers 2 --gop 15 --frame-timeout 8 --out "$t/q/r.mp4" 2>&1); rc5=$?
    case "$rc5:$e" in 2:*"needed at the peak for the 15 frames left to draw and the joined copy (5 chunks kept"*)
        kn=0; for kf in "$t/q/.r.mp4.parts"/part*.mp4; do [ ! -e "$kf" ] || kn=$((kn + 1)); done; [ $kn = 5 ] && ok "render: a resume's disk floor is the chunk left and the joined copy with the kept chunks' bytes; refused, it keeps them" \
          || bad "render: a resume refused for the disk did not keep its chunks: $(ls "$t/q/.r.mp4.parts" 2>&1)" ;;
      *) bad "render resume on a disk with room for the kept chunks only (exit $rc5, $kb bytes kept): $(printf '%s' "$e" | tail -c 500)" ;; esac
    printf '<!-- edited -->\n' >> "$t/q/u.html"
    c=$(vh render "$t/q/u.html" --workers 2 --gop 15 --frame-timeout 8 --out "$t/q/r.mp4" 2>&1); rc3=$?
    d=$(vh render "$t/q/u.html" --workers 2 --gop 15 --out "$t/q/r.mp4" 2>&1); rc4=$?
    if [ "$rc:$rc2:$rc3:$rc4" = 0:1:1:0 ] && printf '%s' "$b" | grep -q '5 of 6 chunks are kept' && printf '%s' "$c" | grep -q 'not used (changed: .*u\.html)' \
      && printf '%s' "$d" | grep -q 'resuming: 5 of 6 chunks kept' && printf '%s' "$d" | grep -q 'glyphs: checked in the 15 frames drawn now; the 75 frames of the 5 kept' \
      && [ ! -e "$t/q/.r.mp4.parts" ] && python3 - "$t/q" <<'PY'
import json, re, subprocess, sys
d = sys.argv[1]
def psnr(a, b):
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", a, "-i", b, "-lavfi", "psnr", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = re.findall(r"average:(inf|[\d.]+)", r)
    return float(m[-1]) if m else 0
side = json.load(open(d + "/r.mp4.render.json"))
ok = side["chunks"] == [[k, k + 15] for k in range(0, 90, 15)] and side["reused_chunks"] == 5 and side["frames"] == 90
sys.exit(0 if ok and psnr(d + "/one.mp4", d + "/three.mp4") >= 45 and psnr(d + "/one.mp4", d + "/r.mp4") >= 45 else 1)
PY
    then ok "render: one-GOP chunks taken in turn (3 workers make what 1 makes); a timed-out frame keeps the finished chunks, an edited page starts over, the same command resumes"
    else bad "render queue and resume: exit $rc:$rc2:$rc3:$rc4: $(printf '%s' "$b$c$d" | tail -c 900)"; fi
    # bin/vh patch passes --frame-timeout to the render of its frames: frames 74-76 of the film above take the GOP from 60,
    # and frame 75 (12 s) is past 2 s
    a=$(vh patch "$t/q/one.mp4" --frames 74-76 --frame-timeout 2 --out "$t/q/p.mp4" 2>&1); rc=$?
    case "$rc:$a" in 1:*"no picture after 2 s (--frame-timeout)"*"rendering frames"*"failed"*) ok "patch: --frame-timeout goes to the render of its frames" ;;
      *) bad "patch --frame-timeout (exit $rc): $(printf '%s' "$a" | tail -c 500)" ;; esac
    # the estimate, the page's own fps and a relative --out, from another folder: the canvas-film template (made for 30 fps)
    # at --fps 60 is over 600 frames, so it is estimated; the disk has room for a flat film (7.2 MB at the peak) but not
    # for what was measured (about 12 MB)
    mkdir -p "$t/e"
    a=$(cd "$t/e" && OVH_FREE_BYTES=8000000 "$VH_BASH" "$ROOT/bin/vh" render "$ROOT/engines/canvas-film/template" --fps 60 --out rel/f.mp4 2>&1); rc=$?
    case "$rc:$a" in
      2:*"--out rel/f.mp4 is from the current folder: "*"/e/rel/f.mp4, outside the project"*"drawn at 60 fps (--fps), the page says 30"*"estimate ("*" frames in about"*"is needed at the peak and 8 MB is free"*)
        [ ! -e "$t/e/rel/.f.mp4.parts" ] && ok "render: a long span is estimated first and refused on a disk that cannot hold it; --fps unlike the page's and an --out outside the project are said" \
          || bad "render: the refused estimate left $t/e/rel/.f.mp4.parts behind" ;;
      *) bad "render estimate, fps and --out (exit $rc): $(printf '%s' "$a" | tail -c 900)" ;;
    esac
    # bin/vh patch: the fixture rendered from 0.5 s with a keyframe every 20 frames (not a whole number of milliseconds) in
    # a folder whose name a filter graph would choke on; then its square turned blue from 1.4 s up to 1.7 s (the film's
    # frames 27–35) and those frames put back: 20–39 drawn again, the rest the film's own bytes and times. Naming only 27–29
    # leaves 30–35 changed outside the span: refused, the film untouched. A film without its sidecar is refused at once
    mkdir -p "$t/p, x" && cp tools/film/fixture/index.html "$t/p, x/index.html" && printf '# BRIEF\n' > "$t/p, x/BRIEF.md"   # a project: its activity log below
    vh render "$t/p, x" --range 0.5:2.5 --gop 20 --workers 2 --out "$t/p, x/out/film.mp4" >/dev/null 2>&1
    sed 's/x.fillStyle = "#fc0";/x.fillStyle = t >= 1.4 \&\& t < 1.7 ? "#0cf" : "#fc0";/' tools/film/fixture/index.html > "$t/p, x/index.html"
    s0=$(cksum < "$t/p, x/out/film.mp4")
    a=$(vh patch "$t/p, x/out/film.mp4" --frames 27-29 2>&1); rc=$?
    b=$(vh patch "$t/p, x/out/film.mp4" --frames 27-35 --verify full 2>&1); rc2=$?
    if [ $rc = 1 ] && printf '%s' "$a" | grep -q 'frames 30–35 are outside 27–29' && [ -s "$t/p, x/out/film.failed.mp4" ] && [ "$(cksum < "$t/p, x/out/film.mp4")" = "$s0" ] \
      && [ $rc2 = 0 ] && printf '%s' "$b" | grep -q '20–39 drawn again' && printf '%s' "$b" | grep -q 'frames: 60 (the film: 60) ✓' \
      && printf '%s' "$b" | grep -q "packets outside 20–39: 40 the film's own ✓" && python3 - "$t/p, x/out/film.patched.mp4" <<'PY'
import json, subprocess, sys
f = sys.argv[1]
def px(t):   # the square's colour at the film's t (the page's t + 0.5): blue inside the page's 1.4–1.7 s, yellow outside
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(t), "-i", f, "-frames:v", "1", "-vf", f"crop=8:8:{int(36 + 80 * (t + 0.5))}:106,scale=1:1", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    return tuple(r.stdout[:3])
side = json.load(open(f + ".render.json"))
blue, yellow = px(1.0), px(0.7)
sys.exit(0 if blue[2] > blue[0] + 80 and yellow[0] > yellow[2] + 80 and side["patches"][0]["frames"] == [27, 35] and side["page"] == "../index.html" else 1)
PY
    then ok "patch: frames put back between keyframes, every packet outside them the film's own; an edit reaching past the frames named is refused, the film untouched"
    else bad "patch on the fixture: exit $rc / $rc2: $(printf '%s' "$a$b" | tail -c 900)"; fi
    # the render of a patch's frames is a step: its "render: done · the sound goes on with bin/vh mux" is left out, so the
    # patch's own last line is the only one that says it is done. A film that failed the patch's checks is kept as
    # <film>.failed.mp4 or the next free name (.failed-2.mp4): an earlier one is never overwritten, and the output names both
    cp -R "$t/p, x" "$t/p3"   # a copy: the activity log of the project below counts its commands
    k0=$(cksum < "$t/p3/out/film.failed.mp4")
    c=$(vh patch "$t/p3/out/film.mp4" --frames 27-29 2>&1); rc3=$?
    if [ $rc3 = 1 ] && ! printf '%s' "$a$b$c" | grep -q 'render: done' && printf '%s' "$b" | grep -q '^patch: done in ' \
      && [ -s "$t/p3/out/film.failed-2.mp4" ] && [ "$(cksum < "$t/p3/out/film.failed.mp4")" = "$k0" ] \
      && printf '%s' "$c" | grep -q 'the new one is in .*film.failed-2.mp4 to look at (.*film.failed.mp4 was there already and is left as it is)'
    then ok "patch: its render's \"render: done\" line is left out (patch says when it is done); a second failed patch keeps its film as .failed-2.mp4, the first one untouched"
    else bad "patch's last line and its failed films (exit $rc3): $(printf '%s' "$b" | tail -n 2 | tail -c 300) | $(printf '%s' "$c" | tail -n 1 | tail -c 400) | $(ls "$t/p3/out" | tr '\n' ' ')"; fi
    cp "$t/p, x/out/film.mp4" "$t/p, x/out/bare.mp4"
    a=$(vh patch "$t/p, x/out/bare.mp4" --frames 1-2 2>&1); rc=$?
    case "$rc:$a" in 2:*"no "*"bare.mp4.render.json"*) ok "patch: a film without its sidecar is refused at once (exit 2)" ;; *) bad "patch without a sidecar: exit $rc: $(printf '%s' "$a" | tail -c 400)" ;; esac
    # the activity log of that project: render's progress and note, and the ends node wrote itself (bin/vh exec'd into it)
    cat > "$t/act.py" <<'PY'
import json, sys
runs = {}
for r in map(json.loads, open(sys.argv[1], encoding="utf-8")):
    runs.setdefault(r["run"], []).append(r)
print(" | ".join(" ".join(r["event"] + (":%s" % r["exit"] if r["event"] == "end" else "") for r in rs) for rs in runs.values()))
render = next(rs for rs in runs.values() if rs[0]["cmd"] == "render")
note = next(r for r in render if r["event"] == "note")
sys.exit(0 if note["outputs"] == ["out/film.mp4", "out/film.mp4.render.json"] and [r["done"] for r in render if r["event"] == "progress"][-1] == 60 else 1)
PY
    a=$(python3 "$t/act.py" "$t/p, x/.ovh/activity.jsonl" 2>&1); rc=$?
    case "$rc:$a" in "0:start progress progress note end:0 | start progress progress note end:1 | start progress progress note end:0 | start note end:2") ok "activity: render logs its progress and what it wrote, patch its progress and outcome, and why one was refused; node writes the end line of a run bin/vh exec'd into" ;;
      *) bad "activity of render and patch (rc $rc): $a" ;; esac
    # versions (tools/versions.py): in a project, each render and patch is a version; the film a render or an in-place
    # patch replaces is kept in out/versions/ (moved, the same bytes), its record says what changed; compare draws a
    # moment of two and says the PSNR; use makes an earlier one current again with the newer one kept; a disk under the
    # floor and OVH_KEEP_VERSIONS send the replaced one to the Trash, said and recorded; a film made elsewhere is kept as
    # found; OVH_VERSIONS=off records nothing; status lists them; clean prunes them to the Trash
    v="$t/ver"; mkdir -p "$v" && cp tools/film/fixture/index.html "$v/index.html" && printf '# BRIEF\n' > "$v/BRIEF.md"
    vh render "$v" --gop 15 --workers 2 --out "$v/out/film.mp4" >/dev/null 2>&1
    s1=$(cksum < "$v/out/film.mp4")
    a=$(vh render "$v" --gop 15 --workers 2 --out "$v/out/film.mp4" --note "second take" 2>&1); rc=$?
    sed 's/x.fillStyle = "#fc0";/x.fillStyle = t >= 1.4 \&\& t < 1.7 ? "#0cf" : "#fc0";/' tools/film/fixture/index.html > "$v/index.html"
    b=$(vh patch "$v/out/film.mp4" --frames 42-50 --in-place --note blue 2>&1); rc2=$?
    c=$(vh versions compare "$v" v2 v3 --t 1.5 --wipe --json 2>&1); rc3=$?
    d=$(vh versions use "$v" v2 2>&1); rc4=$?
    if [ "$rc:$rc2:$rc3:$rc4" = 0:0:0:0 ] && printf '%s' "$a" | grep -q 'version v2: out/film.mp4 (from v1)' && printf '%s' "$a" | grep -q 'v1 kept: out/versions/v1/film.mp4' \
      && [ "$(cksum < "$v/out/versions/v1/film.mp4")" = "$s1" ] && printf '%s' "$b" | grep -q 'version v3: out/film.mp4 (from v2)' \
      && printf '%s' "$d" | grep -q 'v2 is the current film at out/film.mp4 again; v3 is kept in out/versions/v3/film.mp4' \
      && python3 - "$v" "$c" <<'PY'
import json, os, subprocess, sys
v, c = sys.argv[1], json.loads(sys.argv[2])
L = json.loads(subprocess.run([sys.executable, "tools/versions.py", v, "--json"], capture_output=True, text=True).stdout)
by = {x["id"]: x for x in L["versions"]}
ch = by["v3"]["changed"]
side = json.load(open(v + "/out/versions/v3/film.mp4.render.json"))
ok = [x["state"] for x in L["versions"]] == ["kept", "current", "kept"] and L["current"] == {"out/film.mp4": "v2"} and by["v2"]["note"] == "second take"
ok = ok and by["v3"]["from"] == "v2" and by["v3"]["made_by"] == "patch" and ch["frames"] == [[42, 50]] and ch["drawn"] == [[30, 59]] and by["v1"]["changed"] == {"whole": True}
ok = ok and side["page"] == "../../../index.html" and os.path.isfile(os.path.join(v, "out/versions/v3", side["page"]))   # a kept sidecar still finds its page
ok = ok and c["a"]["frame"] == 45 and c["b"]["frame"] == 45 and isinstance(c["psnr"], float) and c["psnr"] < 30 and os.path.isfile(os.path.join(v, c["image"]))
sys.exit(0 if ok else 1)
PY
    then ok "versions: each render and patch a version, the one it replaces kept as it was; compare a moment of two (PSNR); use brings one back, the newer one kept"
    else bad "versions: render/patch/compare/use (exit $rc:$rc2:$rc3:$rc4): $(printf '%s' "$a$b$c$d" | tail -c 900)"; fi
    # a disk under the floor: the replaced film goes to the Trash, named for the project, said and recorded; OVH_KEEP_VERSIONS=1
    # sends the oldest kept one there too; a film made elsewhere is kept as found; OVH_VERSIONS=off writes nothing
    a=$(OVH_FREE_BYTES=1000000000 OVH_TRASH_DIR="$t/trash" vh render "$v" --gop 15 --workers 2 --out "$v/out/film.mp4" 2>&1); rc=$?
    cp "$v/out/versions/v3/film.mp4" "$v/out/film.mp4"; touch "$v/out/film.mp4"   # a film put there by hand
    b=$(OVH_KEEP_VERSIONS=1 OVH_TRASH_DIR="$t/trash" vh render "$v" --gop 15 --workers 2 --out "$v/out/film.mp4" 2>&1); rc2=$?
    n0=$(wc -c < "$v/out/versions/versions.json")
    OVH_VERSIONS=off vh render "$v" --gop 15 --workers 2 --out "$v/out/film.mp4" >/dev/null 2>&1
    if [ "$rc:$rc2" = 0:0 ] && printf '%s' "$a" | grep -q 'v2 to the Trash: not kept: 1.0 GB free on that disk' && [ -d "$t/trash/ver v2" ] \
      && printf '%s' "$b" | grep -q 'was not made by bin/vh render or patch' && printf '%s' "$b" | grep -q 'v1 to the Trash: more than 1 earlier version' \
      && printf '%s' "$b" | grep -q 'v3 to the Trash: more than 1 earlier version' \
      && [ "$(wc -c < "$v/out/versions/versions.json")" = "$n0" ] && python3 - "$v" <<'PY'
import json, subprocess, sys
L = json.loads(subprocess.run([sys.executable, "tools/versions.py", sys.argv[1], "--json"], capture_output=True, text=True).stdout)
st = {x["id"]: (x["made_by"], x["state"]) for x in L["versions"]}
S = json.loads(subprocess.run(["bash", "bin/vh", "status", sys.argv[1], "--json"], capture_output=True, text=True).stdout)
ok = st["v1"][1] == "trashed" and st["v2"][1] == "trashed" and st["v5"] == ("found", "kept") and st["v6"][1] == "changed"   # OVH_VERSIONS=off replaced v6
ok = ok and S["versions"]["list"][-1]["id"] == "v6" and S["versions"]["current"] == {} and all(not r["path"].startswith("out/versions") for r in S["renders"])
sys.exit(0 if ok else 1)
PY
    then ok "versions: a full disk and OVH_KEEP_VERSIONS send the replaced film to the Trash (said, recorded); a film made by hand is kept as found; OVH_VERSIONS=off records nothing; status lists them"
    else bad "versions: the Trash, found, off, status (exit $rc:$rc2): $(printf '%s' "$a$b" | tail -c 900)"; fi
    a=$(vh versions 2>&1); rc=$?; b=$(vh versions compare "$v" v4 --t 1 2>&1); rc2=$?; c=$(vh versions use "$v" v1 2>&1); rc3=$?
    d=$(vh versions compare "$v" v4 v5 2>&1); rc4=$?; e=$(vh versions compare "$v" v4 v5 --t 1 --wipe=abc 2>&1); rc5=$?
    case "$rc:$rc2:$rc3:$rc4:$rc5:$c:$d:$e" in 2:2:1:2:2:*"v1 is trashed: its film is not in the project"*"compare needs --t"*"--wipe abc: where the line goes"*)
        ok "versions: usage errors exit 2 (a --wipe that is no share of the width too), a version in the Trash cannot be used (exit 1)" ;;
      *) bad "versions usage (exit $rc:$rc2:$rc3:$rc4:$rc5): $(printf '%s' "$a$b$c$d$e" | tail -c 500)" ;; esac
    a=$(vh clean "$v" 2>&1); b=$(OVH_TRASH_DIR="$t/trash" vh clean "$v" --yes --keep-versions 1 2>&1); rc=$?
    c=$(OVH_TRASH_DIR="$t/trash" vh clean "$v" --yes 2>&1); rc2=$?
    if [ "$rc:$rc2" = 0:0 ] && printf '%s' "$a" | grep -q 'versions (earlier versions of the films' && printf '%s' "$a" | grep -q 'out/versions/v5/' \
      && ! printf '%s' "$b" | grep -q 'out/versions/v5/' && [ ! -e "$v/out/versions/v5" ] && [ -d "$t/trash/ver v5" ] && [ -f "$v/out/versions/versions.json" ] \
      && vh versions "$v" | grep -q 'v5 .*in the Trash'
    then ok "clean: the earlier versions listed, then to the Trash but the newest --keep-versions N; their record says so"
    else bad "clean of versions (exit $rc:$rc2): $(printf '%s' "$a$b$c" | tail -c 700)"; fi
    # patch --shot / --chapter (tools/film/fixture/shots.html: S02 green from 1.4 to 2.2 s, under S03's 0.3 s dissolve to
    # 2.5 s): S02 turned yellow; --shot S02 draws 42–74 (through the dissolve) and passes, naming S02; the frames of S02's
    # own span alone are refused (the dissolve shows it); a chapter by its id, an unknown shot and a chapter outside the
    # film exit 2; shots.json in the project wins over the page
    s="$t/shots"; mkdir -p "$s" && cp tools/film/fixture/shots.html "$s/film.html" && printf '# BRIEF\n' > "$s/BRIEF.md"
    vh render "$s" --gop 15 --workers 2 --out "$s/out/film.mp4" >/dev/null 2>&1
    sed 's/colour: "#3c3"/colour: "#cc3"/' tools/film/fixture/shots.html > "$s/film.html"
    a=$(vh patch "$s/out/film.mp4" --frames 42-65 --out "$s/out/own.mp4" 2>&1); rc=$?
    b=$(vh patch "$s/out/film.mp4" --shot S02 --out "$s/out/shot.mp4" 2>&1); rc2=$?
    c=$(vh patch "$s/out/film.mp4" --chapter ch-two --out "$s/out/ch.mp4" 2>&1); rc3=$?
    d=$(vh patch "$s/out/film.mp4" --shot S09 2>&1); rc4=$?
    printf '[{"id": "X1", "start": "0:01.4", "end": 2.5}]\n' > "$s/shots.json"
    e=$(vh patch "$s/out/film.mp4" --shot X1 --out "$s/out/x.mp4" 2>&1); rc5=$?
    if [ "$rc:$rc2:$rc3:$rc4:$rc5" = 1:0:0:2:0 ] && printf '%s' "$a" | grep -q 'frames 66–74 are outside 42–65' && printf '%s' "$b" | grep -q 'frames 42–74 (1.400–2.500 s) asked' \
      && printf '%s' "$b" | grep -q "S02: 1.400–2.500 s (+0.3 s: S03's transition draws it underneath)" && printf '%s' "$c" | grep -q 'frames 42–89' \
      && printf '%s' "$d" | grep -q 'no shot S09: .*film.html (window.film.shots) has S01, S02, S03' && printf '%s' "$e" | grep -q 'shots from .*shots.json' && python3 - "$s" <<'PY'
import json, subprocess, sys
s = sys.argv[1]
L = json.loads(subprocess.run([sys.executable, "tools/versions.py", s, "--json"], capture_output=True, text=True).stdout)
by = {x["film"]: x for x in L["versions"]}
side = json.load(open(s + "/out/film.mp4.render.json"))
ok = side["shots"][2] == {"id": "S03", "start": 2.2, "end": 3, "transition": 0.3} and side["chapters"][1] == {"t": 1.4, "title": "two", "id": "ch-two"}
ok = ok and by["out/shot.mp4"]["changed"]["shots"] == ["S02", "S03"] and by["out/shot.mp4"]["changed"]["asked"]["shots"] == ["S02"] and by["out/shot.mp4"]["from"] == by["out/film.mp4"]["id"]
ok = ok and by["out/x.mp4"]["changed"]["shots"] == ["X1"] and "out/own.mp4" not in by
sys.exit(0 if ok else 1)
PY
    then ok "patch --shot / --chapter: a shot's frames through the next cut's transition, a chapter by its id, the shots named in the version; shots.json wins; unknown ones exit 2"
    else bad "patch --shot / --chapter (exit $rc:$rc2:$rc3:$rc4:$rc5): $(printf '%s' "$a$b$c$d$e" | tail -c 900)"; fi
    # two spans apart: their windows drawn separately and both joined in, the frames between them the film's own bytes
    a=$(vh patch "$s/out/film.mp4" --frames 5-6,80-82 --out "$s/out/two.mp4" 2>&1); rc=$?
    if [ $rc = 0 ] && printf '%s' "$a" | grep -q '0–14, 75–89 drawn again (keyframe to keyframe, 30 frames)' && printf '%s' "$a" | grep -q "packets outside 0–14, 75–89: 60 the film's own ✓"
    then ok "patch: two spans apart are drawn as two windows, the film's own packets between them"
    else bad "patch on two spans (exit $rc): $(printf '%s' "$a" | tail -c 700)"; fi
    # a link in the project to a film outside it: render and patch --in-place replace the link, never write into what it
    # points to (with versions and with OVH_VERSIONS=off), as before versions
    l="$t/lk"; mkdir -p "$l/out" "$t/outside" && cp tools/film/fixture/index.html "$l/index.html" && printf '# BRIEF\n' > "$l/BRIEF.md"
    vh render "$l" --gop 15 --workers 2 --out "$t/outside/target.mp4" >/dev/null 2>&1
    cp "$t/outside/target.mp4" "$t/outside/t2.mp4"; s1=$(cksum < "$t/outside/target.mp4")
    sig() { python3 -c 'import os, sys; print(" ".join("%d:%d" % (os.stat(f).st_ino, os.stat(f).st_mtime_ns) for f in sys.argv[1:]))' "$@"; }
    g1=$(sig "$t/outside/target.mp4" "$t/outside/t2.mp4")   # the same file, untouched: a re-render of the same page has the same bytes
    ln -s "$t/outside/target.mp4" "$l/out/link.mp4"; ln -s "$t/outside/t2.mp4" "$l/out/off.mp4"; ln -s "$t/outside/target.mp4" "$l/out/p.mp4"
    cp "$t/outside/target.mp4.render.json" "$l/out/p.mp4.render.json"
    a=$(vh render "$l" --gop 15 --workers 2 --out "$l/out/link.mp4" 2>&1); rc=$?
    OVH_VERSIONS=off vh render "$l" --gop 15 --workers 2 --out "$l/out/off.mp4" >/dev/null 2>&1; rc2=$?
    b=$(vh patch "$l/out/p.mp4" --frames 5-6 --in-place 2>&1); rc3=$?
    if [ "$rc:$rc2:$rc3" = 0:0:0 ] && [ "$(sig "$t/outside/target.mp4" "$t/outside/t2.mp4")" = "$g1" ] && [ "$(cksum < "$t/outside/t2.mp4")" = "$s1" ] \
      && [ -f "$l/out/link.mp4" ] && [ ! -L "$l/out/link.mp4" ] && [ ! -L "$l/out/off.mp4" ] && [ ! -L "$l/out/p.mp4" ] \
      && printf '%s' "$a" | grep -q 'out/link.mp4 was a link to .*target.mp4: the link is replaced by the new film, what it points to is left as it was'
    then ok "render and patch --in-place on a link replace the link, never what it points to (versions on and off)"
    else bad "a film path that is a link (exit $rc:$rc2:$rc3; target $( [ "$(cksum < "$t/outside/target.mp4")" = "$s1" ] && echo same || echo changed)): $(printf '%s' "$a$b" | tail -c 600)"; fi
    # an --out inside out/versions (a kept version's folder) is refused before anything is drawn, the kept film untouched
    v="$t/in"; mkdir -p "$v" && cp tools/film/fixture/index.html "$v/index.html" && printf '# BRIEF\n' > "$v/BRIEF.md"
    vh render "$v" --gop 15 --workers 2 --out "$v/out/film.mp4" >/dev/null 2>&1; vh render "$v" --gop 15 --workers 2 --out "$v/out/film.mp4" >/dev/null 2>&1
    s1=$(cksum < "$v/out/versions/v1/film.mp4")
    a=$(vh render "$v" --gop 15 --workers 2 --out "$v/out/versions/v1/film.mp4" 2>&1); rc=$?
    b=$(vh patch "$v/out/film.mp4" --frames 5-6 --out "$v/out/versions/v1/film.mp4" 2>&1); rc2=$?
    c=$(vh patch "$v/out/versions/v1/film.mp4" --frames 5-6 2>&1); rc3=$?
    if [ "$rc:$rc2:$rc3" = 2:2:2 ] && [ "$(cksum < "$v/out/versions/v1/film.mp4")" = "$s1" ] && printf '%s' "$a$b$c" | grep -q 'inside out/versions' \
      && vh versions "$v" | grep -q 'v1 .*kept out/versions/v1/film.mp4'
    then ok "render and patch refuse an --out inside out/versions (exit 2), the kept film untouched"
    else bad "an --out inside out/versions (exit $rc:$rc2:$rc3): $(printf '%s' "$a$b$c" | tail -c 600)"; fi
    # use: the check record at the film's path is the version's own or none. v2 checked (a record made after it), v1 never:
    # after use v1 there is no record at out/check/film.check.json, v2's went into its folder; use v2 brings it back
    mkdir -p "$v/out/check"
    printf '{"version": 1, "tool": "bin/vh check", "video": "out/film.mp4", "t": %s, "at": "now", "exit": 0, "verdict": "pass", "counts": {"fail": 0, "warn": 0, "info": 0}, "findings": []}\n' \
      "$(python3 -c 'import time; print(time.time() + 2)')" > "$v/out/check/film.check.json"
    a=$(vh versions use "$v" v1 2>&1); rc=$?
    b=$(python3 - "$v" <<'PY'
import json, os, subprocess, sys
v = sys.argv[1]
L = json.loads(subprocess.run([sys.executable, "tools/versions.py", v, "--json"], capture_output=True, text=True).stdout)
S = json.loads(subprocess.run(["bash", "bin/vh", "status", v, "--json"], capture_output=True, text=True).stdout)
by = {x["id"]: x for x in L["versions"]}
r = next(x for x in S["renders"] if x["path"] == "out/film.mp4")
print(os.path.exists(v + "/out/check/film.check.json"), by["v1"]["state"], by["v1"]["check"], by["v2"]["state"], (by["v2"]["check"] or {}).get("verdict"), r["check"])
PY
)
    c=$(vh versions use "$v" v2 2>&1); rc2=$?
    d=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["verdict"])' "$v/out/check/film.check.json" 2>&1)
    if [ "$rc:$rc2" = 0:0 ] && [ "$b" = "False current None kept pass None" ] && [ "$d" = pass ]
    then ok "versions use: the check record at the film's path is the version's own or none; the displaced one's goes with it and comes back with it"
    else bad "use and the check record (exit $rc:$rc2): $b | $d | $(printf '%s' "$a$c" | tail -c 400)"; fi
    # a version's check record is the film's by the size and mtime_ns it kept (tools/checkrec.py), not by its time: made after
    # the film, with the film's numbers it is reported (current, and kept with the film that was displaced), with other numbers
    # (size or mtime_ns) it is not; a record of the old kind, without them, goes by time as before
    if python3 - "$v" <<'PY'
import json, os, subprocess, sys, time
v = sys.argv[1]; rec = v + "/out/check/film.check.json"; film = v + "/out/film.mp4"
listing = lambda: {x["id"]: x for x in json.loads(subprocess.run([sys.executable, "tools/versions.py", v, "--json"], capture_output=True, text=True).stdout)["versions"]}
def write(**f):   # a passing record of the film at its path, made after it, with the fields given
    json.dump({"version": 1, "tool": "bin/vh check", "video": "out/film.mp4", "t": time.time() + 2, "at": "now", "exit": 0, "verdict": "pass",
               "counts": {"fail": 0, "warn": 0, "info": 0}, "findings": [], **f}, open(rec, "w"))
st = os.stat(film)
got = []
for f in ({"size": st.st_size, "mtime_ns": st.st_mtime_ns}, {"size": st.st_size + 1, "mtime_ns": st.st_mtime_ns},
          {"size": st.st_size, "mtime_ns": st.st_mtime_ns + 1}, {}):
    write(**f); got.append(listing()["v2"]["check"] is not None)
write(size=st.st_size, mtime_ns=st.st_mtime_ns)
subprocess.run([sys.executable, "tools/versions.py", "use", v, "v1"], capture_output=True)   # v2 is kept, its record with it
kept = listing()["v2"]
got.append(kept["state"] == "kept" and kept["check"] is not None)
kr = os.path.join(v, kept["check"]["record"]); j = json.load(open(kr)); j["size"] += 1; json.dump(j, open(kr, "w"))
got.append(listing()["v2"]["check"] is None)
subprocess.run([sys.executable, "tools/versions.py", "use", v, "v2"], capture_output=True)   # as it was
sys.exit(0 if got == [True, False, False, True, True, True] else 1)
PY
    then ok "versions: a check record is the film's by the size and mtime_ns it kept (current and kept versions), not by its time; a record without them goes by time"
    else bad "versions: a check record and the film's size and mtime_ns"; fi
    # a patch in place commits only over the film it cut: versions use refuses while it runs (its lock), and a film rewritten
    # meanwhile (the same bytes, another file) is left as it is, the patched one beside it (exit 1), the record unchanged
    sed 's|x.fillStyle = "#fc0"; x.fillRect(20 + t \* 80, 90, 40, 40);|x.fillStyle = "#fc0"; x.fillRect(20 + t * 80, 90, 40, 40); return new Promise((ok) => setTimeout(ok, 400));|' \
      tools/film/fixture/index.html > "$v/index.html"
    waitwork() { local n=0; while [ ! -d "$v/out/.film.mp4.patch" ] && [ $n -lt 300 ]; do sleep 0.1; n=$((n + 1)); done; }
    vh patch "$v/out/film.mp4" --frames 20-21 --in-place --workers 1 > "$t/patch-use.log" 2>&1 & pid=$!
    waitwork; a=$(vh versions use "$v" v1 2>&1); rc=$?
    wait $pid; p_use=$?
    vh patch "$v/out/film.mp4" --frames 20-21 --in-place --workers 1 > "$t/patch-swap.log" 2>&1 & pid=$!
    waitwork; cp "$v/out/film.mp4" "$t/same.mp4"; mv "$t/same.mp4" "$v/out/film.mp4"
    nv=$(python3 -c 'import json, sys; print(len(json.load(open(sys.argv[1]))["versions"]))' "$v/out/versions/versions.json")
    wait $pid; p_swap=$?
    b=$(cat "$t/patch-swap.log")
    nv2=$(python3 -c 'import json, sys; print(len(json.load(open(sys.argv[1]))["versions"]))' "$v/out/versions/versions.json")
    if [ "$rc:$p_use:$p_swap" = 1:0:1 ] && printf '%s' "$a" | grep -q 'is writing out/film.mp4' && printf '%s' "$b" | grep -q 'is not the one the patch cut from' \
      && [ -f "$v/out/film.new.mp4" ] && [ "$nv" = "$nv2" ]
    then ok "patch --in-place commits only over the film it cut: use waits for it, a film rewritten meanwhile is left as it is and the patched one goes beside it"
    else bad "patch and a film changed meanwhile (use exit $rc, patches $p_use/$p_swap, versions $nv/$nv2): $a | $(printf '%s' "$b" | tail -c 500)"; fi
    # proxy and thumbs (tools/proxy.py): a film with sound (the shots fixture, a tone muxed on) gets a proxy at --size on
    # its short side with a keyframe every 6 frames, no B-frames and its sound, and thumbs (tiles in a sheet, a picture a
    # shot from the sidecar's shots, a map); run again, both are up to date; after a patch in place only the proxy's
    # window around the frames drawn again is encoded (it decodes as a whole remake does, its sound kept) and only the
    # tiles and shots there are taken; a project with no film: thumbs from the page, no proxy (exit 2)
    x="$t/px"; mkdir -p "$x" && cp tools/film/fixture/shots.html "$x/film.html" && printf '# BRIEF\n' > "$x/BRIEF.md"
    vh render "$x" --gop 15 --workers 2 --out "$x/out/film.mp4" >/dev/null 2>&1
    ffmpeg -v error -nostdin -y -i "$x/out/film.mp4" -f lavfi -i "sine=frequency=440:duration=3" -map 0:v -map 1:a -c:v copy -c:a aac -shortest "$x/out/final.mp4"
    sed 's/colour: "#3c3"/colour: "#cc3"/' tools/film/fixture/shots.html > "$x/film.html"
    vh patch "$x/out/final.mp4" --sidecar "$x/out/film.mp4.render.json" --shot S02 --in-place >/dev/null 2>&1
    a=$(vh proxy "$x/out/final.mp4" --size 90 2>&1); rc=$?
    b=$(vh proxy "$x/out/final.mp4" --size 90 2>&1); rc2=$?
    c=$(vh thumbs "$x" --every 0.5 --width 80 2>&1); rc3=$?
    sed 's/colour: "#c33"/colour: "#c3c"/' "$x/film.html" > "$x/f2.html" && mv "$x/f2.html" "$x/film.html"
    vh patch "$x/out/final.mp4" --shot S01 --in-place >/dev/null 2>&1
    d=$(vh proxy "$x/out/final.mp4" --size 90 2>&1); rc4=$?
    e=$(vh thumbs "$x" --every 0.5 --width 80 --json 2>&1); rc5=$?
    cp "$x/out/proxy/final.mp4" "$t/refreshed.mp4"
    vh proxy "$x/out/final.mp4" --size 90 --full >/dev/null 2>&1
    if [ "$rc:$rc2:$rc3:$rc4:$rc5" = 0:0:0:0:0 ] && printf '%s' "$a" | grep -q '160x90, a keyframe every 6 frames, with sound · made' && printf '%s' "$b" | grep -q 'up to date' \
      && printf '%s' "$c" | grep -q '6 tiles every 0.5 s (80x46) in 1 sheet(s), 3 shot picture(s)' && printf '%s' "$d" | grep -q 'refreshed: 1 window(s) of frames encoded anew, 48 of 90 frames' \
      && python3 - "$x" "$t/refreshed.mp4" "$e" <<'PY'
import json, re, subprocess, sys
x, refreshed, e = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
def run(*a): return subprocess.run(a, capture_output=True, text=True)
keys = [i for i, l in enumerate(run("ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=flags", "-of", "csv=p=0", refreshed).stdout.split()) if "K" in l]
st = run("ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height,nb_frames,has_b_frames", "-of", "json", refreshed).stdout
st = {s["codec_type"]: s for s in json.loads(st)["streams"]}
m = re.findall(r"average:(inf|[\d.]+)", run("ffmpeg", "-v", "info", "-i", refreshed, "-i", x + "/out/proxy/final.mp4", "-lavfi", "psnr", "-f", "null", "-").stderr)
rec = json.load(open(x + "/out/proxy/final.mp4.json"))
ok = keys == list(range(0, 90, 6)) and st["video"]["nb_frames"] == "90" and (st["video"]["width"], st["video"]["height"]) == (160, 90) and "audio" in st
ok = ok and m and (m[-1] == "inf" or float(m[-1]) >= 50) and rec["made"] == "full" and rec["source_version"] == "v4"
ok = ok and e["made"] == "refreshed" and e["taken"] == {"tiles": 3, "shots": 1} and e["from"] == "proxy" and [s["id"] for s in e["shots"]] == ["S01", "S02", "S03"]
ok = ok and e["tiles"][3] == {"i": 3, "t": 1.5, "frame": 45, "sheet": 0, "x": 240, "y": 0} and e["sheets"][0]["size"] == [480, 46]
sys.exit(0 if ok else 1)
PY
    then ok "proxy and thumbs: a small short-GOP copy with its sound, a tile sheet, a picture a shot and the map; up to date when the film is; after a patch in place only its window is encoded again and its tiles taken"
    else bad "proxy and thumbs (exit $rc:$rc2:$rc3:$rc4:$rc5): $(printf '%s' "$a$b$c$d" | tail -c 900)"; fi
    mkdir -p "$t/nofilm" && cp tools/film/fixture/shots.html "$t/nofilm/film.html" && printf '# BRIEF\n' > "$t/nofilm/BRIEF.md"
    a=$(vh thumbs "$t/nofilm" --every 1 2>&1); rc=$?; b=$(vh proxy "$t/nofilm" 2>&1); rc2=$?; c=$(vh proxy "$x" --size x 2>&1); rc3=$?
    mkdir -p "$x/out/review/proxy" && cp "$x/out/film.mp4" "$x/out/review/proxy/kept.mp4"   # a folder of that name deeper down is the person's own
    s=$(vh status "$x" --json | python3 -c 'import json, sys; print(" ".join(r["path"] for r in json.load(sys.stdin)["renders"]))')
    case "$rc:$rc2:$rc3:$a:$b:$s" in 0:2:2:*"3 tiles every 1.0 s"*"3 shot picture(s)"*"from the page"*:*"no film in"*"to make a proxy of"*:*) case " $s " in *" out/proxy"*|*" out/versions"*) bad "status lists the proxy or a kept version as a render: $s" ;;
        *" out/review/proxy/kept.mp4 "*) ok "thumbs on a project with no film: from the page; proxy needs a film (exit 2); status lists neither out/proxy nor out/versions, but a proxy folder deeper down" ;;
        *) bad "status left out out/review/proxy/kept.mp4: $s" ;; esac ;;
      *) bad "thumbs from the page, proxy without a film (exit $rc:$rc2:$rc3): $(printf '%s' "$a$b$c" | tail -c 600)" ;; esac
  fi
  rm -rf "$t"
}
