// The tracks bin/vh patch puts back as the film had them (sound, subtitles): packet by packet against the film's, the same
// bytes at the same times. A check of the bytes alone passes a sound track that came back later (a muxer that dropped an
// edit list, a start moved), and plays out of step with the picture; one of the times alone misses a track encoded again.
import { spawnSync } from "node:child_process";

const FFMPEG = process.env.OVH_FFMPEG || "ffmpeg";

// A file's packets as stored, for the streams maps names (-map specifiers: "0:1", "0:a:0"), in that order:
// → {tb: [[num, den]…], packets: [[{dts, pts, dur, size, hash}…]…]}, times as BigInt in each stream's own time base,
// hash the payload's MD5 and its side data's
export function hashPackets(file, maps) {
  const r = spawnSync(FFMPEG, ["-v", "error", "-nostdin", "-i", file, ...maps.flatMap((m) => ["-map", m]), "-c", "copy", "-f", "framemd5", "-"],
    { encoding: "utf8", maxBuffer: 1 << 30 });
  if (r.status !== 0) throw new Error(`hashing the packets of ${file}: ${(r.stderr || r.error || "").toString().trim().split("\n")[0] || `exit ${r.status}`}`);
  const tb = maps.map(() => null), packets = maps.map(() => []);
  const big = (x) => { try { return BigInt(x); } catch { return null; } };
  for (const line of r.stdout.split("\n")) {
    const m = /^#tb (\d+): (\d+)\/(\d+)/.exec(line);
    if (m) { if (+m[1] < tb.length) tb[+m[1]] = [BigInt(m[2]), BigInt(m[3])]; continue; }
    if (!line || line.startsWith("#")) continue;
    const p = line.split(",").map((x) => x.trim());
    const k = +p[0];
    if (!(k >= 0 && k < packets.length) || p.length < 6) continue;
    packets[k].push({ dts: big(p[1]), pts: big(p[2]), dur: big(p[3]), size: p[4], hash: p.slice(5).join(",") });
  }
  return { tb, packets };
}

// Where the new file's tracks are not the film's: [line…], empty when each is the same packets at the same times. names:
// what to call each track, in maps' order
export function compareTracks(film, out, names) {
  const problems = [];
  const secs = (x, tb) => (x === null || !tb ? NaN : Number(x * tb[0] * 1000000n / tb[1]) / 1e6);
  const same = (x, tx, y, ty) => x !== null && y !== null && tx && ty && x * tx[0] * ty[1] === y * ty[0] * tx[1];
  names.forEach((name, k) => {
    const a = film.packets[k] || [], b = out.packets[k] || [], ta = film.tb[k], tb = out.tb[k];
    if (!b.length && a.length) { problems.push(`the ${name} is not in the new film`); return; }
    if (a.length !== b.length) { problems.push(`the ${name} has ${b.length} packets in the new film, the film ${a.length}`); return; }
    const payload = (q) => q.hash.split(",")[0];   // the payload's MD5; the side data's (an AAC's skip samples) follow it
    let bytes = 0, side = 0, times = 0, firstBytes = -1, firstSide = -1, firstTime = -1;
    for (let i = 0; i < a.length; i++) {
      if (a[i].size !== b[i].size || payload(a[i]) !== payload(b[i])) { bytes++; if (firstBytes < 0) firstBytes = i; }
      else if (a[i].hash !== b[i].hash) { side++; if (firstSide < 0) firstSide = i; }
      if (!same(a[i].pts, ta, b[i].pts, tb) || !same(a[i].dts, ta, b[i].dts, tb) || !same(a[i].dur, ta, b[i].dur, tb)) { times++; if (firstTime < 0) firstTime = i; }
    }
    const at = (i) => `the first at ${secs(a[i].pts, ta).toFixed(3)} s`;
    const sideNote = side ? `; the side data of ${side} differ too` : "";
    if (bytes) problems.push(`the ${name}: ${bytes} of ${a.length} packets are not the film's bytes (${at(firstBytes)})`);
    else if (times) {
      // each packet's move, exactly: B's time less A's, over both time bases' denominators
      const moves = new Set(a.map((q, i) => (q.pts === null || b[i].pts === null || !ta || !tb ? "?" : String(b[i].pts * tb[0] * ta[1] - q.pts * ta[0] * tb[1]))));
      const shifts = new Set([...moves].filter((x) => x !== "?")), d = shifts.size === 1 && !moves.has("?") ? Number([...shifts][0]) / Number(ta[1] * tb[1]) : NaN;
      problems.push(Number.isFinite(d)
        ? `the ${name}: every packet the film's bytes, but ${Math.abs(d).toFixed(3)} s ${d > 0 ? "later" : "earlier"}${sideNote}: it would play out of step`
        : `the ${name}: every packet the film's bytes, but ${times} of ${a.length} at other times (${at(firstTime)})${sideNote}`);
    } else if (side) problems.push(`the ${name}: the side data of ${side} of ${a.length} packets are not the film's (${at(firstSide)})`);
  });
  return problems;
}
