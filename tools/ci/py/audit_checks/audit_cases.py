"""bin/vh versions audit on the cuts make_cuts.py made: each case's verdicts, regions, the record's explanation, a revision's
copies, and the failures. Prints "ok", or a line for each thing that is not as it should be.

usage: python3 audit_cases.py <project>
"""
import hashlib, json, os, subprocess, sys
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

# Packet equality alone cannot establish sound equality across decoder configurations.
pairs = [("s16le.mov", "s16be.mov")]
if (P / "cuts/opus.mp4").is_file():
    pairs.append(("opus.mp4", "quieter.mp4"))
for a, b in pairs:
    for mode, verdict in (("packets", "unverified"), ("full", "differs")):
        r = audit("cuts/" + a, "cuts/" + b, "--level", mode)
        if r:
            snd = r["sound"]
            expect(f"{a} -> {b}, {mode}: same picture, sound {verdict}: {snd}", r["picture"]["exact"] and
                   snd["verdict"] == verdict and not snd["exact"] and
                   # An Opus encoder can pad the tail with near silence.
                   (any(g["kind"] == "changed" and g["seconds"][0] <= 0.1 and g["seconds"][1] >= 3.9
                        for g in snd["regions"]) if mode == "full" else bool(snd["unverified"])))

# sound changed in the span (AAC), the picture to change there: the sound is outside what was asked. Asked to change sound, the
# span is asked, and what AAC carries past its ends (0.05 s) is beside: changed there is unverified (listen), never asked
for change in ("picture", "sound"):
    r = audit("v1", "cuts/sound_in_span.mp4", *SPAN, "--change", change)
    if r:
        snd = r["sound"]
        changed = [g for g in snd["regions"] if g["kind"] == "changed"]
        near = all(1.3 <= g["seconds"][0] and g["seconds"][1] <= 1.7 for g in changed)
        if change == "picture":
            expect(f"sound in span (--change picture): differs, changed only near the span; inside it in_span ({[(g['seconds'], g['in_span']) for g in changed]})",
                   snd["verdict"] == "differs" and changed and near and all(g["where"] == "outside" for g in changed)
                   and any(g["in_span"] and g["seconds"] == [1.4, 1.6] for g in changed) and not any(g["in_span"] for g in changed if g["seconds"][1] <= 1.4 or g["seconds"][0] >= 1.6))
        else:
            beside = [g for g in changed if g["where"] == "beside"]
            expect(f"sound in span (--change sound): asked changed; beside changed is unverified, with why; nothing changed outside ({snd['verdict']}, {changed})",
                   snd["asked"]["changed"] is True and r["picture"]["asked"] is None and near and all(g["where"] in ("asked", "beside") for g in changed)
                   and all("why" in g and 1.35 <= g["seconds"][0] and g["seconds"][1] <= 1.65 for g in beside)
                   and snd["verdict"] == ("unverified" if beside else "unchanged") and r["picture"]["verdict"] == "unchanged")
            expect("sound in span (--change sound): the asked span is never wider than asked", all(g["seconds"][0] >= 1.4 and g["seconds"][1] <= 1.6 for g in snd["regions"] if g["where"] == "asked"))
        expect(f"sound in span (--change {change}): elsewhere the same sound, encoded again", kinds(snd) - {"changed"} <= {"close"})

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

# B saved as another file (a patch's default): the record still says it was drawn from v1, so what was drawn to the keyframes is beside
r = audit("v1", "v4", *SPAN)
if r:
    expect("saved as another file: the record's windows, beside and close", r["picture"]["redrawn"] == {"how": "patch", "frames": [[40, 49]], "seconds": [[1.333, 1.667]]}
           and kinds(r["picture"], "beside") == {"close"} and kinds(r["picture"], "outside") == set() and r["picture"]["verdict"] == "unchanged")

# sound in PCM, where every sample can be told: channels swapped, 40 ms short, changed before the span sound may change in
r = audit("cuts/lr.mov", "cuts/rl.mov")
if r:
    expect("channels swapped: differs, not exact (each channel compared, not their sum)", (r["sound"]["verdict"], r["sound"]["exact"]) == ("differs", False)
           and kinds(r["sound"]) == {"changed"})
r = audit("cuts/lr.mov", "cuts/lr_short.mov")
if r:
    expect("40 ms short: the end only A has is gone (PCM: no codec's padding to blame)", r["sound"]["verdict"] == "differs"
           and [(g["seconds"], g["kind"], "why" in g) for g in r["sound"]["regions"]] == [([3.96, 4.0], "gone", False)] and not r["timeline"]["same"])
r = audit("cuts/mono.mov", "cuts/mono_before.mov", *SPAN, "--change", "sound")
if r:
    snd = r["sound"]
    expect(f"changed before the span: outside, not asked ({snd['regions']}, {snd['asked']})", snd["verdict"] == "differs" and snd["asked"]["changed"] is False
           and [(g["where"], g["kind"]) for g in snd["regions"]] == [("outside", "changed")] and snd["regions"][0]["seconds"][0] <= 1.31 and snd["regions"][0]["seconds"][1] <= 1.4)

# another sound track: played first, it is the one compared; after, the film's sound is the same but the other is not told
r = audit("v1", "cuts/second_first.mp4")
if r:
    expect("a second sound track played first: compared, differs; the track count said", r["sound"]["verdict"] == "differs" and r["seek"]
           and any("2" in u["why"] and "plays first" in u["why"] for u in r["sound"]["unverified"]) and not r["timeline"]["same"])
r = audit("v1", "cuts/second_after.mp4")
if r:
    expect("a second sound track after the film's: unverified, not exact", (r["sound"]["verdict"], r["sound"]["exact"]) == ("unverified", False)
           and not r["sound"]["regions"])

# the same packets, shown otherwise
if (P / "cuts" / "turned.mp4").is_file():   # made only where this ffmpeg can set a display matrix (audit_checks.sh says when not)
    r = audit("v1", "cuts/turned.mp4")
    if r:
        expect("turned by the display matrix: every frame changed, and why", r["picture"]["verdict"] == "differs"
               and [(g["frames"], g["kind"]) for g in r["picture"]["regions"]] == [([0, 119], "changed")] and "90" in r["picture"]["regions"][0]["why"])
r = audit("v1", "cuts/full_range.mp4")
if r:
    expect("tagged full range: not unchanged, and the colour tags said", r["picture"]["verdict"] != "unchanged"
           and any("color_range" in u["why"] for u in r["picture"]["unverified"]) and not r["timeline"]["same"])

# a variable frame rate: frame 42 is shown at 2.1 s, not 1.4; its seconds are not told from its number
r = audit("cuts/uneven.mp4", "cuts/uneven_42.mp4", "--span", "1.38-1.43")
if r:
    expect("uneven frame times: unverified, nothing asked or placed", r["picture"]["verdict"] == "unverified" and r["picture"]["asked"] is None
           and not r["picture"]["regions"] and "even steps" in r["picture"]["unverified"][0]["why"])


# revisions: a client's record of a comment and its two copies, made as a client makes them (Studio's revisions.publish): each
# copy a new file named by its sha256, with its own size and time, and the path it was copied from
media = P / "out" / "review" / "revisions" / "media"
media.mkdir(parents=True, exist_ok=True)


def publish(rid, sources, extra=None, rid_in_record=None):
    cuts = {}
    for side, f in zip(("before", "after"), sources):
        data = (P / f).read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        blob = media / f"{sha}.mp4"
        if not blob.exists():
            blob.write_bytes(data)
        st = os.stat(blob)
        cuts[side] = dict({"file": f"out/review/revisions/media/{sha}.mp4", "source": f, "sha256": sha, "size": st.st_size,
                           "mtime_ns": str(st.st_mtime_ns), "duration": 4.0, "audio": True}, **((extra or {}).get(side) or {}))
    rec = {"version": 1, "id": rid_in_record or rid, "feedback": "out/review/feedback/1-20261213-100000.json", "item": 1, "round": "1", "target": "range:1.4-1.6",
           "label": "片段 0:01.4–0:01.6", "text": "公式晚半秒，声音别动", "suggest": "", "span": [1.4, 1.6], **cuts}
    (P / "out" / "review" / "revisions" / f"{rid}.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return cuts


rid = "0123456789abcdef01234567"
cuts = publish(rid, ("out/versions/v1/film.mp4", "out/film.mp4"))   # the earlier cut from out/versions, the current film
r = audit("--revision", rid)
if r:
    expect("revision: the copies are v1 and v2 by their bytes, the span and words from the record",
           (r["a"]["version"], r["b"]["version"], r["asked"]["seconds"], r["asked"]["said"], r["revision"]["id"]) == ("v1", "v2", [[1.4, 1.6]], "公式晚半秒，声音别动", rid))
    expect("revision: as v1 against v2, the record's windows", r["picture"]["asked"]["changed"] is True and kinds(r["picture"], "beside") == {"close"}
           and r["sound"]["exact"] is True and r["picture"]["redrawn"] == {"how": "patch", "frames": [[40, 49]], "seconds": [[1.333, 1.667]]})
named = "0123456789abcdef01234568"
publish(named, ("out/versions/v1/film.mp4", "out/film.mp4"), {"before": {"version": "v1", "film": "out/film.mp4"}, "after": {"version": "v2", "film": "out/film.mp4"}})
r = audit("--revision", named)
if r:
    expect("revision naming its versions: v1 and v2", (r["a"]["version"], r["b"]["version"], r["picture"]["redrawn"]["frames"]) == ("v1", "v2", [[40, 49]]))
# A named copy is still playable after the original vanishes, but its size cannot prove its lineage.
source = P / "out/film.mp4"
apart = source.with_name("temporarily-absent.mp4")
source.rename(apart)
try:
    r = audit("--revision", named)
    if r:
        expect("revision naming a missing original: compare copies without inheriting the named version or redraw",
               (r["a"]["version"], r["b"]["version"], r["picture"]["redrawn"], r["sound"]["exact"]) == ("v1", None, None, True))
        if "keeps" in r:
            expect("missing original: unknown keeps", r["keeps"]["known"] is False and r["keeps"]["why"])
finally:
    apart.rename(source)
wrong = "0123456789abcdef01234569"
publish(wrong, ("out/versions/v1/film.mp4", "out/film.mp4"), {"after": {"version": "v3"}})
r = audit("--revision", wrong)
if r:
    expect("revision naming a version whose bytes are not the copy's: not that version", (r["a"]["version"], r["b"]["version"], r["picture"]["redrawn"]) == ("v1", None, None))
r = audit("--revision", "0123456789abcdef0123456a", code=1)   # no such record
publish("0123456789abcdef0123456b", ("out/versions/v1/film.mp4", "out/film.mp4"), rid_in_record=rid)
r = audit("--revision", "0123456789abcdef0123456b", code=2)
if r is not None:
    expect("a revision record that says it is another: invalid", (r.get("error") or {}).get("code") == "invalid")
after = P / cuts["after"]["file"]   # the same size and time, other bytes: its sha256 tells
st = after.stat()
data = bytearray(after.read_bytes())
data[-1] ^= 0xFF
after.write_bytes(bytes(data))
os.utime(after, ns=(st.st_atime_ns, st.st_mtime_ns))
r = audit("--revision", rid)
if r:
    expect("revision: a copy whose bytes are not its sha256's tells nothing",
           (r["picture"]["verdict"], r["sound"]["verdict"]) == ("unverified", "unverified") and "sha256" in r["timeline"]["notes"][0])
os.utime(after, ns=(st.st_atime_ns, st.st_mtime_ns + 10**9))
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
