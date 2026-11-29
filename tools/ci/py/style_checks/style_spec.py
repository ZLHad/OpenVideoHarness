import json, subprocess, sys, tempfile, pathlib
def spec(folder, *a):
    r = subprocess.run([sys.executable, "tools/styles.py", "spec", folder, *a], capture_output=True, text=True)
    return r.returncode, r.stdout, r.stderr
bad = []
rc, out, _ = spec("styles/ink-wash", "--shell")
for want in ("FRAMES='150'", "DUR='5'", "W='1920'", "H='1080'", "SAMPLES='12 51 90 138'", "MP4_LIMIT='1500000'", "JPG_LIMIT='200000'", "PREVIEW_T=''", "POSTER_FRAME='90'", "ASPECTS='landscape'"):
    if want not in out: bad.append(f"spec 1: no {want}")
rc, out, _ = spec("styles/_swatch/demo")
d = json.loads(out)
if (d["frames"], d["aspects"], d["mp4_bytes"], d["poster_bytes"], d["preview"], d["beats"]["type"]) != (240, ["landscape", "portrait"], 2400000, 150000, 2.0, [4.5, 7.0]):
    bad.append(f"spec 2 (the demo): {d['frames']} {d['aspects']} {d['mp4_bytes']} {d['poster_bytes']} {d['preview']} {d['beats']}")
rc, out, _ = spec("styles/_swatch/demo", "--aspect", "portrait")
if json.loads(out)[ "w"] != 1080 or json.loads(out)["out_h"] != 1280: bad.append("the portrait spec")
if spec("styles/ink-wash", "--aspect", "portrait")[0] != 1: bad.append("a portrait version of a landscape spec-1 style was not refused")
t = pathlib.Path(tempfile.mkdtemp())
tok = json.load(open("styles/_swatch/demo/tokens.json", encoding="utf-8"))
for sw, what in (({"spec": 2, "duration": 11}, "11 s"), ({"spec": 2, "duration": 7.01}, "7.01 s (not whole frames)"), ({"spec": 1, "duration": 8}, "spec 1 at 8 s"),
                 ({"spec": 3}, "spec 3"), ({"spec": 2, "beats": [1, 6, 5]}, "beats out of order")):
    (t / "tokens.json").write_text(json.dumps({**tok, "swatch": sw}), encoding="utf-8")
    if spec(str(t))[0] != 1: bad.append(f"{what} was not refused")
print("; ".join(bad) or "spec 1: 150 frames, 1.5 MB, 200 KB, render.sh's four check frames, no preview, landscape only; spec 2: 240 frames, 2.4 MB, 150 KB, a 2 s preview, beats, a portrait version; a length outside 5–10 s or not in whole frames, an unknown spec and beats out of order are refused")
sys.exit(1 if bad else 0)
