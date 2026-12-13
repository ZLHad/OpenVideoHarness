"""bin/vh versions audit on the cuts make_cuts.py made: each case's verdicts, regions, the record's explanation, a revision's
copies, and the failures. Prints "ok", or a line for each thing that is not as it should be.

usage: python3 audit_cases.py <project>
"""
import hashlib, json, os, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
P = Path(sys.argv[1])
bad = []


def audit(*args, code=0):
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "versions.py"), "audit", str(P), *args, "--json"], capture_output=True, text=True)
    if r.returncode != code:
        bad.append(f"audit {' '.join(args)}: exit {r.returncode}, not {code}: {(r.stderr or r.stdout)[-400:]}")
        return None
    return json.loads(r.stdout)


def expect(name, cond):
    if not cond:
        bad.append(name)


def kinds(track, where=None):
    return {g["kind"] for g in track["regions"] if where is None or g["where"] == where}


SPAN = ("--span", "1.4-1.6")

# a patch of 1.40–1.60 s: the frames asked changed, the rest of their GOP drawn again and close, the sound the film's own
r = audit("v1", "v2", *SPAN)
if r:
    pic, snd = r["picture"], r["sound"]
    asked = [g for g in pic["regions"] if g["where"] == "asked"]
    expect("patch: picture unchanged outside what was asked, not exact (the GOP drawn again)", pic["verdict"] == "unchanged" and pic["exact"] is False)
    expect("patch: the frames asked for changed", pic["asked"] == {"changed": True, "redrawn": True, "seconds": [[1.4, 1.6]]} and [g["frames"] for g in asked] == [[42, 47]])
    expect("patch: what is not asked is beside (drawn again to the keyframes) and close",
           {g["where"] for g in pic["regions"]} == {"asked", "beside"} and kinds(pic, "beside") == {"close"})
    expect("patch: the record's windows", pic["redrawn"] == {"how": "patch", "frames": [[40, 49]], "seconds": [[1.333, 1.667]]})
    expect("patch: the GOPs before and after proven by packets",
           {"frames": [0, 39], "how": "packets"}.items() <= next((c for c in pic["checked"] if c["frames"][0] == 0), {}).items()
           and any(c["how"] == "packets" and c["frames"][1] == 119 for c in pic["checked"]))
    c = snd["checked"]   # to the sound's own end: an AAC track can end a frame past the picture (4.011 s), as ffmpeg pads it
    expect(f"patch: sound unchanged, packet for packet; not asked to change ({snd['verdict']}, exact {snd['exact']}, asked {snd['asked']}, checked {c})",
           snd["verdict"] == "unchanged" and snd["exact"] is True and snd["asked"] is None
           and len(c) == 1 and c[0]["how"] == "packets" and c[0]["seconds"][0] == 0 and 3.99 <= c[0]["seconds"][1] <= 4.05)
    expect("patch: where to look", [(s["t"], s["track"], s["where"]) for s in r["seek"]] == [(1.333, "picture", "beside"), (1.6, "picture", "beside")])
    expect("patch: A and B by version", (r["a"]["version"], r["b"]["version"], r["b"]["made_by"]) == ("v1", "v2", "patch") and r["timeline"]["same"])

# the same patch, but a frame beside the span (in the GOP drawn again) changed too
r = audit("v1", "v3", *SPAN)
if r:
    expect("beside: a frame drawn again with the GOP that changed is a difference", r["picture"]["verdict"] == "differs"
           and any(g["where"] == "beside" and g["kind"] == "changed" and g["frames"][0] <= 49 <= g["frames"][1] for g in r["picture"]["regions"]))

# the packets alone: nothing decoded, so the GOP drawn again is not told
r = audit("v1", "v2", *SPAN, "--level", "packets")
if r:
    pic = r["picture"]
    expect("packets: unverified, asked not checked", pic["verdict"] == "unverified" and pic["asked"]["changed"] is None and kinds(pic) == {"unchecked"})
    expect("packets: the same packets after a changed GOP are said to be so",
           any("after frames that changed" in u["why"] for u in pic["unverified"]) and all(c["how"] == "packets" for c in pic["checked"]))

# a copy: what was asked came back the same
r = audit("v1", "cuts/copy.mp4", *SPAN)
if r:
    expect("copy: picture and sound unchanged, exact; the span asked came back the same",
           (r["picture"]["verdict"], r["picture"]["exact"], r["picture"]["asked"]["changed"], r["sound"]["verdict"], r["sound"]["exact"])
           == ("unchanged", True, False, "unchanged", True) and r["b"]["version"] is None and r["picture"]["redrawn"] is None)

# sound changed in the span, the picture to change there: the sound is outside what was asked; asked to change sound, it is not
for change, verdict in (("picture", "differs"), ("sound", "unchanged")):
    r = audit("v1", "cuts/sound_in_span.mp4", *SPAN, "--change", change)
    if r:
        snd = r["sound"]
        changed = [g for g in snd["regions"] if g["kind"] == "changed"]
        expect(f"sound in span (--change {change}): {verdict}", snd["verdict"] == verdict and r["picture"]["verdict"] == "unchanged")
        expect(f"sound in span (--change {change}): it changed only near the span, in it", changed and all(1.3 <= g["seconds"][0] and g["seconds"][1] <= 1.75 for g in changed)
               and all(g["in_span"] or g["where"] == "asked" for g in changed))
        expect(f"sound in span (--change {change}): elsewhere the same sound, encoded again", kinds(snd) - {"changed"} <= {"close"})
        if change == "sound":
            expect("sound in span (--change sound): asked changed", snd["asked"]["changed"] is True and r["picture"]["asked"] is None)

r = audit("v1", "cuts/sound_replaced.mp4", *SPAN)
if r:
    expect("sound replaced: differs throughout", r["sound"]["verdict"] == "differs"
           and sum(g["seconds"][1] - g["seconds"][0] for g in r["sound"]["regions"] if g["kind"] == "changed") > 3.5)

r = audit("v1", "cuts/reencoded.mp4")
if r:
    expect("sound encoded again from the same master: unchanged, not exact, close", (r["sound"]["verdict"], r["sound"]["exact"]) == ("unchanged", False)
           and kinds(r["sound"]) == {"close"} and r["asked"]["seconds"] == [])

r = audit("v1", "cuts/moved.mp4")
if r:
    expect("moved: every packet the same, a quarter second later", r["sound"]["verdict"] == "differs" and abs(r["sound"]["moved"] - 0.25) < 0.01
           and r["picture"]["exact"] is True and not r["timeline"]["same"])

r = audit("v1", "cuts/no_sound.mp4")
if r:
    expect("no sound in B: differs, gone", r["sound"]["verdict"] == "differs" and kinds(r["sound"]) == {"gone"} and r["b"]["sound"] is None)

r = audit("v1", "cuts/longer.mp4", *SPAN)
if r:
    expect("two seconds longer: neither track compared second by second",
           (r["picture"]["verdict"], r["sound"]["verdict"]) == ("unverified", "unverified") and "180 frames" in r["picture"]["unverified"][0]["why"]
           and not r["picture"]["regions"] and r["picture"]["asked"] is None)

# a revision: the client's record of a comment and its two copies; the copies map back to their versions by film, size and time
rid = "0123456789abcdef01234567"
media = P / "out" / "review" / "revisions" / "media"
media.mkdir(parents=True, exist_ok=True)
cuts = {}
for side, f in (("before", "out/versions/v1/film.mp4"), ("after", "out/film.mp4")):
    sha = hashlib.sha256((P / f).read_bytes()).hexdigest()
    shutil.copy2(P / f, media / f"{sha}.mp4")
    st = os.stat(media / f"{sha}.mp4")
    cuts[side] = {"file": f"out/review/revisions/media/{sha}.mp4", "source": "out/film.mp4", "sha256": sha, "size": st.st_size,
                  "mtime_ns": str(st.st_mtime_ns), "duration": 4.0, "audio": True}
rec = {"version": 1, "id": rid, "feedback": "out/review/feedback/1-20261213-100000.json", "item": 1, "round": "1", "target": "range:1.4-1.6",
       "label": "片段 0:01.4–0:01.6", "text": "公式晚半秒，声音别动", "suggest": "", "span": [1.4, 1.6], **cuts}
(P / "out" / "review" / "revisions" / f"{rid}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
r = audit("--revision", rid)
if r:
    expect("revision: the copies are v1 and v2, the span and words from the record",
           (r["a"]["version"], r["b"]["version"], r["asked"]["seconds"], r["asked"]["said"], r["revision"]["id"]) == ("v1", "v2", [[1.4, 1.6]], "公式晚半秒，声音别动", rid))
    expect("revision: as v1 against v2", r["picture"]["asked"]["changed"] is True and kinds(r["picture"], "beside") == {"close"} and r["sound"]["exact"] is True)
after = P / cuts["after"]["file"]
os.utime(after, ns=(after.stat().st_atime_ns, after.stat().st_mtime_ns + 10**9))
r = audit("--revision", rid)
if r:
    expect("revision: a copy that is not the bytes the comment was made on tells nothing",
           (r["picture"]["verdict"], r["sound"]["verdict"]) == ("unverified", "unverified") and "after copy" in r["timeline"]["notes"][0])

# failures: their codes and exits
for args, code, err in ((("v8", "v9"), 1, "not_found"), (("v1",), 2, "usage"), (("v1", "v2", "--span", "2-1"), 2, "usage"),
                        (("--revision", "nope"), 2, "usage"), (("--revision", "f" * 24), 1, "not_found"), (("v1", "cuts/none.mp4"), 1, "not_found"),
                        (("v1", "v2", "--level", "all"), 2, "usage"), (("v1", "v2", "--bogus"), 2, "usage")):
    r = audit(*args, code=code)
    if r is not None:
        expect(f"audit {' '.join(args)}: error code {err}", (r.get("error") or {}).get("code") == err)

print("\n".join(bad) if bad else "ok")
sys.exit(1 if bad else 0)
