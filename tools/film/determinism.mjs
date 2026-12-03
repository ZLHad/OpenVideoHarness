// determinism: is each of a page's frames a function of t (hard rule 1)? The same moments are drawn four ways and the
// lossless PNGs compared (engines/CONTRACT.md):
//   A  one browser, in order (the reference)
//   B  the same browser again, in reverse order, after a frame elsewhere: state carried between frames shows here
//   C  a second browser, in reverse order: what differs between processes (GPU rasterization, caches) shows here
//   D  a fresh browser without the host's clock (--real-clock): a page that reads Math.random, Date or timers shows
//      here; the host holds those at t, so A–C can agree while another renderer would not
// A difference is measured as PSNR over the RGB pixels; hard rule 1 allows a tolerance for the GPU (45 dB).
//
// usage: node tools/film/determinism.mjs <project | page.html> --browser <chrome> [--at t[,t…]] [--samples 6]
//          [--min-psnr 45] [--size WxH] [--dpr 1] [--soft-gl] [--runtime auto|on|off] [--out dir] [--frame-timeout 120] [--json]
//        (bin/vh determinism finds the browser: CHROME_PATH, HyperFrames' chrome-headless-shell, then Chrome or Chromium)
//
// --frame-timeout 120: a frame not drawn after this many seconds, in any of the four ways, stops the check at once
// (exit 2) and names it: the page's frame never returned, or the browser stopped painting (as bin/vh frames).
// OVH_PAGE_TIMEOUT=S: how long each browser's page may take to set window.film and to be ready (tools/film/host.mjs).
//
// Without --at, --samples moments spread over the film. The PNGs go to <out> (default <project>/out/check/determinism).
// A project with an edit list (edit.json, engines/EDIT.md) is checked run by run: without --at, two frames inside each run
// and the two frames either side of each cut (where a run starts after another, what one carries into the next shows),
// each at its frame's exact time; --samples is not used there. --size is not taken (the edit list's own size).
// Exit: 0 A, B and C agree (identical, or above --min-psnr) · 1 they do not, or a frame failed · 2 could not draw.
// D only warns, its errors too: it tells whether the page leans on the host's clock.
//
// --json: the verdict as a record on stdout, every line above on stderr (tools/schemas/output/determinism.schema.json, the
// shape of bin/vh check --json): {"version": 1, "tool", "page", "kind", "size", "dpr", "min_psnr", "exit", "verdict",
// "counts": {"fail", "warn", "info"}, "frames": [{"t", "reversed", "other_browser", "no_clock"}], "worst", "ms_per_frame",
// "findings": [{"kind", "severity", "message", "t", "t1", "evidence"}], "out"}. Each comparison is a PSNR in dB, or
// "identical", "not drawn" or "could not compare"; worst is the lowest of A–C's in dB, null when all were identical.
// Kinds: determinism.differs (B or C under --min-psnr), determinism.frame (a frame of A–C failed) and determinism.clip (an
// edit list's footage decoded two ways differs) fail; determinism.clock (D differs or fails) warns. Exit 2: tools/jsonerr.py's shape.
import "./jsonout.mjs";   // first: with --json, the lines a person reads go to stderr from here on
import fs from "node:fs";
import path from "node:path";
import { spawnSync } from "node:child_process";

const FFMPEG = process.env.OVH_FFMPEG || "ffmpeg";
import { openFilm } from "./host.mjs";
import { build as buildEdit, clipIndex, clipRaw, clipSums, editProject, openEdit } from "./edit.mjs";   // an edit list's film (engines/EDIT.md)
import { frameAt } from "./timegrid.mjs";
import crypto from "node:crypto";
import "./activity.mjs";   // bin/vh exec's into this: the run's end line in the project's activity log
import { mark, record } from "./jsonout.mjs";

process.stdout.on("error", (e) => { if (e.code !== "EPIPE") throw e; });
const HELP = fs.readFileSync(new URL(import.meta.url), "utf8").split("\nimport ")[0].replace(/^\/\/ ?/gm, "");
const argv = process.argv.slice(2);
if (!argv.length || argv.includes("-h") || argv.includes("--help")) { process.stdout.write(HELP.trimEnd() + "\n"); process.exit(argv.length ? 0 : 2); }
const bail = (msg) => { console.error("determinism: " + msg); process.exit(2); };
const o = { samples: 6, minPsnr: 45, dpr: 1, runtime: "auto", frameTimeout: 120 };
let target = null, at = null, out = null, size = null;
const r3 = (t) => Math.round(t * 1000) / 1000;
for (let i = 0; i < argv.length; i++) {
  const a = argv[i], [k, inline] = a.startsWith("--") && a.includes("=") ? [a.slice(0, a.indexOf("=")), a.slice(a.indexOf("=") + 1)] : [a, undefined];
  const val = () => { const v = inline !== undefined ? inline : argv[++i]; if (v === undefined) bail(`${k} needs a value`); return v; };
  const num = (v, what, min) => { const x = Number(v); if (v === "" || !Number.isFinite(x) || x < min) bail(`${what}: ${v} is not a number ≥ ${min}`); return x; };
  if (k === "--at") at = [...new Set(val().split(",").map((v) => r3(num(v.trim(), "--at", 0))))];
  else if (k === "--samples") o.samples = Math.floor(num(val(), k, 1));
  else if (k === "--min-psnr") o.minPsnr = num(val(), k, 0);
  else if (k === "--dpr") o.dpr = num(val(), k, 0.25);
  else if (k === "--frame-timeout") o.frameTimeout = num(val(), k, 1);
  else if (k === "--size") { const m = val().match(/^(\d+)x(\d+)$/); if (!m || !+m[1] || !+m[2]) bail("--size: write it as 1920x1080"); size = [+m[1], +m[2]]; }
  else if (k === "--out") out = val();
  else if (k === "--browser") o.browser = val();
  else if (k === "--soft-gl") o.softGl = true;
  else if (k === "--json") { /* tools/film/jsonout.mjs */ }
  else if (k === "--runtime") { o.runtime = val(); if (!["auto", "on", "off"].includes(o.runtime)) bail("--runtime: auto, on or off"); }
  else if (k.startsWith("-")) bail(`unknown option ${k} (-h for the options)`);
  else if (target) bail(`one project or page, got ${target} and ${a}`);
  else target = a;
}
if (!target) bail("which project or page? (-h for the usage)");
if (!o.browser) bail("no browser: pass --browser <chrome>, or run it as bin/vh determinism");
if (!fs.existsSync(target)) { mark("not_found"); bail(`no project or page at ${target}`); }
mark("failed");   // the arguments are good: an exit 2 from here on is a page that could not be drawn
const opts = { ...o, width: size && size[0], height: size && size[1] };
const editRoot = editProject(target);
let doc = null;
if (editRoot) {
  if (size) bail("--size: an edit list's film is drawn at its own size (edit.json's size)");
  try { doc = buildEdit(editRoot, false); } catch (e) { bail(e.message); }
}

let live = null;   // the browser drawing now: closed before a stop
const open = async (extra = {}) => { try { live = editRoot ? await openEdit(editRoot, { ...opts, ...extra, doc }) : await openFilm(target, { ...opts, ...extra }); return live; } catch (e) { bail(e.message); } };
// one frame: back within --frame-timeout, or the check stops there and says which (a page or a browser that stopped
// painting does not come back, and every frame queued behind it would wait too)
const timely = (p, what) => {
  let timer;
  p.catch(() => { /* given up on */ });
  return Promise.race([p, new Promise((_, no) => { timer = setTimeout(() => no(Object.assign(new Error(`${what}: no picture after ${o.frameTimeout} s ` +
    "(--frame-timeout): the page's frame never returned, or the browser stopped painting"), { stuck: true })), o.frameTimeout * 1000); })]).finally(() => clearTimeout(timer));
};
const stop = async (msg) => { console.error("determinism: " + msg); if (live) { try { await live.close(); } catch { /* gone */ } } process.exit(2); };
const A = await open();
if (!(A.duration > 0) && !at) { await A.close(); bail("the page gives no duration: pass --at"); }
// an edit list's: two frames inside each run, and the last frame before each cut with the first after it
const byRun = () => [...new Set(doc.runs.flatMap((r, i) => {
  const [K0, K1] = r.frames, n = K1 - K0;
  return [...(i ? [K0 - 1, K0] : []), K0 + Math.floor(n / 3), K0 + Math.floor((2 * n) / 3)];
}))].sort((p, q) => p - q).map((k) => k / doc.fps);
const times = at || (editRoot ? byRun() : Array.from({ length: o.samples }, (_, k) => r3(A.duration * (k + 0.5) / o.samples)));
const bad = times.filter((t) => t < 0 || (A.duration > 0 && t >= A.duration));
if (bad.length) { await A.close(); bail(`${bad.join(", ")} s: outside the film (0 up to ${A.duration} s)`); }
const outDir = path.resolve(out || path.join(A.root, "out", "check", "determinism"));
fs.mkdirSync(outDir, { recursive: true });
const rel = (f) => { const r = path.relative(process.cwd(), f); return r && !r.startsWith("..") ? r : f; };
console.log(`determinism: ${rel(A.page)} · ${A.kind === "edit" ? `an edit list, ${doc.runs.length} runs (two frames in each, and either side of each cut)` : A.kind === "film" ? "window.film" : A.kind === "__vh" ? "window.__vh" : "HyperFrames runtime"} · ${A.width}x${A.height}` +
  `${o.dpr !== 1 ? ` @${o.dpr}x` : ""} · ${times.length} moment${times.length > 1 ? "s" : ""} · ${A.version}`);

let failed = 0, dErrors = 0;
const ms = [], touched = new Set();
// draw the times in this order, write <way>-t<seconds>.png, return { t: file }. A frame that fails, or a page error,
// fails the check in A, B and C; in D (no host clock) it is a sign of the same thing D looks for, and only warns
const findings = [], find = (kind, severity, message, t, evidence) => findings.push({ kind, severity, message, t: t ?? null, t1: null, evidence: evidence || {} });
const flag = (way, t, msg) => { if (way === "D") dErrors++; else { failed++; find("determinism.frame", "fail", `${way} t=${t} s: ${msg}`, t, { way }); } console.log(`  ${way} t=${t} s: ${msg}${way === "D" ? " (warning: without the host's clock)" : ""}`); };
async function pass(film, way, order, warm) {
  const files = {};
  if (warm !== undefined) await timely(film.frame(warm), `${way} t=${warm} s`).catch(async (e) => { if (e.stuck) await stop(e.message); });   // a frame elsewhere first, so carried state shows
  for (const t of order) {
    const t0 = Date.now();
    try {
      const { png, touched: tc } = await timely(film.frame(t), `${way} t=${t} s`).catch(async (e) => { if (e.stuck) await stop(e.message); throw e; });
      if (way === "A") { ms.push(Date.now() - t0); tc.forEach((c) => touched.add(c)); }
      const f = path.join(outDir, `${way}-t${t.toFixed(3).padStart(8, "0")}.png`);
      fs.writeFileSync(f, png); files[t] = f;
      const p = film.problems(); if (p.length) flag(way, t, p.join(" | "));
    } catch (e) { flag(way, t, e.message); }
  }
  return files;
}
const rev = [...times].reverse(), elsewhere = r3((times[0] + (times[1] ?? times[0] + 1)) / 2);
const a = await pass(A, "A", times);
const b = await pass(A, "B", rev, A.duration > elsewhere ? elsewhere : 0);
await A.close();
const C = await open(); const c = await pass(C, "C", rev); await C.close();
const D = await open({ realClock: true }); const d = await pass(D, "D", rev); await D.close();

// "identical", or the PSNR in dB (ffmpeg's psnr filter over RGB)
function compare(x, y) {
  if (!x || !y) return null;
  if (Buffer.compare(fs.readFileSync(x), fs.readFileSync(y)) === 0) return Infinity;
  const r = spawnSync(FFMPEG, ["-v", "info", "-nostats", "-i", x, "-i", y, "-lavfi", "[0]format=rgb24[p];[1]format=rgb24[q];[p][q]psnr", "-f", "null", "-"], { encoding: "utf8" });
  const m = (r.stderr || "").match(/average:(inf|[\d.]+)/);
  return m ? (m[1] === "inf" ? Infinity : +m[1]) : NaN;
}
const say = (v) => (v === null ? "not drawn" : v === Infinity ? "identical" : Number.isNaN(v) ? "could not compare" : `${v.toFixed(1)} dB`);
let worst = Infinity, clockOnly = false;
const rows = [], jv = (v) => (v === null ? "not drawn" : v === Infinity ? "identical" : Number.isNaN(v) ? "could not compare" : Math.round(v * 100) / 100);
console.log(`  ${"t".padStart(8)}   ${"same browser, reversed".padEnd(24)}${"other browser".padEnd(16)}without the host's clock`);
for (const t of times) {
  const vb = compare(a[t], b[t]), vc = compare(a[t], c[t]), vd = compare(a[t], d[t]);
  for (const v of [vb, vc]) if (v !== null && !(v >= o.minPsnr)) failed++;
  rows.push({ t, reversed: jv(vb), other_browser: jv(vc), no_clock: jv(vd) });
  const low = [["the same browser, reversed", vb], ["another browser", vc]].filter(([, v]) => v !== null && !(v >= o.minPsnr));
  if (low.length) find("determinism.differs", "fail", `t=${t} s: ${low.map(([w, v]) => `${w} ${say(v)}`).join(", ")}, under ${o.minPsnr} dB`, t, { reversed: jv(vb), other_browser: jv(vc), min_psnr: o.minPsnr });
  for (const v of [vb, vc]) if (v !== null && !Number.isNaN(v)) worst = Math.min(worst, v);
  if (vd !== null && !(vd >= o.minPsnr)) clockOnly = true;
  console.log(`  ${t.toFixed(3).padStart(8)}   ${say(vb).padEnd(24)}${say(vc).padEnd(16)}${say(vd)}`);
}
// an edit list's footage: each frame sampled in a clip run decoded alone (a seek) and again in one decode from the run's
// first frame on, summed as it streams: ffmpeg decoding a fixed file is exact, so the two are the same bytes, no tolerance
if (editRoot) {
  const W = Math.round(doc.size[0] * o.dpr), H = Math.round(doc.size[1] * o.dpr), md5 = (b) => crypto.createHash("md5").update(b).digest("hex");
  for (const r of doc.runs.filter((x) => x.draw === "clip")) {
    const ks = times.map((t) => frameAt(t, doc.fps)).filter((k) => k >= r.frames[0] && k < r.frames[1]);
    if (!ks.length) continue;
    try {
      const js = ks.map((k) => clipIndex(r, k, doc.fps)), run = await clipSums(r, editRoot, r.j0, js, W, H);
      const off = js.filter((j) => md5(clipRaw(r, editRoot, j, 1, W, H)[0] || Buffer.alloc(0)) !== run.get(j));
      if (off.length) { failed++; find("determinism.clip", "fail", `${r.entry} (${r.path}): source frames ${off.join(", ")} decoded alone differ from one run from its first`, null, { entry: r.entry, path: r.path, frames: off }); }
      console.log(`  ${r.entry} (${r.path}): ${js.length} source frame${js.length === 1 ? "" : "s"} decoded alone and in one run from its first: ` +
        (off.length ? `frames ${off.join(", ")} differ` : "the same bytes"));
    } catch (e) { failed++; find("determinism.clip", "fail", `${r.entry} (${r.path}): ${e.message}`, null, { entry: r.entry, path: r.path }); console.log(`  ${r.entry} (${r.path}): ${e.message}`); }
  }
}
ms.sort((p, q) => p - q);
if (ms.length) console.log(`  a frame takes ${ms[Math.floor(ms.length / 2)]} ms (median: draw and capture)`);
if (dErrors) clockOnly = true;
if (clockOnly && !failed) {   // only when A–C agree: otherwise D differs for the same reason they do
  find("determinism.clock", "warn", `without the host's clock the frames differ${dErrors ? " or fail" : ""}${touched.has("Math.random") ? " (the page reads Math.random)" : ""}: the page leans on the host holding its clocks at t`,
    null, { errors: dErrors, math_random: touched.has("Math.random") });
  console.log(`  warning: without the host's clock the frames differ${dErrors ? " or fail" : ""}${touched.has("Math.random") ? " (the page reads Math.random)" : ""}: the page leans on the ` +
    `host holding its clocks at t. Hard rule 1: take time from t and randomness from a seeded hash, or a renderer that does not hold them will draw other frames.`);
}
console.log(`determinism: ${failed ? `does not hold (${failed} difference${failed > 1 ? "s" : ""} under ${o.minPsnr} dB or failed frames)` :
  `holds${worst === Infinity ? ", every frame identical" : `, worst ${worst.toFixed(1)} dB`}`} · PNGs in ${rel(outDir)}`);
const counts = { fail: findings.filter((f) => f.severity === "fail").length, warn: findings.filter((f) => f.severity === "warn").length, info: 0 };
record({ version: 1, tool: "bin/vh determinism", page: A.page, kind: A.kind, size: [A.width, A.height], dpr: o.dpr, min_psnr: o.minPsnr, exit: failed ? 1 : 0, verdict: failed ? "fail" : "pass",
  counts, frames: rows, worst: worst === Infinity ? null : Math.round(worst * 100) / 100, ms_per_frame: ms.length ? ms[Math.floor(ms.length / 2)] : null, findings, out: outDir });
process.exit(failed ? 1 : 0);
