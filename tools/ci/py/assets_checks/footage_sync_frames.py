import json, math, os, subprocess, sys
fp, bad = sys.argv[1], []
names = sorted(os.listdir(f"{fp}/assets/frames/cam-pad"))
if names[0] != "00000.jpg" or names[-2:] != ["00059.jpg", "frames.json"] or len(names) != 61:
    bad.append(f"cam-pad's frames: {names[:2]} … {names[-2:]} ({len(names)})")
spec = json.load(open(f"{fp}/assets/frames/crs-png/frames.json", encoding="utf-8"))
if spec["frames"] != [0, 60] or spec["map"]["t0"] != 1.0 or spec["clip_frames"] != [0, 122]:
    bad.append(f"crs-png's frames.json: {spec}")
for n in (0, 1, 30, 59):   # film frame n shows clip frame ⌊(2.5·(n/30 − 1) + 2.5)·25 + 10⁻⁶⌋, whose luma is 4·j mod 256
    j = math.floor((2.5 * (n / 30 - 1) + 2.5) * 25 + 1e-6)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f"{fp}/assets/frames/crs-png/{n:05d}.png", "-vf", "format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    got = sum(raw) / max(1, len(raw))
    if abs(got - (4 * j) % 256) > 3:
        bad.append(f"crs-png film frame {n}: luma {got:.1f}, clip frame {j} has {(4 * j) % 256}")
R = {r["id"]: r for r in json.load(open(f"{fp}/assets/ledger.json", encoding="utf-8"))["assets"]}
f = R.get("cam-crs.frames") or {}
if f.get("derived_from") != "cam-crs" or f.get("license", {}).get("class") != "cc-by" or f.get("path") != "assets/frames/cam-crs/" or R["cam-pad"]["path"] != "assets/footage/cam-pad/":
    bad.append(f"the frames' record: {f}")
if json.load(open(f"{fp}/assets/footage/cam-crs/clip.json", encoding="utf-8"))["sync"] != {"group": "launch", "c": 2.5, "k": 2.5}:
    bad.append("cam-crs's sync row")
print("\n".join(bad)); sys.exit(1 if bad else 0)
