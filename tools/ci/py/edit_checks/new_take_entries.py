import json, re, subprocess, sys
p = sys.argv[1]
md5 = lambda f: [l.split(",")[-1].strip() for l in subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "framemd5", "-"], capture_output=True, text=True).stdout.splitlines() if l and not l.startswith("#")]   # noqa: E731
a, b = md5(p + "/out/film.mp4"), md5(p + "/out/fresh.mp4")
same, psnr = a == b, None
if not same and len(a) == len(b):
    r = subprocess.run(["ffmpeg", "-v", "info", "-i", p + "/out/film.mp4", "-i", p + "/out/fresh.mp4", "-lavfi", "psnr", "-f", "null", "-"], capture_output=True, text=True).stderr
    m = re.findall(r"min:(inf|[\d.]+)", r)
    psnr = m[-1] if m else None
    same = bool(m) and (m[-1] == "inf" or float(m[-1]) >= 45)
side = json.load(open(p + "/out/film.mp4.render.json"))
runs = {r["entry"]: (r["frames"], [c["frames"] for c in r["chunks"]]) for r in side["runs"]}
ok = same and len(a) == 68 and runs.get("S02") == ([9, 21], [[9, 19], [19, 21]]) and (runs.get("S03") or [None])[0] == [21, 39] and (runs.get("S05") or [None, None])[1] == [[45, 54]]
# what failed, for the line below (on GitHub's macOS runner, 11-24, this failed with every command's exit as wanted)
open(sys.argv[2], "w", encoding="utf-8").write(f"patched vs fresh: {len(a)} and {len(b)} frames (want 68), "
    + ("the same frames" if a == b else f"min PSNR {psnr} (want 45 or more)") + f"; runs S02 {runs.get('S02')}, S03 {runs.get('S03')}, S05 {runs.get('S05')}")
sys.exit(0 if ok else 1)
