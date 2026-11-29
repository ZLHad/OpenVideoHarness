# shellcheck shell=bash

components_checks() {   # bin/vh components (tools/components.py, components/): the tables and the code agree, each state is a
  # function of t, add copies what a project needs, and a page of classic scripts (canvas-film's kind) and one of modules
  # draw the library and the components through the page contract, the same frames in any order
  local t p a b rc rc2
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  a=$(vh components check 2>&1); rc=$?
  cp -R "$ROOT/components" "$t/comp"
  python3 - "$t/comp/page-turn/slots.json" <<'PY'
import json, sys
p = sys.argv[1]; d = json.load(open(p, encoding="utf-8"))
next(x for x in d["slots"] if x["name"] == "slices")["default"] = 12
json.dump(d, open(p, "w", encoding="utf-8"))
PY
  b=$(OVH_COMPONENTS="$t/comp" vh components check 2>&1); rc2=$?
  case "$rc:$rc2:$b" in 0:1:*"slices's default is 48 in component.js, 12 in slots.json"*) ok "components check: each component's defaults are its slots.json's, its painters exported, a sample there; a default that differs is named" ;;
    *) bad "components check ($rc, $rc2): $a | $b" ;; esac
  # lib.easeOf: an unknown string gets each caller's own fallback (the first call's used to be cached for all), and a
  # name is one of lib.ease's own (an object's inherited constructor or toString used to be taken for a curve)
  if a=$(cd "$ROOT" && node --input-type=module -e '
import { easeOf, ease } from "./components/lib/core.js";
const bad = [];
if (easeOf("bogus", ease.linear) !== ease.linear || easeOf("bogus", ease.inCubic) !== ease.inCubic || easeOf("bogus") !== ease.outExpo) bad.push("an unknown string kept the first fallback");
for (const n of ["constructor", "toString", "__proto__", "hasOwnProperty", "Constructor"]) {
  let f; try { f = easeOf(n); } catch (e) { f = e.message; }
  if (f !== ease.outExpo) bad.push(`${n}: ${typeof f === "function" ? f.name || "a function" : f}`);
}
const o = easeOf("ease-out");
if (o !== easeOf("ease-out") || !(Math.abs(o(0.5) - 0.6846) < 1e-3) || easeOf("outExpo") !== ease.outExpo || easeOf("steps(4)")(0.6) !== 0.5) bad.push("the curves themselves");
console.log(bad.join("; ")); process.exit(bad.length ? 1 : 0);' 2>&1); then ok "components lib: easeOf gives an unknown string each caller's own fallback, and takes only lib.ease's own names (constructor, toString, __proto__ are none)"
  else bad "components lib, easeOf: $a"; fi
  # every state() is a function of its arguments: the same JSON forwards, backwards and alone
  if a=$(cd "$ROOT" && node --input-type=module -e '
const bad = [], ts = [0, 0.3, 0.71, 1.2, 2.5, 3.9, 4.99];
const run = async (name, fn) => { const fw = ts.map(fn).map((x) => JSON.stringify(x)), bw = [...ts].reverse().map(fn).map((x) => JSON.stringify(x)).reverse(), one = JSON.stringify(fn(ts[3]));
  if (fw.join() !== bw.join() || one !== fw[3]) bad.push(name); };
const S = await import("./components/spring-scene/component.js"), P = { ...S.defaults, layers: [{ id: "a", tin: 0.2, tout: 1.5 }], cursor: { keys: [[0, 0, 0], [1, 50, 20]], clicks: [0.9] } };
await run("spring-scene", (t) => S.state(P, t));
const T = await import("./components/page-turn/component.js"); await run("page-turn", (t) => T.state({}, t / 5)); await run("page-turn backward", (t) => T.state({ backward: true }, t / 5));
const F = await import("./components/paper-transition/component.js"); await run("fold", (t) => F.state({}, t / 5)); await run("blot", (t) => F.state({ variant: "blot" }, t / 5));
const C = await import("./components/chapter-bar/component.js"), CP = { chapters: [{ t: 0, title: "一" }, { t: 1, title: "二二" }, { t: 3, title: "三" }], end: 5 };
const lay = C.layout(CP, (s, z) => s.length * z * 0.6); await run("chapter-bar", (t) => C.state(CP, t, lay));
const FF = await import("./components/film-finish/component.js"); await run("film-finish", (t) => FF.state({ haze: 0.3 }, t));
// film-finish: new grain every frame by default; with grainFps 15 on the 30 fps timeline, the same for two frames
const g = (t, p = {}) => FF.state(p, t).grainSeed, h = { grainFps: 15 };
if (g(0) === g(1 / 30) || g(0, h) !== g(1 / 30, h) || g(0, h) === g(2 / 30, h) || g(0) === g(0, { seed: 12 }) || FF.state({ amount: 0 }, 1).amount !== 0) bad.push("film-finish: its grain step");
const B = await import("./components/build-up/component.js"), cube = (x, y, z) => ({ x, y, z, w: 1, h: 1, d: 1 });
const BP = [{ pieces: [cube(0, 0.5, 0), cube(1, 0.5, 0), cube(0, 1.5, 0), cube(1, 1.5, 1)], order: "height", bucket: 1, stagger: 0.7, jitter: 0.3, appear: "rise" },
  { pieces: [cube(0, 0.5, 0), cube(2, 0.5, 0), cube(4, 0.5, 0)], order: "distance", from: [4, 0, 0], appear: "grow", stagger: 1 },
  { pieces: [cube(0, 0.5, 0), cube(1, 0.5, 0), cube(2, 0.5, 0)], order: "random", seed: 9, appear: "drop", stagger: 0.9 }];
for (const p of BP) await run(`build-up ${p.order}`, (t) => B.state({ ...p }, t));   // a fresh object each call: no plan cached between them
const st = B.state(BP[0], 0.69), ranks = B.plan(BP[0]).rank, grow = B.state(BP[1], 0.25).pieces;   // 0.69: the first floor in, the second not yet (0.7 on)
if (ranks.join() !== "0,0,1,1" || st.started !== 2 || B.duration(BP[0]) > 0.7 + 0.3 + 0.5 + 1e-9 || !(grow[2].box.h > 0 && grow[0].box.h === 0 && grow[2].box.y - grow[2].box.h / 2 === 0)) bad.push("build-up: ranks, starts or growth");
// one params object changed after its plan was made: the plan follows (a stagger, a piece pushed onto its list)
const M = { ...BP[0], pieces: [...BP[0].pieces] }, j = (x) => JSON.stringify(x);
B.state(M, 0.9); M.stagger = 0.2;
if (j(B.state(M, 0.9)) !== j(B.state({ ...M }, 0.9))) bad.push("build-up: a stagger changed after the plan was made");
M.pieces.push(cube(2, 2.5, 0));
const five = B.state(M, 3);
if (five.n !== 5 || five.pieces.some((q) => !Number.isFinite(q.t0) || !Number.isFinite(q.box.y) || !Number.isFinite(q.u))) bad.push(`build-up: a piece pushed after the plan: ${j(five.pieces[4])}`);
// dur 0 is a step; an overshooting curve carries a rising piece past its place, never a grown one past its size; a wrong name or piece is an error
const one = (o, t) => B.state({ pieces: [cube(0, 0.5, 0)], ...o }, t).pieces[0];
if (one({ dur: 0 }, -0.1).on || j(one({ dur: 0 }, 0).box) !== j(cube(0, 0.5, 0)) || one({ dur: 0 }, 0).u !== 1) bad.push(`build-up: dur 0 ${j(one({ dur: 0 }, 0))}`);
if (!(one({ ease: "outBack", lift: 1, dur: 1 }, 0.6).box.y > 0.5) || one({ ease: "outBack", appear: "grow", dur: 1 }, 0.6).box.h > 1 || one({ ease: "outBack", dur: 1 }, 1).box.y !== 0.5)
  bad.push(`build-up: overshoot ${j(one({ ease: "outBack", lift: 1, dur: 1 }, 0.6).box)}`);
[[{ ease: "outBak" }, "ease is a name"], [{ pieces: [{ x: 0, y: 0, z: 0, w: 1, d: 1 }] }, "pieces[0].h is a number"], [{ stagger: -1 }, "stagger is a number, 0 or more"], [{ from: [1, 2] }, "from is [x, y, z]"]].forEach(([o, want]) => {
  try { B.state({ pieces: [cube(0, 0.5, 0)], ...o }, 1); bad.push(`build-up: ${j(o)} passed`); } catch (e) { if (!String(e.message).includes(want)) bad.push(`build-up: ${j(o)}: ${e.message}`); } });
if (bad.length) { console.log(bad.join(", ")); process.exit(1); }' 2>&1); then ok "components: each state(), spring-scene, page-turn (both ways), fold, blot, chapter-bar, film-finish and build-up (by height, distance, seed), the same forwards, backwards and alone; film-finish's grain new every frame by default, the same within a grain step when one is set; build-up's ranks, starts and growth from the base, its plan after its params change, dur 0, an overshoot, errors that name the part"
  else bad "components: a state() that depends on what was drawn before: $a"; fi
  # add: the library and the components named, and what a component imports from another (paper-transition: page-turn)
  p="$t/proj"; mkdir -p "$p"; printf '# BRIEF\n' > "$p/BRIEF.md"; printf '<!doctype html>\n' > "$p/film.html"
  a=$(vh components add "$p" paper-transition chapter-bar build-up 2>&1); rc=$?
  b=$(vh components add "$p" no-such 2>&1); rc2=$?
  if [ "$rc:$rc2" = "0:2" ] && [ -f "$p/components/lib/global.js" ] && [ -f "$p/components/page-turn/component.js" ] && [ -f "$p/components/chapter-bar/slots.json" ] \
     && [ ! -e "$p/components/page-turn/sample" ] && [ ! -e "$p/components/build-up/sample" ] && grep -q "OVH.grain" <<<"$a" && grep -q "build-up's three painter, in the Three.js layer" <<<"$a"
  then ok "components add: the library, the components named and what they import (page-turn for paper-transition), no samples; canvas-film is told how to load them, and a three painter how it goes with the Three.js layer; an unknown name is exit 2"
  else bad "components add ($rc, $rc2): $a | $b"; fi
  # a page of classic scripts, as canvas-film's: the library from components/lib/global.js as OVH, grain and paper drawn
  cat > "$p/classic.html" <<'HTML'
<!doctype html><html><head><meta name="viewport" content="width=640, height=360"><style>html,body{margin:0;background:#000}</style>
<script type="module" src="components/lib/global.js"></script></head>
<body><canvas id="c" width="640" height="360"></canvas><script>
const X = document.getElementById("c").getContext("2d");
window.film = { duration: 2,
  ready: () => (window.OVH ? OVH.setFrame({ w: 640, h: 360, fps: 30 }) : Promise.reject(new Error("no OVH: global.js did not load"))),
  frame(t) { X.reset(); OVH.paper(X, { tone: "#efe8da", seed: 3 }); OVH.grain(X, t, { amount: 0.3 }); X.fillStyle = "#c33"; X.fillRect(40 + 200 * t, 140, 80, 80); } };
</script></body></html>
HTML
  # and a page of modules: page-turn between two pictures, the chapter bar over it
  cat > "$p/modules.html" <<'HTML'
<!doctype html><html><head><meta name="viewport" content="width=640, height=360"><style>html,body{margin:0;background:#000}</style></head>
<body><canvas id="c" width="640" height="360"></canvas><script type="module">
import * as L from "./components/lib/index.js";
import * as turn from "./components/page-turn/component.js";
import * as bar from "./components/chapter-bar/component.js";
import * as build from "./components/build-up/component.js";
L.setFrame({ w: 640, h: 360, fps: 30 });
const X = document.getElementById("c").getContext("2d"), P = { chapters: [{ t: 0, title: "一" }, { t: 1, title: "二" }], end: 2, y: 30, margin: 40, pad: 20 };
const BU = { pieces: [0, 1, 2, 3].flatMap((f) => [[0, 0], [1, 0], [0, 1], [1, 1]].map(([i, k]) => ({ x: i, y: f + 0.5, z: k, w: 0.9, h: 0.9, d: 0.9 }))),
  bucket: 1, stagger: 0.4, jitter: 0.1, dur: 0.3 };
let lay;
window.film = { duration: 2,
  ready: async () => { await document.fonts.ready; lay = bar.layout(P, (s, z) => { X.font = `600 ${z}px sans-serif`; return X.measureText(s).width; }); },
  frame(t) {
    X.reset();
    const A = L.offscreen("a", (x) => { x.fillStyle = "#e8dcc4"; x.fillRect(0, 0, 640, 360); x.fillStyle = "#222"; x.fillRect(80, 120, 160, 120); });
    const B = L.offscreen("b", (x) => { x.fillStyle = "#243447"; x.fillRect(0, 0, 640, 360); x.fillStyle = "#eee"; x.fillRect(400, 120, 160, 120); });
    turn.canvas(X, turn.state({}, L.seg(t, 0.4, 1.6)), A, B);
    bar.canvas(X, bar.state(P, t, lay), P);
    build.canvas(X, build.state(BU, t), BU, { origin: [560, 330], scale: 16, edge: "#222" });   // a small tower a floor at a time, bottom right
  } };
</script></body></html>
HTML
  a=$(vh frames "$p/classic.html" --at 0.5 --out "$t/f" 2>&1); rc=$?
  case "$rc:$a" in 2:*"needs a headless Chrome"*) no_chrome "components on a page"; rm -rf "$t"; return ;; esac
  b=$(vh frames "$p/modules.html" --at 1.0 --out "$t/f" 2>&1); rc2=$?
  if [ "$rc:$rc2" = "0:0" ] && python3 - "$t/f/classic-t0000.500.png" "$t/f/modules-t0001.000.png" <<'PY'
import struct, sys, zlib
def rows(f):   # the PNG's pixel rows (8-bit RGB or RGBA, filter bytes kept; enough to tell a drawn frame from an empty one)
    d = open(f, "rb").read(); i = 8; idat = b""
    while i < len(d):
        n, kind = struct.unpack(">I4s", d[i:i + 8]); body = d[i + 8:i + 8 + n]; i += 12 + n
        if kind == b"IHDR": w, h = struct.unpack(">II", body[:8])
        if kind == b"IDAT": idat += body
    return w, h, zlib.decompress(idat)
for f in sys.argv[1:]:
    w, h, raw = rows(f)
    if (w, h) != (640, 360) or len(set(raw[::97])) < 8:   # a frame of one flat colour has a handful of byte values
        sys.exit(f"{f}: {w}x{h}, {len(set(raw[::97]))} values")
PY
  then
    a=$(vh determinism "$p/classic.html" --samples 3 2>&1); rc=$?
    b=$(vh determinism "$p/modules.html" --samples 3 2>&1); rc2=$?
    case "$rc:$rc2:$a:$b" in 0:0:*"determinism: holds"*:*"determinism: holds"*) ok "components on a page: a classic-script page (canvas-film's kind) draws OVH.paper and OVH.grain from global.js, a module page draws page-turn, the chapter bar and build-up's 2.5D blocks; both a function of t (bin/vh determinism)" ;;
      *) bad "components on a page, determinism ($rc, $rc2): $(printf '%s' "$a" | tail -c 400) | $(printf '%s' "$b" | tail -c 400)" ;; esac
  else bad "components on a page (frames $rc, $rc2): $(printf '%s' "$a" | tail -c 400) | $(printf '%s' "$b" | tail -c 400)"; fi
  # the other painters through the page contract too: a canvas page of paper-transition (the fold over the first second,
  # the blot over the second) under spring-scene's canvas painter, and a page of the DOM painters (spring-scene's, the bar's)
  vh components add "$p" spring-scene > /dev/null
  cat > "$p/paper.html" <<'HTML'
<!doctype html><html><head><meta name="viewport" content="width=640, height=360"><style>html,body{margin:0;background:#000}</style></head>
<body><canvas id="c" width="640" height="360"></canvas><script type="module">
import * as L from "./components/lib/index.js";
import * as paper from "./components/paper-transition/component.js";
import * as S from "./components/spring-scene/component.js";
L.setFrame({ w: 640, h: 360, fps: 30 });
const X = document.getElementById("c").getContext("2d");
const P = { ...S.defaults, center: [320, 180], layers: [{ id: "a", tin: 0.2, tout: 1.5 }], cursor: { keys: [[0, 0, 0], [1, 50, 20]], clicks: [0.9] } };
window.film = { duration: 2,
  frame(t) {
    X.reset();
    const A = L.offscreen("pa", (x) => { x.fillStyle = "#e8dcc4"; x.fillRect(0, 0, 640, 360); x.fillStyle = "#222"; x.fillRect(80, 120, 160, 120); });
    const B = L.offscreen("pb", (x) => { x.fillStyle = "#243447"; x.fillRect(0, 0, 640, 360); x.fillStyle = "#eee"; x.fillRect(400, 120, 160, 120); });
    const V = { variant: t < 1 ? "fold" : "blot" };   // the fold over the first second, the blot over the second
    paper.canvas(X, paper.state(V, t < 1 ? t : t - 1), A, B, V);
    S.canvas(X, S.state(P, t), P, (c) => { c.fillStyle = "#c33"; c.fillRect(-40, -20, 80, 40); });
  } };
</script></body></html>
HTML
  cat > "$p/dom.html" <<'HTML'
<!doctype html><html><head><meta name="viewport" content="width=640, height=360"><style>
html,body{margin:0;background:#101418;overflow:hidden} #world,#shape,#la,#cur,#bar{position:absolute;left:0;top:0}
#world{transform-origin:0 0} #la{font:600 28px sans-serif;color:#fff} #cur{width:12px;height:12px;border-radius:6px;background:#fc0}
</style></head>
<body><div id="world"><div id="shape"></div><div id="la">Layer</div></div><div id="cur"></div><div id="bar"></div>
<script type="module">
import * as L from "./components/lib/index.js";
import * as S from "./components/spring-scene/component.js";
import * as bar from "./components/chapter-bar/component.js";
L.setFrame({ w: 640, h: 360, fps: 30 });
const P = { ...S.defaults, center: [320, 180], layers: [{ id: "a", tin: 0.2, tout: 1.5 }], cursor: { keys: [[0, 0, 0], [1, 50, 20]], clicks: [0.9] } };
const els = { world: document.getElementById("world"), shape: document.getElementById("shape"), layers: { a: document.getElementById("la") }, cursor: document.getElementById("cur") };
const BP = { chapters: [{ t: 0, title: "一" }, { t: 1, title: "二" }], end: 2, y: 30, margin: 40, pad: 20 };
let bels, blay;
window.film = { duration: 2,
  ready: async () => { await document.fonts.ready; const M = document.createElement("canvas").getContext("2d");
    blay = bar.layout(BP, (s, z) => { M.font = `600 ${z}px sans-serif`; return M.measureText(s).width; }); bels = bar.build(document.getElementById("bar"), BP, blay); },
  frame(t) { S.dom(els, S.state(P, t), P); bar.dom(bels, bar.state(BP, t, blay)); } };
</script></body></html>
HTML
  a=$(vh determinism "$p/paper.html" --samples 3 2>&1); rc=$?
  b=$(vh determinism "$p/dom.html" --samples 3 2>&1); rc2=$?
  case "$rc:$rc2:$a:$b" in 0:0:*"determinism: holds"*:*"determinism: holds"*) ok "components on a page: paper-transition's fold and blot, spring-scene's canvas and DOM painters and the chapter bar's DOM painter are each a function of t (bin/vh determinism)" ;;
    *) bad "components' other painters, determinism ($rc, $rc2): $(printf '%s' "$a" | tail -c 400) | $(printf '%s' "$b" | tail -c 400)" ;; esac
  # film-finish through the page contract in software WebGL: a still scene finished with a depth picture; with a grain step
  # of 15 a second the grain is the same at 0 and 1/30 s and new at 2/30 s, and the page holds under determinism
  vh components add "$p" film-finish > /dev/null
  cat > "$p/finish.html" <<'HTML'
<!doctype html><html><head><meta name="viewport" content="width=640, height=360"><style>html,body{margin:0;background:#000}</style></head>
<body><canvas id="c" width="640" height="360"></canvas><script type="module">
import * as L from "./components/lib/index.js";
import * as F from "./components/film-finish/component.js";
L.setFrame({ w: 640, h: 360, fps: 30 });
const X = document.getElementById("c").getContext("2d");
const scene = (x, depth) => { x.fillStyle = depth ? "#fff" : "#1d2a3c"; x.fillRect(0, 0, 640, 360); x.fillStyle = depth ? "#333" : "#555"; x.fillRect(60, 200, 520, 160);
  x.fillStyle = depth ? "#888" : "#fff6e0"; x.beginPath(); x.arc(320, 120, 18, 0, Math.PI * 2); x.fill(); };
window.film = { duration: 1,
  frame(t) { X.reset();
    const src = L.offscreen("s", (x) => scene(x, false)), depth = L.offscreen("d", (x) => scene(x, true));
    F.canvas(X, F.state({ haze: 0.4, grain: 0.06, grainFps: 15 }, t), src, { depth }); } };
</script></body></html>
HTML
  a=$(vh frames "$p/finish.html" --at 0,0.0333,0.0667 --soft-gl --out "$t/ff" 2>&1); rc=$?
  b=$(vh determinism "$p/finish.html" --samples 3 --soft-gl 2>&1); rc2=$?
  f0="$t/ff/finish-t0000.000.png"; f1="$t/ff/finish-t0000.033.png"; f2="$t/ff/finish-t0000.067.png"
  if [ "$rc:$rc2" = "0:0" ] && grep -q "determinism: holds" <<<"$b" && [ -s "$f0" ] && [ -s "$f2" ] \
     && [ "$(ffmpeg -nostdin -v error -i "$f0" -pix_fmt rgba -f md5 - 2>&1)" = "$(ffmpeg -nostdin -v error -i "$f1" -pix_fmt rgba -f md5 - 2>&1)" ] \
     && [ "$(ffmpeg -nostdin -v error -i "$f0" -pix_fmt rgba -f md5 - 2>&1)" != "$(ffmpeg -nostdin -v error -i "$f2" -pix_fmt rgba -f md5 - 2>&1)" ]
  then ok "components: film-finish on a page (software WebGL) keeps its grain within a grain step, changes it across one, and holds under bin/vh determinism"
  else bad "components: film-finish on a page (frames $rc, determinism $rc2): $(printf '%s' "$a" | tail -c 300) | $(printf '%s' "$b" | tail -c 300)"; fi
  # its spill does not miss a small light: a light 2 px wide moving 3 px a frame keeps a glow of the same energy (the
  # first version gathered 40 taps on a spiral and swung 136 % across these frames; every source pixel is read now)
  cat > "$p/spill.html" <<'HTML'
<!doctype html><html><head><meta name="viewport" content="width=640, height=360"><style>html,body{margin:0;background:#000}</style></head>
<body><canvas id="c" width="640" height="360"></canvas><script type="module">
import * as L from "./components/lib/index.js";
import * as F from "./components/film-finish/component.js";
L.setFrame({ w: 640, h: 360, fps: 30 });
const X = document.getElementById("c").getContext("2d");
window.film = { duration: 1,
  frame(t) { X.reset(); const x = 200 + Math.round(t * 30) * 3;
    const src = L.offscreen("s", (c) => { c.fillStyle = "#101418"; c.fillRect(0, 0, 640, 360); c.fillStyle = "#fff"; c.fillRect(x, 180, 2, 2); });
    F.canvas(X, F.state({ grain: 0, vignette: 0, aberration: 0, bloom: 0.6, halation: 0, radius: 0.03 }, t), src); } };
</script></body></html>
HTML
  if ! command -v uv >/dev/null; then skip "film-finish's spill on a small light" "needs uv"
  elif a=$(vh frames "$p/spill.html" --at 0,0.0333,0.0667,0.1,0.1333,0.1667 --soft-gl --out "$t/sp" 2>&1) \
     && a=$(uv run -q --no-project --with pillow python - "$t/sp" <<'PY'
import glob, sys
from PIL import Image
e = []
for f in sorted(glob.glob(sys.argv[1] + "/spill-t*.png")):
    k = round(float(f.rsplit("-t", 1)[1][:-4]) * 30); x = 200 + 3 * k
    im = Image.open(f).convert("L"); px = im.load(); bg = px[30, 30]
    e.append(sum(max(0, px[i, j] - bg) for i in range(x - 40, x + 42) for j in range(140, 222) if not (x - 4 <= i <= x + 6 and 176 <= j <= 186)))
spread = (max(e) - min(e)) / (sum(e) / len(e)) if e and min(e) > 0 else 9
print(f"{len(e)} frames, glow {[round(v) for v in e]}, spread {spread:.0%}")
sys.exit(0 if len(e) == 6 and spread < 0.2 else 1)
PY
  ); then ok "components: film-finish's spill keeps a small moving light's glow steady ($a)"
  else bad "components: film-finish's spill on a small moving light: $a"; fi
  # the finishing chain playbook/08 gives for a finished film runs as written, and gives the same bytes twice
  python3 - "$ROOT/playbook/08-vfx-and-motion-sources.md" "$t/chain.sh" <<'PY'
import re, sys
s = open(sys.argv[1], encoding="utf-8").read()
m = re.search(r"<!-- finish-chain:[^>]*-->\n```bash\n(.*?)```", s, re.S)
open(sys.argv[2], "w").write(m.group(1) if m else "exit 9\n")
PY
  ffmpeg -nostdin -v error -y -f lavfi -i "testsrc2=s=320x180:d=0.5:r=24" -c:v libx264 -pix_fmt yuv420p "$t/in.mp4"
  (cd "$t" && sed 's/ffmpeg -i/ffmpeg -nostdin -v error -y -i/' chain.sh > c1.sh && sed 's/out\.mp4/out2.mp4/' c1.sh > c2.sh && bash c1.sh && bash c2.sh) 2>"$t/chain.err"; rc=$?
  if [ $rc = 0 ] && [ -s "$t/out.mp4" ] && [ "$(ffmpeg -nostdin -v error -i "$t/out.mp4" -f md5 - 2>&1)" = "$(ffmpeg -nostdin -v error -i "$t/out2.mp4" -f md5 - 2>&1)" ]
  then ok "playbook/08's finishing chain (ffmpeg) runs as written and gives the same frames twice"
  else bad "playbook/08's finishing chain ($rc): $(tail -c 300 "$t/chain.err")"; fi
  rm -rf "$t"
}
