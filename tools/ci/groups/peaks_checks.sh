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
  if [ $rc = 0 ] && [ $rc2 = 0 ] && python3 - "$a" "$b" "$p" <<'PY'
import json, os, sys
a, b, p = json.loads(sys.argv[1]), json.loads(sys.argv[2]), sys.argv[3]
ok = a["version"] == 1 and a["bins"] == 4 and len(a["peaks"]) == 4 and a["state"] == "made" and b["state"] == "up to date" and a["peaks"] == b["peaks"] and a["source"] == "audio/mix.wav"
quiet, loud = a["peaks"][:2], a["peaks"][2:]
ok = ok and all(abs(lo) < 0.02 and abs(hi) < 0.02 for lo, hi in quiet) and all(-1 <= lo < -0.5 and 0.5 < hi <= 1 for lo, hi in loud) and abs(a["duration"] - 2) < 0.01
f = f"{p}/out/proxy/audio-mix.peaks-4.json"
s = os.stat(f"{p}/audio/mix.wav")
ok = ok and os.path.isfile(f) and json.load(open(f))["source_ident"]["size"] == s.st_size
sys.exit(0 if ok else 1)
PY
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
  if [ "$a" = made ] && [ "$b" = "out/film.mp4 True" ] && [ -f "$p/out/proxy/film.peaks.json" ] && [ "$c" = 0 ] && [ -f "$t/proxy/outside.peaks.json" ] && [ "$rc:$rc2" = 1:2 ] && python3 - "$t" <<'PY'
import json, sys
t = sys.argv[1]
sys.exit(0 if json.load(open(f"{t}/o1"))["error"]["code"] == "not_found" and json.load(open(f"{t}/o2"))["error"]["code"] == "no_project" else 1)
PY
  then ok "peaks: a source that changed is read again; a project means its film; outside a project, proxy/ beside the file; no sound is exit 1 and no such file exit 2, in the error's shape"
  else bad "bin/vh peaks: '$a' '$b' exit $c, $rc, $rc2: $(cat "$t/o1" "$t/o2" | tail -c 300)"; fi
  # what it reads: high tones, one channel alone, two in opposite phase, more than two; a block's doubling; a record of another shape; a folder that takes no file
  a=$(python3 - "$VH_BASH" "$ROOT" "$t" <<'PY' 2>&1
import array, io, json, os, subprocess, sys
sh, root, t = sys.argv[1:]
sys.path.insert(0, f"{root}/tools")
bad = []
def V(*a):
    return subprocess.run([sh, f"{root}/bin/vh", *a], capture_output=True, text=True, stdin=subprocess.DEVNULL)
os.makedirs(f"{t}/s", exist_ok=True)
for name, expr, lo, hi in (("6 kHz", "0.9*sin(2*PI*6000*t)", 0.85, 0.95), ("3.9 kHz", "0.9*sin(2*PI*3900*t)", 0.85, 0.95), ("left only", "0.8*sin(2*PI*440*t)|0", 0.75, 0.85), ("opposite phase", "0.8*sin(2*PI*440*t)|-0.8*sin(2*PI*440*t)", 0.75, 0.85),
                           ("third of three", "0|0|0.8*sin(2*PI*440*t)", 0.75, 0.85), ("a quiet mono", "0.1*sin(2*PI*440*t)", 0.08, 0.12)):
    f = f"{t}/s/{name.replace(' ', '-')}.wav"
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", f"aevalsrc={expr}:s=48000:d=1", f], check=True)
    r = V("peaks", f, "--bins", "4", "--json")
    d = json.loads(r.stdout) if r.returncode == 0 else {}
    want = len(expr.split("|"))
    if not (d.get("channels") == want and d.get("rate") == 48000 and abs(d.get("samples", 0) - 48000) < 2048 and abs(d.get("duration", 0) - 1) < 0.05 and all(lo < mx < hi and -hi < mn < -lo for mn, mx in d.get("peaks", [[9, 9]]))):
        bad.append(f"{name}: exit {r.returncode}, channels {d.get('channels')}, {d.get('peaks')}, {r.stderr[-200:]}")
# blocks: min and max of the whole, whatever the chunks and however often a block doubled; never more than cap
import peaks
for n, cap in ((5, 8), (8, 8), (9, 8), (100, 8), (100001, 16), (1 << 21, 64)):
    a = array.array("h", ((i * 7919) % 40001 - 20000 for i in range(n)))
    if sys.byteorder == "big":
        a.byteswap()
    mins, maxs, total = peaks.blocks(io.BytesIO(a.tobytes()).read, cap=cap)
    if sys.byteorder == "big":
        a.byteswap()
    if total != n or min(mins) != min(a) or max(maxs) != max(a) or len(mins) > cap + 1 or len(mins) != len(maxs):
        bad.append(f"blocks {n}, cap {cap}: {total}, {min(mins)}, {max(maxs)}, {len(mins)} blocks")
    b = peaks.bins_of(mins, maxs, 4)
    if len(b) != min(4, len(mins)) or min(x[0] for x in b) != round(min(a) / 32768, 4) or max(x[1] for x in b) != round(max(a) / 32768, 4):
        bad.append(f"bins of {n}, cap {cap}: {b}")
# a record of another shape, or another tool's rate, is made again; garbage too
f = f"{t}/s/6-kHz.wav"
rec = f"{t}/s/proxy/6-kHz.peaks-4.json"
good = json.load(open(rec))
for name, x in (("a list", "[1]"), ("no list of peaks", json.dumps(dict(good, peaks=7))), ("a peak of another shape", json.dumps(dict(good, peaks=[1, 2, 3, 4]))), ("no duration", json.dumps({k: v for k, v in good.items() if k != "duration"})), ("the old rate", json.dumps(dict(good, rate=8000))), ("garbage", "garbage")):
    with open(rec, "w") as o: o.write(x)
    r = V("peaks", f, "--bins", "4", "--json")
    d = json.loads(r.stdout) if r.returncode == 0 else {}
    r2 = V("peaks", f, "--bins", "4")
    if d.get("state") != "made" or "up to date" not in r2.stdout:
        bad.append(f"a record that is {name}: exit {r.returncode}, {d.get('state')}, {r.stderr[-200:]}")
# a folder that takes no file: the record on stdout all the same, said on stderr
ro = f"{t}/ro"; os.makedirs(ro); subprocess.run(["cp", f, f"{ro}/r.wav"], check=True); os.chmod(ro, 0o555)
r = V("peaks", f"{ro}/r.wav", "--bins", "4", "--json")
os.chmod(ro, 0o755)
if os.geteuid() != 0:
    d = json.loads(r.stdout) if r.returncode == 0 and r.stdout.strip() else {}
    if not (len(d.get("peaks", [])) == 4 and d.get("state") == "made" and "could not be kept" in r.stderr):
        bad.append(f"a read-only folder: exit {r.returncode}, {r.stdout[:120]}, {r.stderr[-200:]}")
print("\n".join(bad) or "ok")
PY
  )
  [ "$a" = ok ] && ok "peaks: every channel kept and 48 kHz: 6 kHz, one channel alone, opposite phase and the third of three read as they are; blocks that double keep the memory bounded and the extremes whole; a record of another shape is made again; a read-only folder still gets the record on stdout" \
    || bad "bin/vh peaks, what it reads: $(printf '%s' "$a" | tail -c 1200)"
  # status's media: the film from versions, each path once it exists; with no working ffmpeg, and it writes nothing
  vh proxy "$p/out/film.mp4" >/dev/null 2>&1; vh thumbs "$p/out/film.mp4" --every 1 >/dev/null 2>&1
  python3 - "$p" <<'PY'
import json, os, sys
p = sys.argv[1]; f = p + "/out/film.mp4"; s = os.stat(f)
os.makedirs(p + "/out/versions", exist_ok=True)
json.dump({"version": 1, "next": 2, "versions": [{"id": "v1", "n": 1, "t": s.st_mtime, "at": "2026-11-06T10:00:00+0800", "film": "out/film.mp4", "file": "out/film.mp4", "made_by": "render", "size": s.st_size, "mtime": s.st_mtime}], "events": []}, open(p + "/out/versions/versions.json", "w"))
PY
  find "$p" -type f | sort > "$t/before"
  a=$(PATH="$t/nof:$PATH" vh status "$p" --json 2>&1); rc=$?
  find "$p" -type f | sort > "$t/after"
  python3 -c 'import os, sys; f = sys.argv[1]; s = os.stat(f); os.utime(f, (s.st_atime, s.st_mtime + 5))' "$p/out/film.mp4"
  b=$(PATH="$t/nof:$PATH" vh status "$p" --json 2>&1)
  if [ $rc = 0 ] && cmp -s "$t/before" "$t/after" && python3 - "$a" "$b" <<'PY'
import json, sys
m, n = json.loads(sys.argv[1])["media"], json.loads(sys.argv[2])["media"]
ok = m == {"film": "out/film.mp4", "version": "v1", "from": "versions", "proxy": "out/proxy/film.mp4", "thumbs": "out/proxy/film.thumbs/thumbs.json", "peaks": "out/proxy/film.peaks.json", "stale": []}
ok = ok and sorted(n["stale"]) == ["peaks", "proxy", "thumbs"]
sys.exit(0 if ok else 1)
PY
  then ok "status media: the current film from versions, its proxy, thumbs and peaks as project-relative paths, what no longer fits the film said; it only reads, with no ffmpeg"
  else bad "status media (exit $rc): $(printf '%s' "$a" | python3 -c 'import json, sys; print(json.load(sys.stdin).get("media"))' 2>&1 | tail -c 400) $(diff "$t/before" "$t/after" | head -3)"; fi
  rm -rf "$t"
}
