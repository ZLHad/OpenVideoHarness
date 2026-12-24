"""A film with sound is a version like any (bin/vh mux): the film it replaces is kept with its records, a patch finds how
the picture was rendered by itself, frames patched in the film replaced are named with the command that keeps them, what a
person said must stay is still there, and another film's lost keep stops nothing. Then a film changed after delivery.

usage: python3 mux_versions.py <scratch-dir>   (bin/vh render needs a browser: render_checks calls it where there is one)
"""
import json
import os
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[4]
P = Path(sys.argv[1]).resolve() / "mux film"   # a space: the command mux suggests is quoted
bad = []


def expect(name, cond):
    if not cond:
        bad.append(name)


def vh(*args, code=0, env=None):
    r = subprocess.run([os.environ.get("VH_BASH") or "bash", str(ROOT / "bin/vh"), *map(str, args)], capture_output=True, text=True,
                       encoding="utf-8", stdin=subprocess.DEVNULL, env=dict(os.environ, PYTHONUTF8="1", **(env or {})))
    if r.returncode != code:
        bad.append(f"{' '.join(map(str, args))[:160]}: exit {r.returncode}, expected {code}: {(r.stdout + r.stderr)[-500:]}")
    return r.stdout + r.stderr


def versions():
    return {v["id"]: v for v in json.loads(vh("versions", P, "--json"))["versions"]}


def status():
    return json.loads(vh("status", P, "--json"))


def picture(f):
    return subprocess.run(["ffmpeg", "-v", "error", "-i", str(f), "-map", "0:v", "-c", "copy", "-f", "md5", "-"], capture_output=True, text=True).stdout


def tone(name, hz):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f={hz}:d=3", str(P / "audio" / name)], check=True)
    return P / "audio" / name


(P / "audio").mkdir(parents=True)
(P / "BRIEF.md").write_text("# BRIEF\n## Spec\n- Effort: quick\n", encoding="utf-8")
page = (ROOT / "tools/film/fixture/index.html").read_text(encoding="utf-8")
page = page.replace("window.film = {", "window.film = { shots: [{ id: 'S01', start: 0, end: 1.5 }, { id: 'S02', start: 1.5, end: 3 }],", 1)
(P / "index.html").write_text(page, encoding="utf-8")
draft, film = P / "out/draft.mp4", P / "out/film.mp4"
vh("render", P, "--gop", "15", "--workers", "2", "--out", draft)
a = vh("mux", draft, tone("one.wav", 330), film)
V = versions()
expect(f"mux: a version that follows its picture's: {a}", "version v2: out/film.mp4 (from v1)" in a and V["v2"]["made_by"] == "mux"
       and V["v2"]["changed"] == {"audio": "audio/one.wav", "sound": True, "picture": "same"} and V["v2"]["frames"] == V["v1"]["frames"] and V["v2"]["snapshot"])
expect(f"the film clients show is the one with sound: {status()['media'].get('film')}", status()["media"].get("film") == "out/film.mp4")
T = json.loads(vh("timeline", P, "--resolved", "--json"))
expect(f"…and its shots and rate are still read, from the record mux kept: {T['fps_from']} {T['shots']}", T["fps_from"] == "out/film.mp4.mux.json" and T["cfr"] is True
       and T["duration"] == 3 and [x["id"] for x in T["shots"]] == ["S01", "S02"])
expect("a sound can be kept from it", "kept k1" in vh("versions", "keep", "add", P, "v2", "--track", "sound", "--said", "声音别动"))
r = vh("versions", "audit", P, "v1", "v2")
expect(f"audit, silent picture against the film: the picture unchanged: {r}", "picture: unchanged (exact)" in r)

# patch reads the picture's record from the mux record; the sound's record stays with the patched film and goes with the old one
(P / "index.html").write_text(page.replace('x.fillStyle = "#fc0";', 'x.fillStyle = t >= 1.4 && t < 1.7 ? "#0cf" : "#fc0";', 1), encoding="utf-8")
a = vh("patch", film, "--frames", "42-50", "--in-place")
expect(f"patch on a muxed film, no --sidecar: {a[-300:]}", "version v3: out/film.mp4 (from v2)" in a)
here = json.loads((P / "out/film.mp4.mux.json").read_text(encoding="utf-8"))
kept = P / "out/versions/v2/film.mp4.mux.json"
old = json.loads(kept.read_text(encoding="utf-8")) if kept.is_file() else {}
expect(f"the patched film still says which mix it is, by its own size: {here['audio']} {here['film']}",
       here["audio"] == "../audio/one.wav" and here["film"]["size"] == film.stat().st_size)
expect(f"the film kept has its record, the files it names still found: {old.get('video')} {old.get('audio')}",
       old and (kept.parent / old["audio"]).resolve() == (P / "audio/one.wav").resolve() and (kept.parent / old["video"]).resolve() == draft.resolve())
a = vh("patch", film, "--seconds", "30-40", code=2)
expect(f"patch, seconds past the end: said in seconds: {a}", "--seconds 30-40: the film is 3.000 s long" in a)

# the sound changed: muxed again from the draft, which does not have the patch
vh("versions", "keep", "add", P, "v3", "--track", "picture", "--seconds", "1.4-1.7", "--said", "这几帧就这样")
patched = picture(film)
a = vh("mux", draft, tone("two.wav", 440), film)
V = versions()
expect(f"mux over a patched film: that one is kept, its frames named: {a}", V["v3"]["state"] == "kept" and V["v3"]["held_by"] == ["k2"]
       and picture(P / V["v3"]["file"]) == patched and "frames 42–50 drawn again" in a and (P / "out/versions/v3/film.mp4.render.json").is_file())
expect("the patch's record does not stay beside a film that lacks it", not (P / "out/film.mp4.render.json").exists())
line = next((x for x in a.splitlines() if "take the picture from v3: " in x), "")
again = shlex.split(line.split("take the picture from v3: ", 1)[-1])
expect(f"the command it gives: {again}", again[:2] == ["bin/vh", "mux"] and len(again) == 5)
if again[:2] == ["bin/vh", "mux"]:
    a = vh(*again[1:])
    expect(f"…keeps them: {a}", picture(film) == patched and "drawn again" not in a and versions()["v5"]["from"] == "v3")
    r = vh("versions", "audit", P, "v3", "v5", "--change", "sound")
    expect(f"audit: the keep is held, the sound is what changed: {r}", "keep k2" in r and "held" in r.split("keep k2")[1] and "picture: unchanged (exact)" in r)
expect("the draft renders again with keeps open", "version v6: out/draft.mp4" in vh("render", P, "--gop", "15", "--workers", "2", "--out", draft))

# going back: each film with its own records
vh("versions", "use", P, "v2", "--video-only")
m = json.loads((P / "out/film.mp4.mux.json").read_text(encoding="utf-8"))
expect(f"use v2: its own mux record is back, its paths from there: {m['audio']} {m['film']}", m["audio"] == "../audio/one.wav" and m["film"]["size"] == film.stat().st_size
       and not (P / "out/film.mp4.render.json").exists() and (P / "out/versions/v5/film.mp4.mux.json").is_file())

# a kept film lost outside bin/vh: its own path is not written over, another film is
(P / "out/versions/v3/film.mp4").rename(P / "moved-away.mp4")
before = film.read_bytes()
a = vh("mux", draft, P / "audio/two.wav", film, code=1)
expect(f"mux over the film whose keep is lost: refused, nothing left behind: {a}", "cannot be verified" in a and film.read_bytes() == before
       and not [f for f in (P / "out").iterdir() if ".mux-" in f.name])
expect("another film goes on", "version v7: out/draft.mp4" in vh("render", P, "--gop", "15", "--workers", "2", "--out", draft))
(P / "moved-away.mp4").rename(P / "out/versions/v3/film.mp4")

# a patch says which mix its sound is only by the record of the film it was made of, never by the one it replaces
other, saved = P / "out/other.mp4", P / "out/saved.mp4"
vh("mux", draft, P / "audio/one.wav", saved)
vh("mux", draft, P / "audio/two.wav", other)
vh("patch", other, "--frames", "60-70", "--out", saved)
m = json.loads((P / "out/saved.mp4.mux.json").read_text(encoding="utf-8"))
expect(f"patch saved over another film: its own sound's record: {m['audio']}", m["audio"] == "../audio/two.wav" and m["film"]["size"] == saved.stat().st_size)
vh("patch", draft, "--frames", "60-70", "--out", saved)
expect("a silent film patched over one with sound: no record of a sound", not (P / "out/saved.mp4.mux.json").exists())
(P / "out/saved.mp4.mux.json").write_text(json.dumps(dict(m, film={"size": 5, "duration": 3})), encoding="utf-8")
vh("patch", saved, "--frames", "60-70", "--in-place")
f = P / "out/saved.mp4.mux.json"
expect("a sound record that was not this film's is not made to look like it", not f.exists() or json.loads(f.read_text(encoding="utf-8"))["film"]["size"] != saved.stat().st_size)

# the picture's file is newer than the patch, its render is not: still said, with the flags that were given
short = tone("short.wav", 500)
subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=500:d=1", str(short)], check=True)
vh("mux", draft, P / "audio/one.wav", other)
vh("patch", other, "--frames", "60-70", "--in-place")
vh("patch", draft, "--frames", "0-5", "--in-place")
a = vh("mux", draft, short, other, "--allow-short", "--subs-off")
expect(f"a picture patched elsewhere since still lacks these frames, and the command keeps the flags: {a}", "frames 60–70 drawn again" in a and "older and does not have them" in a
       and "--subs-off --allow-short" in a)
vh("render", P, "--gop", "15", "--workers", "2", "--out", draft)
vh("versions", "use", P, next(v["id"] for v in reversed(versions().values()) if v["film"] == "out/other.mp4" and v["state"] == "kept" and v["made_by"] == "patch"), "--video-only")
a = vh("mux", draft, P / "audio/one.wav", other)
expect(f"a picture rendered after the patch has it: nothing to say: {a}", "drawn again" not in a)

# the version record cannot be written (a full disk): the new film is in place all the same, and says so
sys.path.insert(0, str(ROOT / "tools"))
import contextlib, io   # noqa: E402,E401
from audio import mux   # noqa: E402
real, said = mux.versions.write, io.StringIO()


def full(*_a):
    raise OSError(28, "No space left on device")


mux.versions.write, sys.argv = full, ["mux", str(draft), str(P / "audio/two.wav"), str(other)]
try:
    with contextlib.redirect_stdout(said):
        mux.main()
except SystemExit as e:
    bad.append(f"mux, the record cannot be written: exit {e}")
finally:
    mux.versions.write = real
m = json.loads((P / "out/other.mp4.mux.json").read_text(encoding="utf-8")) if other.is_file() else {}
expect(f"mux, the record cannot be written: the film is there with its own record, and it is said: {said.getvalue()}", m.get("audio") == "../audio/two.wav"
       and m["film"]["size"] == other.stat().st_size and "could not be written" in said.getvalue())
vh("versions", P)

# a muxed film outside the project: the page's folder, whose Chrome bin/vh patch takes, is found by the record mux kept
away = P.parent / "away"
away.mkdir()
vh("mux", draft, P / "audio/one.wav", away / "film.mp4")
import hf_browser   # noqa: E402
expect(f"patch's Chrome: the page's folder: {hf_browser.patch_source([str(away / 'film.mp4'), '--frames', '1-2'])}",
       Path(hf_browser.patch_source([str(away / "film.mp4"), "--frames", "1-2"])).resolve() == P)
vh("gif", other, "120", "0.5")
vh("gif", other, "120", "24000/1001")
vh("gif", other, "120", "0", code=2)

# outside a project: put in place as before, no record of another film left beside it
out = P.parent / "loose"
out.mkdir()
(out / "film.mp4").write_bytes(b"old")
(out / "film.mp4.render.json").write_text("{}", encoding="utf-8")
vh("mux", draft, P / "audio/one.wav", out / "film.mp4")
expect(f"mux outside a project: {sorted(f.name for f in out.iterdir())}", sorted(f.name for f in out.iterdir()) == ["film.mp4", "film.mp4.mux.json"])

# delivered, then changed: the copy to upload is the earlier film
(P / "out/film.upload.mp4").write_bytes(b"copy")
sent = {"version": 1, "tool": "bin/vh deliver", "output": "film.upload.mp4", "master": "film.mp4", "master_size": film.stat().st_size, "time": "2026-12-25T12:00:00+0800"}
(P / "out/film.upload.mp4.deliver.json").write_text(json.dumps(sent), encoding="utf-8")
s = status()
expect(f"delivered: {s['stations'][-1]}", s["stations"][-1]["state"] == "done" and s["deliveries"][0]["master_changed"] is False)
vh("versions", "use", P, "v5", "--video-only")
s = status()
expect(f"the film changed since: not delivered any more: {s['stations'][-1]} {s['next_step']}", s["stations"][-1]["state"] == "in_progress" and s["waiting_on"] == "agent"
       and s["deliveries"][0]["master_changed"] is True and "out/film.mp4 changed after bin/vh deliver made out/film.upload.mp4" in s["stations"][-1]["note"])
vh("versions", "use", P, "v2", "--video-only")
expect("the delivered film back: delivered again", status()["stations"][-1]["state"] == "done")
film.rename(P / "elsewhere.bin")
expect("a master moved off this machine is no change", status()["deliveries"][0]["master_changed"] is False)

print("ok" if not bad else "\n".join(bad))
sys.exit(1 if bad else 0)
