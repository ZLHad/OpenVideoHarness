"""bin/vh versions audit: what changed between two cuts of a film, track by track, where, and what could not be told.

usage: bin/vh versions audit <project> <A> <B> [--span s-e]… [--change picture|sound|both] [--level packets|full]
                             [--min-psnr 40] [--json]
       bin/vh versions audit <project> --revision <id> [--change picture|sound|both] [--level packets|full] [--json]

<A> and <B> are versions (v3) or video files (from the project's folder, else from here); --revision takes both, the span
and the person's words from out/review/revisions/<id>.json (a client's record of one comment and the two cuts it was
reviewed on): each copy must still be the bytes its sha256 says, and the version it was taken of is the one the record
names, checked by its bytes, else the one whose film is those bytes. Read only: nothing is written.

  --span s-e     the seconds a person asked to change, on A's timeline (a comma list, or the flag again). None: nothing
                 was asked, and every change is outside
  --change       which track may change inside the spans: picture (default), sound or both
  --level        packets: the packets alone, their bytes and times (no decoding: seconds for a long film), and where they
                 differ, unchecked; full (default): where the packets differ, the frames and the sound decoded too
  --min-psnr 40  a decoded frame within this many dB of A's is close (a small difference by PSNR); below, changed

The evidence, cheapest first, for each track:
  1. the timeline: the frames, their times (evenly spaced from 0: other times are not mapped to seconds), their size, and
     how a player shows them (turned or mirrored, the pixels' aspect: other than A's, every frame looks changed; other
     colour tags, unverified); the sound tracks (how many, the one played first), the rate and channels of the one
     compared, its start and length. When they do not line up the track is not compared second by second (unverified, and
     why), but for sound whose every packet is the same bytes, all moved by one amount (moved: that many seconds), and
     sound that ends at most 0.05 s apart: the part only one has is gone or added (unverified with a lossy codec, whose
     padding it may be)
  2. the packets (ffprobe): the frames of a GOP whose packets and times are all the same, after a GOP that is too, are
     the same frames; a sound packet that is the same, after one that is too, is the same samples at the same time
  3. decoding where the packets differ: each frame's PSNR against A's (∞: the same pixels; ≥ --min-psnr: close; else
     changed); the sound at its own rate, channel by channel, laid on its timestamps from 0, in hundredths of a second
     judged a tenth at a time (silent B − A in every channel: the same samples; 15 dB or more below A in every channel:
     close; else changed). A lossy codec carries a change of sound 0.05 s past where it was made: around a span the sound
     may change in, a part that is not wholly inside the span is beside it, and changed there is unverified (the codec's
     reach, or a change: listen), never asked
  4. the record (out/versions/versions.json) explains and never proves: when B was patched from A, saved over it or as
     another file, the frames drawn again only to reach the keyframes are "beside"; when a render made B, the whole film
     was drawn again
Each frame (part of the sound) is asked (wholly inside a span, on a track allowed to change), beside, or outside (the rest;
in_span when inside a span on a track that was to stay). A track's verdict reads what is not asked: differs (a part
changed, the sound moved, a track came or went, the picture is shown otherwise), unverified (none of that, but a part was
not checked or cannot be told), unchanged (exact: the same bytes or samples throughout; else close in parts: a small
difference by these measures, which say nothing of what an eye or an ear makes of it). asked.changed: whether anything
changed where asked (false: it came back the same; null: not checked).
Each open keep (bin/vh versions keep) of the film B is a cut of is held against B: its version's track over its span, held
(the same bytes or samples), held_close (a small difference: look or listen), broken (changed, and where) or unverified
(and why), whatever was asked. The film is all the versions B's (else A's) ties to by from, either way, and by a path they
share: a patch saved as another file is still a cut of the film; a film rendered on its own is another. When neither cut is
a version nor at a film's path (or a review copy's version cannot be told), which keeps hold cannot be told: keeps.known
is false.
--json: docs/project-format.md (版本) has every field. Exit: 0 audited, whatever it found · 1 a version or file that is not
there, ffmpeg failed · 2 usage, no project, an unreadable record.
"""
import hashlib, json, math, re, subprocess, sys, tempfile
from fractions import Fraction
from pathlib import Path

import jsonerr   # noqa: E402

WINDOW = Fraction(1, 10)   # seconds of sound judged together, unless a span's end cuts them
PARTS = 100                # a second of sound is decoded in this many parts (a span's end cuts at most one in two)
CLOSE_DB = 15.0            # B − A at least this far below A, in every channel: close
QUIET = -60.0              # dBFS: A and B both this quiet is silence on both sides
SLACK = Fraction(1, 20)    # seconds two sound tracks may start or end apart and still share a timeline (an AAC frame or two)
REACH = Fraction(1, 20)    # seconds past where a change of sound was made a lossy codec carries it (a frame and its overlap)
LOSSLESS = {"flac", "alac", "wavpack", "tta", "mlp", "truehd", "ape", "tak"}   # and every pcm_*
MERGE = 60                 # frames: runs to decode closer than this are decoded in one pass


class Usage(Exception):
    """A usage error: exit 2."""


# ---- reading the files ----

def run(args, what, cwd=None):
    r = subprocess.run(args, capture_output=True, text=True, cwd=cwd, stdin=subprocess.DEVNULL)
    if r.returncode:
        raise RuntimeError(f"{what}: {(r.stderr or '').strip()[-300:] or f'exit {r.returncode}'}")
    return r.stdout


def frac(s):
    try:
        n, _, d = str(s).partition("/")
        f = Fraction(int(n), int(d or 1))
        return f if f > 0 else None
    except (ValueError, ZeroDivisionError):
        return None


def probe(path):
    """The video track, the sound tracks and the one a player plays first (the default one, else the first), the length."""
    j = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-show_data_hash", "sha256", "-of", "json", str(path)], f"ffprobe {path.name}") or "{}")
    streams = j.get("streams") or []
    v = next((s for s in streams if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic")), None)
    audios = [s for s in streams if s.get("codec_type") == "audio"]
    a = next((s for s in audios if (s.get("disposition") or {}).get("default")), audios[0] if audios else None)
    try:
        dur = float((j.get("format") or {}).get("duration"))
    except (TypeError, ValueError):
        dur = None
    return {"video": v, "audio": a, "audios": audios, "duration": dur}


ANNEXB = {"h264": "h264_mp4toannexb", "hevc": "hevc_mp4toannexb"}


def same_decoder(a, b):
    """Equal payloads need the same interpretation, e.g. PCM byte order or Opus output gain."""
    if not a.get("codec_name") or a["codec_name"] != b.get("codec_name"):
        return False
    if a["codec_name"] in ANNEXB:   # the parameter sets are already in the packet comparison
        return True
    if any(s.get("extradata_size") and not s.get("extradata_hash") for s in (a, b)):
        return False
    return a.get("extradata_hash") == b.get("extradata_hash")


def packets(path, streams):
    """Each stream's packets as stored, by stream index: t (pts) and dur in seconds (Fractions), key, discard, h (md5 of the
    bytes; H.264 and HEVC as Annex B with their parameter sets in band, so a film joined from pieces that carry them in
    their keyframes hashes as the film they were cut from)."""
    streams = [s for s in streams if s]
    if not streams:
        return {}
    tb = {s["index"]: frac(s.get("time_base")) for s in streams}
    if None in tb.values():
        raise RuntimeError(f"{path.name}: a stream without a time base")
    meta = {s["index"]: [] for s in streams}
    out = run(["ffprobe", "-v", "error", "-show_entries", "packet=stream_index,pts,duration,flags", "-of", "compact=p=0", str(path)],
              f"ffprobe {path.name} (packets)")
    for line in out.splitlines():
        kv = dict(x.split("=", 1) for x in line.split("|") if "=" in x)
        si = int(kv["stream_index"]) if (kv.get("stream_index") or "").isdigit() else -1
        if si in meta:
            num = lambda k: int(kv[k]) if re.fullmatch(r"-?\d+", kv.get(k) or "") else None   # noqa: E731
            meta[si].append((num("pts"), num("duration") or 0, kv.get("flags") or ""))
    args = ["ffmpeg", "-v", "error", "-nostdin", "-i", str(path)]
    for s in streams:
        args += ["-map", f"0:{s['index']}"]
    args += ["-c", "copy"]
    for o, s in enumerate(streams):
        if s.get("codec_name") in ANNEXB:
            args += [f"-bsf:{o}", ANNEXB[s["codec_name"]]]
    hashes = {o: [] for o in range(len(streams))}
    for line in run(args + ["-f", "framemd5", "-"], f"hashing the packets of {path.name}").splitlines():
        parts = [x.strip() for x in line.split(",")]
        if line.startswith("#") or len(parts) < 6 or not parts[0].isdigit() or int(parts[0]) not in hashes:
            continue
        # Keep the payload separate: a stream shifted as a whole can lose an AAC skip-samples marker.
        hashes[int(parts[0])].append((parts[5], tuple(parts[6:])))
    res = {}
    for o, s in enumerate(streams):
        m, h, t = meta[s["index"]], hashes[o], tb[s["index"]]
        if len(m) != len(h):
            raise RuntimeError(f"{path.name}: stream {s['index']} has {len(m)} packets, {len(h)} hashed")
        res[s["index"]] = [{"t": None if pts is None else pts * t, "dur": dur * t, "key": fl[:1] == "K", "discard": fl[1:2] == "D", "h": hh, "side": side}
                           for (pts, dur, fl), (hh, side) in zip(m, h)]
    return res


def sha256_of(p, cache):
    p = Path(p).resolve()
    if p not in cache:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for block in iter(lambda: f.read(4 << 20), b""):
                h.update(block)
        cache[p] = h.hexdigest()
    return cache[p]


def secs(x):
    return round(float(x), 3)


def F(x):
    return Fraction(x).limit_denominator(10**6)


def runs(flags):
    """[(first, last, value)]: the runs of equal values in a list, None skipped; first and last are indices."""
    out, cur = [], None
    for i, v in enumerate(flags):
        if v is not None and cur and cur[2] == v and cur[1] == i - 1:
            cur[1] = i
        elif v is not None:
            cur = [i, i, v]
            out.append(cur)
        else:
            cur = None
    return [tuple(x) for x in out]


# ---- the record: what it says B is, against A ----

def chain(record, a_id, b_id):
    """How B came from A by the versions record, from B back along each version's from to A, whatever file each was saved
    as (a patch saved as another file is drawn from the one it read): {"how": "patch", "drawn", "asked"} (frames, both
    ends in), {"how": "render"}, or None when the record cannot say (no way back to A, a found film)."""
    if not record or not a_id or not b_id or a_id == b_id:
        return None
    by = {e.get("id"): e for e in record.get("versions") or [] if isinstance(e, dict)}
    e = by.get(b_id)
    if a_id not in by or not e:
        return None
    drawn, asked, seen = [], [], set()
    while e and e.get("id") != a_id and e.get("id") not in seen:
        seen.add(e.get("id"))
        ch = e.get("changed") or {}
        if e.get("made_by") == "mux" and ch.get("picture") == "same":   # the picture of the version it follows, packet for packet
            e = by.get(e.get("from")) if isinstance(e.get("from"), str) else None
            continue
        if e.get("made_by") == "render" or ch.get("whole"):
            return {"how": "render"}
        if e.get("made_by") != "patch" or not isinstance(ch.get("drawn"), list):
            return None
        drawn += [s for s in ch["drawn"] if isinstance(s, list) and len(s) == 2]
        asked += [s for s in ch.get("frames") or [] if isinstance(s, list) and len(s) == 2]
        e = by.get(e.get("from")) if isinstance(e.get("from"), str) else None
    return {"how": "patch", "drawn": drawn, "asked": asked} if drawn and e and e.get("id") == a_id else None


def inside(ranges, k):
    return any(a <= k <= b for a, b in ranges)


# ---- picture ----

def psnr_run(fa, va, fb, vb, t0, n, tmp):
    """PSNR of n frames from the frame shown at t0 (seconds of each file's own timestamps) on: [dB or inf] in order."""
    log = Path(tmp) / "psnr.log"
    log.unlink(missing_ok=True)
    seek = (lambda: []) if t0 <= 0 else (lambda: ["-seek_timestamp", "1", "-ss", f"{t0:.6f}"])
    g = f"[0:{va['index']}]setpts=PTS-STARTPTS[a];[1:{vb['index']}]setpts=PTS-STARTPTS[b];[a][b]psnr=stats_file=psnr.log"
    run(["ffmpeg", "-v", "error", "-nostdin", *seek(), "-i", str(fa), *seek(), "-i", str(fb), "-lavfi", g, "-frames:v", str(n), "-f", "null", "-"],
        "decoding frames to compare", cwd=tmp)
    out = []
    for line in log.read_text(encoding="utf-8", errors="replace").splitlines() if log.is_file() else []:
        m = re.search(r"psnr_avg:(inf|[\d.]+)", line)
        if m:
            out.append(math.inf if m[1] == "inf" else float(m[1]))
    return out[:n]


def shown(v):
    """How a player shows the frames past their pixels: (degrees turned, mirrored, the pixels' aspect), and the colour tags."""
    turn, flip = 0, False
    for sd in v.get("side_data_list") or []:
        if sd.get("side_data_type") != "Display Matrix":
            continue
        rows = re.findall(r"^\s*[0-9a-fA-F]+:\s+(-?\d+)\s+(-?\d+)\s+(-?\d+)", sd.get("displaymatrix") or "", re.M)
        if len(rows) >= 2:
            (a, b, _), (c, d, _) = [[int(x) for x in r] for r in rows[:2]]
            flip = a * d - b * c < 0
        try:
            turn = round(float(sd.get("rotation") or 0)) % 360
        except (TypeError, ValueError):
            turn = 0
    sar = v.get("sample_aspect_ratio")
    look = (0 if flip else turn, flip, None if sar in (None, "", "N/A", "0:1", "1:1") else sar, turn if flip else 0)
    colour = {k: v[k] for k in ("color_range", "color_space", "color_transfer", "color_primaries") if v.get(k) not in (None, "", "unknown", "unspecified", "reserved")}
    return look, colour


def told(look):
    turn, flip, sar, _ = look
    bits = (["mirrored by its display matrix"] if flip else [f"turned {turn}°"] if turn else []) + ([f"with pixels {sar} wide to high"] if sar else [])
    return ", ".join(bits) or "as its pixels are"


def evenly(P, fps):
    """None when the frames are shown from 0 at even steps of 1/fps (each within a quarter frame); else what is not so."""
    ts = sorted(p["t"] for p in P)
    if not ts:
        return None
    if abs(ts[0]) > Fraction(1, 2) / fps:
        return f"its first frame is shown at {float(ts[0]):.3f} s, not 0"
    for i, t in enumerate(ts):
        if abs(t - ts[0] - Fraction(i) / fps) > Fraction(1, 4) / fps:
            return (f"its frames are not shown at even steps of {float(1 / fps):.4f} s (frame {i} at {float(t):.3f} s): a variable "
                    "frame rate, whose seconds the frame numbers cannot tell")
    return None


def meets(only, t0, t1):
    """Does the time t0–t1 meet one of only's spans (None: everything)?"""
    return only is None or any(F(s) < t1 and t0 < F(e) for s, e in only)


def picture(fa, pa, fb, pb, PA, PB, spans, allow, story, level, min_psnr, tmp, only=None):
    """→ (the track's verdict and the rest, the number of frames, what does not line up). only: the spans (seconds) to
    compare, the rest left out (a keep's span); None, the whole film."""
    va, vb = pa["video"], pb["video"]
    res = {"verdict": None, "exact": False, "asked": None, "redrawn": None, "regions": [], "checked": [], "unverified": []}
    if va is None or vb is None:
        d = (pa if va else pb)["duration"] or 0
        res.update(verdict="differs", regions=[{"seconds": [0, secs(d)], "frames": None, "where": "outside", "kind": "gone" if va else "added", "in_span": False}])
        return res, 0, [f"{'B' if va else 'A'} has no picture"]
    fps = frac(va.get("avg_frame_rate")) or frac(va.get("r_frame_rate"))
    fps_b = frac(vb.get("avg_frame_rate")) or frac(vb.get("r_frame_rate"))
    n = len(PA)
    notes = []
    if (va.get("width"), va.get("height")) != (vb.get("width"), vb.get("height")):
        notes.append(f"the picture is {vb.get('width')}×{vb.get('height')} in B, {va.get('width')}×{va.get('height')} in A")
    if fps != fps_b:
        notes.append(f"B runs at {float(fps_b or 0):g} frames a second, A at {float(fps or 0):g}")
    if len(PB) != n:
        notes.append(f"B has {len(PB)} frames, A {n} ({'longer' if len(PB) > n else 'shorter'} by {abs(len(PB) - n) / float(fps or 1):.3f} s)")
    if any(p["t"] is None for p in PA + PB):
        notes.append("some frames carry no time")
    if not notes and fps:
        wa, wb = evenly(PA, fps), evenly(PB, fps)
        notes += [f"A and B: {wa}"] if wa and wa == wb else [f"{who}: {w}" for who, w in (("A", wa), ("B", wb)) if w]
    if not notes and fps:
        ta, tb = sorted(p["t"] for p in PA), sorted(p["t"] for p in PB)
        drift = max((abs(x - y) for x, y in zip(ta, tb)), default=0)
        if drift > Fraction(1, 4) / fps:
            notes.append(f"the frames are shown at other times in B (up to {float(drift):.3f} s apart)")
    if notes or not fps or not n:
        notes = notes or ["no frames"]
        res.update(verdict="unverified", unverified=[{"seconds": [0, secs(max(pa["duration"] or 0, pb["duration"] or 0))], "why": "; ".join(notes)}])
        return res, n, notes
    (look_a, col_a), (look_b, col_b) = shown(va), shown(vb)
    end = secs(Fraction(n) / fps)
    if look_a != look_b:   # every frame shown otherwise: a change of the whole picture, whatever its pixels
        why = f"B is shown {told(look_b)}, A {told(look_a)}"
        res.update(verdict="differs", regions=[{"seconds": [0, end], "frames": [0, n - 1], "where": "outside", "kind": "changed", "in_span": False, "why": why}])
        return res, n, [why]
    rank = {p["t"]: i for i, p in enumerate(sorted(PA, key=lambda p: p["t"]))}
    rank_b = {p["t"]: i for i, p in enumerate(sorted(PB, key=lambda p: p["t"]))}

    def gops(P, rk):   # as stored: (the frames shown, what is stored)
        out = []
        for p in P:
            if p["key"] or not out:
                out.append([set(), []])
            out[-1][0].add(rk[p["t"]])
            out[-1][1].append((rk[p["t"]], p["dur"], p["h"], p["key"]))
        return [(frozenset(f), tuple(s)) for f, s in out]

    GA, GB = gops(PA, rank), {f: s for f, s in gops(PB, rank_b)}
    compatible = same_decoder(va, vb)
    same = [compatible and GB.get(f) == s for f, s in GA]
    proven = [False] * n   # by packets: a GOP the same, after one the same (an open GOP's first frames lean on the one before)
    after = [False] * n    # the same packets, after a GOP that is not: not proven by packets alone
    for g, (f, _) in enumerate(GA):
        for k in f:
            proven[k] = same[g] and (g == 0 or same[g - 1])
            after[k] = same[g] and not proven[k]

    sp = [(F(s), F(e)) for s, e in spans]

    def in_span(k):   # the frame's time inside a span (frames are evenly spaced from 0: checked above)
        t = Fraction(k) / fps
        return any(s <= t < e for s, e in sp)

    drawn = [tuple(x) for x in (story or {}).get("drawn") or []]
    patched = [tuple(x) for x in (story or {}).get("asked") or []]

    def where(k):
        if in_span(k):
            return ("asked", False) if "picture" in allow else ("outside", True)
        if drawn and inside(drawn, k) and not inside(patched, k):
            return ("beside", False)
        return ("outside", False)

    kind, db = [None] * n, [None] * n
    for k in range(n):
        if proven[k] or not meets(only, Fraction(k) / fps, Fraction(k + 1) / fps):
            kind[k] = "same" if proven[k] else "out"
    todo = [k for k in range(n) if kind[k] is None]
    decoded = [False] * n
    if todo and level == "full":
        passes, cur = [], None
        for k in todo:
            if cur and k - cur[1] <= MERGE:
                cur[1] = k
            else:
                cur = [k, k]
                passes.append(cur)
        times = sorted(p["t"] for p in PA)
        for a, b in passes:
            got = psnr_run(fa, va, fb, vb, float(times[a] - Fraction(1, 2) / fps), b - a + 1, tmp)
            for i, v in enumerate(got):
                k = a + i
                if kind[k] is not None:   # proven, or left out
                    continue
                decoded[k] = True
                db[k] = v
                kind[k] = "same" if v == math.inf else "close" if v >= min_psnr else "changed"
    for k in todo:
        if kind[k] is None:
            kind[k] = "unchecked"
    # regions: the frames that are not the same, by kind and where
    marks = [None if kind[k] in ("same", "out") else (kind[k],) + where(k) for k in range(n)]
    for a, b, (kd, wh, sp_) in runs(marks):
        r = {"seconds": [secs(Fraction(a) / fps), secs(Fraction(b + 1) / fps)], "frames": [a, b], "where": wh, "kind": kd, "in_span": sp_}
        vals = [db[k] for k in range(a, b + 1) if db[k] is not None]
        if vals:
            r["psnr"] = "inf" if min(vals) == math.inf else round(min(vals), 2)
        res["regions"].append(r)
    how = [None if kind[k] == "out" else "packets" if proven[k] else "decoded" if decoded[k] else None for k in range(n)]
    res["checked"] = [{"seconds": [secs(Fraction(a) / fps), secs(Fraction(b + 1) / fps)], "frames": [a, b], "how": h} for a, b, h in runs(how)]
    whys = {"differ": "the packets differ here; not decoded (--level packets)",
            "after": "the same packets, after frames that changed (they may lean on them); not decoded (--level packets)",
            "failed": "these frames could not be decoded to compare"}
    res["unverified"] = [{"seconds": [secs(Fraction(a) / fps), secs(Fraction(b + 1) / fps)], "why": whys[w]}
                         for a, b, w in runs([None if kind[k] != "unchecked" else "failed" if level == "full" else "after" if after[k] else "differ"
                                              for k in range(n)])]
    if col_a != col_b:   # the same pixels may be shown in other colours: which, the pixels cannot say
        why = (f"B's colour tags ({', '.join(f'{k} {v}' for k, v in sorted(col_b.items())) or 'none'}) are not A's "
               f"({', '.join(f'{k} {v}' for k, v in sorted(col_a.items())) or 'none'}): how its colours are shown cannot be told from the pixels")
        res["unverified"].append({"seconds": [0, end], "why": why})
        notes.append(why)
    out = [r for r in res["regions"] if r["where"] != "asked"]
    res["verdict"] = ("differs" if any(r["kind"] == "changed" for r in out) else
                      "unverified" if any(r["kind"] == "unchecked" for r in out) or col_a != col_b else "unchanged")
    res["exact"] = res["verdict"] == "unchanged" and not out
    if spans and "picture" in allow:
        ks = [k for k in range(n) if where(k)[0] == "asked"]
        res["asked"] = {"changed": True if any(kind[k] == "changed" for k in ks) else None if any(kind[k] == "unchecked" for k in ks) or not ks else False,
                        "redrawn": any(not proven[k] for k in ks), "seconds": [[secs(s), secs(e)] for s, e in spans]}
    if story and story.get("how") == "patch":
        res["redrawn"] = {"how": "patch", "frames": [list(x) for x in drawn], "seconds": [[secs(Fraction(a) / fps), secs(Fraction(b + 1) / fps)] for a, b in drawn]}
    elif story and story.get("how") == "render":
        res["redrawn"] = {"how": "render", "frames": [[0, n - 1]], "seconds": [[0, end]]}
    return res, n, notes


# ---- sound ----

def lossy(s):
    c = (s or {}).get("codec_name") or ""
    return not (c.startswith("pcm_") or c in LOSSLESS)


def form(s):
    """(rate, channels, layout or None) of a sound track."""
    rate = int(s["sample_rate"]) if str(s.get("sample_rate") or "").isdigit() else None
    return rate, s.get("channels") if isinstance(s.get("channels"), int) else None, s.get("channel_layout") or None


def told_form(s):
    rate, ch, lay = form(s)
    return f"{s.get('codec_name')} at {rate} Hz, {ch} channel{'s' if ch != 1 else ''}" + (f" ({lay})" if lay else "")


def levels(fa, aa, fb, ab, n, tmp):
    """Every part of n samples, from 0: (each channel's level in dBFS, -inf when silent; the part's samples) of A, of B, and
    of B − A, both decoded at their own rate and channels (the same) and laid on their timestamps (aresample's async fills
    a late start with silence, so a part is the same seconds in both)."""
    ch = form(aa)[1]
    pre = lambda s: f"aresample=async=1:first_pts=0,aformat=sample_fmts=flt:channel_layouts={form(s)[2] or f'{ch}c'}"   # noqa: E731 (amerge needs both pinned)
    st = (f"asetnsamples=n={n}:p=0,astats=metadata=1:reset=1:measure_overall=Number_of_samples:measure_perchannel=RMS_level,"
          "ametadata=mode=print:file=")
    pan = f"pan={ch}c|" + "|".join(f"c{i}=c{i}-c{ch + i}" for i in range(ch))
    g = (f"[0:{aa['index']}]{pre(aa)},asplit=2[a1][a2];[1:{ab['index']}]{pre(ab)},asplit=2[b1][b2];"
         f"[a1][b1]amerge=inputs=2,{pan},{st}r.txt[r];[a2]{st}a.txt[x];[b2]{st}b.txt[y]")
    for f in ("r.txt", "a.txt", "b.txt"):
        (Path(tmp) / f).unlink(missing_ok=True)
    run(["ffmpeg", "-v", "error", "-nostdin", "-i", str(fa), "-i", str(fb), "-filter_complex", g,
         "-map", "[r]", "-f", "null", "-", "-map", "[x]", "-f", "null", "-", "-map", "[y]", "-f", "null", "-"], "decoding the sound to compare", cwd=tmp)

    def read(name):
        p, out = Path(tmp) / name, []
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines() if p.is_file() else []:
            if line.startswith("frame:"):
                out.append(([], 0))
            elif out:
                m = re.match(r"lavfi\.astats\.(\d+|Overall)\.(RMS_level|Number_of_samples)=(\S+)", line)
                if not m:
                    continue
                try:
                    v = float(m[3])
                except ValueError:
                    v = -math.inf
                if m[2] == "Number_of_samples":
                    out[-1] = (out[-1][0], int(v) if v == v and v > -math.inf else 0)
                else:
                    out[-1][0].append(-math.inf if v != v else v)
        return out
    return read("a.txt"), read("b.txt"), read("r.txt")


def power(ls):
    """The level of parts together (equal weight), from their levels in dB."""
    p = sum(10 ** (x / 10) for x in ls if x > -math.inf) / max(1, len(ls))
    return 10 * math.log10(p) if p > 0 else -math.inf


def sound(fa, pa, fb, pb, PA, PB, spans, allow, level, tmp, only=None):
    """→ (the track's verdict and the rest, or None with no sound in either; what does not line up). only: as picture's."""
    aa, ab = pa["audio"], pb["audio"]
    if aa is None and ab is None:
        return None, []
    res = {"verdict": None, "exact": False, "moved": None, "asked": None, "redrawn": None, "regions": [], "checked": [], "unverified": []}
    if aa is None or ab is None:
        d = (pb if ab else pa)["duration"] or 0
        res.update(verdict="differs", regions=[{"seconds": [0, secs(d)], "where": "outside", "kind": "added" if ab else "gone", "in_span": False}])
        return res, [f"{'A' if ab else 'B'} has no sound"]
    notes, extra = [], []   # what does not line up; unverified past what is compared
    na, nb = len(pa["audios"]), len(pb["audios"])
    if na > 1 or nb > 1:   # one track is compared: the one a player plays first
        nth = lambda p: p["audios"].index(p["audio"]) + 1   # noqa: E731
        why = (f"A has {na} sound track{'s' if na != 1 else ''} and B {nb}: only the one each plays first is compared "
               f"(A's track {nth(pa)}, B's track {nth(pb)}); {'the others are' if na + nb > 3 else 'the other is'} not")
        extra.append(why)
        notes.append(why)
    end = lambda P: max(p["t"] + p["dur"] for p in P)   # noqa: E731
    whole = lambda P: [secs(max(Fraction(0), min(p["t"] for p in P))), secs(end(P))]   # noqa: E731
    if not PA or not PB or any(p["t"] is None for p in PA + PB):
        why = "the sound has no packets with times to compare"
        res.update(verdict="unverified", unverified=[{"seconds": [0, secs(pa["duration"] or 0)], "why": why}])
        return res, notes + [why]
    (ra, ca, la), (rb, cb, lb) = form(aa), form(ab)
    if not ra or not ca or (ra, ca) != (rb, cb) or (la and lb and la != lb):
        why = f"B's sound is {told_form(ab)}, A's {told_form(aa)}: not compared sample by sample"
        res.update(verdict="unverified", unverified=[{"seconds": [0, secs(max(end(PA), end(PB)))], "why": why}])
        return res, notes + [why]

    def close_out(verdict):   # unverified past what was compared (another sound track) leaves no track unchanged
        res["unverified"] += [{"seconds": whole(PB), "why": w} for w in extra]
        if extra and verdict == "unchanged":
            return "unverified"
        return verdict

    sp = [(F(s), F(e)) for s, e in spans]
    # the same bytes all moved by one amount: exact, whatever the timeline
    compatible = same_decoder(aa, ab)
    def packet(p):
        return p["h"], p["dur"], p["discard"], p["side"]

    if compatible and len(PA) == len(PB) and all((p["h"], p["dur"]) == (q["h"], q["dur"]) for p, q in zip(PA, PB)):
        shift = {q["t"] - p["t"] for p, q in zip(PA, PB)}
        if len(shift) == 1 and (0 not in shift or all(packet(p) == packet(q) for p, q in zip(PA, PB))):
            d = shift.pop()
            res["checked"] = [{"seconds": whole(PA), "how": "packets"}]
            if d == 0:
                res.update(verdict=close_out("unchanged"), exact=not extra)
            else:
                res.update(verdict=close_out("differs"), moved=round(float(d), 6),
                           regions=[{"seconds": whole(PB), "where": "outside", "kind": "moved", "in_span": False}])
                notes.append(f"the sound is {abs(float(d)):.3f} s {'later' if d > 0 else 'earlier'} in B, every packet the same")
            if spans and "sound" in allow:
                res["asked"] = {"changed": d != 0, "redrawn": False, "seconds": [[secs(s), secs(e)] for s, e in spans]}
            return res, notes
    start = lambda P: min((p["t"] for p in P if not p["discard"]), default=min(p["t"] for p in P))   # noqa: E731
    sa, sb, ea, eb = start(PA), start(PB), end(PA), end(PB)
    shape = []
    if abs(sb - sa) > SLACK:
        shape.append(f"B's sound starts at {float(sb):.3f} s, A's at {float(sa):.3f} s")
    if abs((eb - sb) - (ea - sa)) > SLACK:
        shape.append(f"B's sound is {float(eb - sb):.3f} s long, A's {float(ea - sa):.3f} s")
    if shape:
        res.update(verdict="unverified", unverified=[{"seconds": [secs(max(Fraction(0), min(sa, sb))), secs(max(ea, eb))], "why": "; ".join(shape)}]
                   + [{"seconds": whole(PB), "why": w} for w in extra])
        return res, notes + shape
    reach = REACH if lossy(aa) or lossy(ab) else Fraction(0)
    # packets: one that is the same as B's at that time, after one that is too, is the same samples there
    at_b = {q["t"]: packet(q) for q in PB} if compatible else {}
    ok = [at_b.get(p["t"]) == packet(p) for p in PA]
    merged = []
    for a, b in sorted((p["t"], p["t"] + p["dur"]) for i, p in enumerate(PA) if ok[i] and (i == 0 or ok[i - 1])):
        if merged and a <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])

    def covered(a, b):
        return any(x <= a and b <= y for x, y in merged)

    n = max(1, ra // PARTS)
    w = Fraction(n, ra)
    decode = level == "full"
    la_ = lb_ = lr = None
    if decode:
        la_, lb_, lr = levels(fa, aa, fb, ab, n, tmp)
        len_a, len_b = (Fraction(sum(c for _, c in L), ra) for L in (la_, lb_))
    else:
        len_a, len_b = ea, eb
    common = min(len_a, len_b)

    def where(a, b):   # a part wholly inside a span on a track that may change is asked; one in the codec's reach, beside
        if "sound" in allow:
            if any(s <= a and b <= e for s, e in sp):
                return ("asked", False)
            if any(a < e + reach and s - reach < b for s, e in sp):
                return ("beside", False)
            return ("outside", False)
        return ("outside", any(a < e and s < b for s, e in sp))

    segs = []   # parts gathered: [start, end, where, in_span, the window, [parts]]
    for k in range(math.ceil(common / w) if common > 0 else 0):
        a, b = k * w, min((k + 1) * w, common)
        wh, ins = where(a, b)
        win = math.floor(a / WINDOW)
        if segs and segs[-1][2:5] == [wh, ins, win]:
            segs[-1][1] = b
            segs[-1][5].append(k)
        else:
            segs.append([a, b, wh, ins, win, [k]])
    kind, snr, how = [None] * len(segs), [None] * len(segs), [None] * len(segs)
    for i, (a, b, *_, ks) in enumerate(segs):
        if not meets(only, a, b):
            kind[i] = "out"
        elif covered(a, b):
            kind[i], how[i] = "same", "packets"
        elif not decode or any(k >= len(L) or len(L[k][0]) < ca for k in ks for L in (lr, la_, lb_)):
            kind[i] = "unchecked"
        else:
            how[i] = "decoded"
            if all(x == -math.inf for k in ks for x in lr[k][0]):
                kind[i] = "same"
                continue
            worst = None
            for c in range(ca):
                A, B, R = (power([L[k][0][c] if c < len(L[k][0]) else -math.inf for k in ks]) for L in (la_, lb_, lr))
                if R == -math.inf or (A <= QUIET and B <= QUIET):
                    continue
                gap = A - R
                worst = gap if worst is None or gap < worst else worst
            if worst is None:   # what differs is silence on both sides
                kind[i] = "close"
            else:
                kind[i] = "close" if worst >= CLOSE_DB else "changed"
                snr[i] = round(worst, 1) if worst > -math.inf else None
    marks = [None if kind[i] in ("same", "out") else (kind[i], segs[i][2], segs[i][3]) for i in range(len(segs))]
    reach_why = (f"within {float(reach):.2f} s of a span the sound may change in: the codec carries a change that far, or it was "
                 "changed here; listen") if reach else "a part the span's end cuts in two: listen"
    for x, y, (kd, wh, ins) in runs(marks):
        r = {"seconds": [secs(segs[x][0]), secs(segs[y][1])], "where": wh, "kind": kd, "in_span": ins}
        vals = [snr[i] for i in range(x, y + 1) if snr[i] is not None]
        if vals:
            r["snr"] = min(vals)
        if wh == "beside" and kd == "changed":
            r["why"] = reach_why
            res["unverified"].append({"seconds": r["seconds"], "why": reach_why})
        res["regions"].append(r)
    if len_a != len_b and abs(len_a - len_b) >= Fraction(1, ra) and meets(only, *sorted((len_a, len_b))):   # the end only one has
        t0, t1 = sorted((len_a, len_b))
        wh, ins = where(t0, t1)
        r = {"seconds": [secs(t0), secs(t1)], "where": wh, "kind": "gone" if len_b < len_a else "added", "in_span": ins}
        if reach:   # a lossy codec pads its last frame: which this is, the samples cannot say
            r["why"] = (f"the sound ends {float(t1 - t0):.3f} s {'earlier' if len_b < len_a else 'later'} in B: the codec's padding, "
                        f"or sound {'cut' if len_b < len_a else 'added'}; listen to the end")
            res["unverified"].append({"seconds": r["seconds"], "why": r["why"]})
        res["regions"].append(r)
        notes.append(f"B's sound ends at {float(len_b):.3f} s, A's at {float(len_a):.3f} s")
    res["checked"] = [{"seconds": [secs(segs[x][0]), secs(segs[y][1])], "how": h} for x, y, h in runs(how)]
    why = "the packets differ here; not decoded (--level packets)" if level == "packets" else "this sound could not be decoded to compare"
    if not compatible and not decode:
        why = "the sound codec or decoder settings differ; not decoded (--level packets)"
    res["unverified"] += [{"seconds": [secs(segs[x][0]), secs(segs[y][1])], "why": why} for x, y, _ in runs([True if kind[i] == "unchecked" else None for i in range(len(segs))])]
    out = [r for r in res["regions"] if r["where"] != "asked"]
    res["verdict"] = close_out("differs" if any(r["kind"] in ("changed", "gone", "added") and "why" not in r for r in out) else
                               "unverified" if any(r["kind"] == "unchecked" or "why" in r for r in out) else "unchanged")
    res["exact"] = res["verdict"] == "unchanged" and not out and not extra
    if spans and "sound" in allow:
        ks = [i for i in range(len(segs)) if segs[i][2] == "asked"]
        res["asked"] = {"changed": True if any(kind[i] == "changed" for i in ks) else None if any(kind[i] == "unchecked" for i in ks) or not ks else False,
                        "redrawn": any(how[i] != "packets" for i in ks), "seconds": [[secs(s), secs(e)] for s, e in spans]}
    return res, notes


# ---- the two cuts ----

def rel(project, p):
    """p from the project, with / as the versions record writes paths (outside it: as it is)."""
    try:
        return Path(p).resolve().relative_to(Path(project).resolve()).as_posix()
    except ValueError:
        return str(p)


def cut(project, arg, listing, broken=None):
    """A version (v3) or a file → (path, version id or None). broken: why the versions record could not be read."""
    by = {v["id"]: v for v in (listing or {}).get("versions") or []}
    if re.fullmatch(r"v\d+", arg):
        if broken:
            raise ValueError(broken)
        if listing is None:
            raise LookupError(f"no version {arg}: the project has no versions record")
        v = by.get(arg)
        if v is None:
            raise LookupError(f"no version {arg} (the record has {', '.join(by) or 'none'})")
        if v.get("state") not in ("current", "kept") or not v.get("file"):
            raise LookupError(f"{arg} is {v.get('state')}: its film is not in the project")
        return Path(project) / v["file"], arg
    import versions as V
    p = Path(arg).expanduser()
    for q in ([p] if p.is_absolute() else [Path(project) / p, Path.cwd() / p]):
        if q.is_file():
            q = q.resolve()
            vid = next((i for i, v in by.items() if v.get("file") and v.get("state") in ("current", "kept") and V.same_place((Path(project) / v["file"]).resolve(), q)), None)
            return q, vid
    raise LookupError(f"{arg}: no such version or file")


def version_of(project, listing, info, cache):
    """The version a review copy was taken of → (id, None), or (None, why not). The record's own version (a client writes
    it from bin/vh versions --json), when its film is the copy's bytes; else the one
    version, found where the copy was taken from (its path now, the film it was, or out/versions/<id>/), whose film is the
    copy's bytes."""
    vs = {v["id"]: v for v in (listing or {}).get("versions") or []}
    here = lambda v: v.get("file") and v.get("state") in ("current", "kept")   # noqa: E731
    sha, named = info.get("sha256"), info.get("version")
    if isinstance(named, str) and named:
        v = vs.get(named)
        if v is None:
            return None, f"the record says it was {named}, which the versions record does not have"
        if isinstance(info.get("film"), str) and info["film"] != v.get("film"):
            return None, f"the record says it was {named} of {info['film']}, but {named} is of {v.get('film')}"
        if here(v):
            return (named, None) if sha256_of(Path(project) / v["file"], cache) == sha else (None, f"{named}'s film ({v['file']}) is not the copy's bytes")
        return None, f"{named} is {v.get('state')}; the original bytes cannot be verified"
    src = str(info.get("source") or "")
    m = re.fullmatch(r"out/versions/(v\d+)/[^/]+", src)
    cands = [v for v in vs.values() if here(v) and v.get("size") == info.get("size") and (src in (v.get("file"), v.get("film")) or (m and v["id"] == m[1]))]
    hits = [v["id"] for v in cands if sha256_of(Path(project) / v["file"], cache) == sha]
    if len(hits) == 1:
        return hits[0], None
    return None, (f"{' and '.join(hits)} are all the copy's bytes" if hits else
                  f"no version of the project, where the copy was taken from ({src or 'a path the record does not give'}), is the copy's bytes")


def revision(project, rid, listing):
    import review_feedback as R
    if not R.ID.fullmatch(rid or ""):
        raise Usage(f"--revision {rid}: a revision's id (24 hex digits, the name of its file in out/review/revisions/)")
    path = Path(project) / R.DIRECTORY / f"{rid}.json"
    if not path.is_file():
        raise LookupError(f"no revision {rid} (out/review/revisions/{rid}.json)")
    j = R.read(path)
    span = j.get("span")
    if j.get("version") != 1 or not (isinstance(span, list) and len(span) == 2 and R.clip_span(*span)):
        raise ValueError(f"out/review/revisions/{rid}.json: not a revision record this Core reads")
    if j.get("id") != rid:
        raise ValueError(f"out/review/revisions/{rid}.json says it is {j.get('id')!r}: not the record asked for")
    sides, problems, cache = [], [], {}
    root = Path(project).resolve()
    for k in ("before", "after"):
        info = j.get(k) or {}
        if not R.available(root, info):
            problems.append(f"the {k} copy ({info.get('file')}) is gone or not the bytes the comment was made on (its size or time)")
            sides.append((None, None, None))
            continue
        p = R.project_path(root, info["file"])
        if sha256_of(p, cache) != info.get("sha256"):
            problems.append(f"the {k} copy ({info.get('file')}) is not the bytes the comment was made on (its sha256 is not the record's)")
            sides.append((None, None, None))
            continue
        vid, why = version_of(project, listing, info, cache)
        sides.append((p, vid, why))
    return j, [tuple(span)], sides, problems


def keep_check(project, k, by, fb, pb, kb, cache, level, min_psnr, tmp):
    """Does B hold keep k (tools/keeps.py)? Its version's track over its span, against B's: held, held_close (a small
    difference: look or listen), broken or unverified, the regions that are not the same and why. cache: {file: (probe,
    packets)}, A's and B's in it already."""
    base = {f: k.get(f) for f in ("id", "film", "track", "seconds", "version", "lasts", "said")}
    v = by.get(k.get("version")) or {}
    if v.get("state") not in ("current", "kept") or not v.get("file"):
        return dict(base, status="unverified", regions=[],
                    why=f"{k.get('version')}, the version kept, is not in the project ({v.get('state') or 'not in the versions record'})")
    fk = (Path(project) / v["file"]).resolve()
    if fk == Path(fb).resolve():
        return dict(base, status="held", regions=[], why=None)
    if fk not in cache:
        pk = probe(fk)
        cache[fk] = (pk, packets(fk, [pk["video"], pk["audio"]]))
    pk, kk = cache[fk]
    of = lambda kx, p, kind: kx.get((p[kind] or {}).get("index"), [])   # noqa: E731
    only = [tuple(k["seconds"])] if k.get("seconds") else None
    if k.get("track") == "picture":
        res = picture(fk, pk, fb, pb, of(kk, pk, "video"), of(kb, pb, "video"), [], set(), None, level, min_psnr, tmp, only=only)[0]
    else:
        res = sound(fk, pk, fb, pb, of(kk, pk, "audio"), of(kb, pb, "audio"), [], set(), level, tmp, only=only)[0]
    if res is None:
        return dict(base, status="unverified", regions=[], why=f"neither {k.get('version')} nor B has sound")
    status = {"differs": "broken", "unverified": "unverified"}.get(res["verdict"]) or ("held" if res["exact"] else "held_close")
    return dict(base, status=status, regions=[{x: g[x] for x in ("seconds", "frames", "kind", "psnr", "snr", "why") if x in g} for g in res["regions"]],
                why="; ".join(dict.fromkeys(u["why"] for u in res["unverified"] if u.get("why"))) or None)


def audit(project, a, b, spans, change, level, min_psnr, listing=None, rev=None, problems=()):
    import versions as V
    allow = {"picture", "sound"} if change == "both" else {change}
    try:
        record = V.read(project) if listing is not None else None
    except (ValueError, OSError):
        record = None
    out = {"version": 1, "project": str(project), "level": level, "a": None, "b": None,
           "revision": None if rev is None else {"id": rev.get("id"), "said": rev.get("text"), "target": rev.get("target")},
           "asked": {"seconds": [[secs(s), secs(e)] for s, e in spans], "change": sorted(allow), "said": None if rev is None else rev.get("text")},
           "timeline": {"same": True, "notes": []}, "picture": None, "sound": None, "keeps": None, "seek": []}
    (fa, ia), (fb, ib) = a[:2], b[:2]
    import keeps as K
    if rev is not None:   # a review copy: tied by the version it was taken of, never by where it lies
        vids, files = [ib or ia], []
        unknown = "; ".join(f"the {k} copy: {x[2]}" for k, x in (("after", b), ("before", a)) if len(x) > 2 and x[2]) or None
    else:
        # The question is what holds for B. A supplies provenance only when B
        # is an untracked export. Two independent films must not inherit each other's keeps.
        b_path = V.film_name(project, record, rel(project, fb)) if record else rel(project, fb)
        tracked = ib or any(e["film"] == b_path for e in (record or {}).get("versions", []))
        vids, files, unknown = ([ib], [b_path], None) if tracked else ([ia], [b_path, rel(project, fa)], None)
    try:
        active = K.open_keeps(project)
        K.verify_links(project, active, record, require_files=False)
        known, why, open_keeps = K.applying(project, [v for v in vids if v], files, record, active=active)
    except ValueError as e:   # a keeps record that cannot be read: what it holds cannot be told; the cuts are compared all the same
        known, why, open_keeps = False, str(e), []
    if unknown:   # the keeps found by the other copy are held against B, but there may be more
        known, why = False, f"which version a review copy is cannot be told ({unknown})" + (f"; {why}" if why else "")
    out["keeps"] = {"known": known, "why": why, "items": []}
    if problems:   # a review copy that is gone or changed: nothing here can be said of the cuts the person saw
        why = "; ".join(problems)
        for k, (f, i) in (("a", (fa, ia)), ("b", (fb, ib))):
            out[k] = {"file": rel(project, f) if f else None, "version": i, "made_by": None, "duration": None, "picture": None, "sound": None}
        out["picture"] = {"verdict": "unverified", "exact": False, "asked": None, "redrawn": None, "regions": [], "checked": [], "unverified": [{"seconds": None, "why": why}]}
        out["sound"] = dict(out["picture"], moved=None)
        out["timeline"] = {"same": False, "notes": [why]}
        out["keeps"] = {"known": False, "why": f"the review copies cannot be compared: {why}", "items": []}
        return out
    pa, pb = probe(fa), probe(fb)
    by = {v["id"]: v for v in (listing or {}).get("versions") or []}
    story = chain(record, ia, ib)
    ka, kb = packets(fa, [pa["video"], pa["audio"]]), packets(fb, [pb["video"], pb["audio"]])
    of = lambda k, p, kind: k.get((p[kind] or {}).get("index"), [])   # noqa: E731
    with tempfile.TemporaryDirectory(prefix="vh-audit-") as tmp:
        pic, frames, pnotes = picture(fa, pa, fb, pb, of(ka, pa, "video"), of(kb, pb, "video"), spans, allow, story, level, min_psnr, tmp)
        snd, snotes = sound(fa, pa, fb, pb, of(ka, pa, "audio"), of(kb, pb, "audio"), spans, allow, level, tmp)
        cache = {Path(fa).resolve(): (pa, ka), Path(fb).resolve(): (pb, kb)}
        out["keeps"]["items"] = [keep_check(project, k, by, fb, pb, kb, cache, level, min_psnr, tmp) for k in open_keeps]
    for k, f, i, p in (("a", fa, ia, pa), ("b", fb, ib, pb)):
        v, s = p["video"], p["audio"]
        out[k] = {"file": rel(project, f), "version": i, "made_by": (by.get(i) or {}).get("made_by"), "duration": None if p["duration"] is None else secs(p["duration"]),
                  "picture": None if v is None else {"codec": v.get("codec_name"), "size": [v.get("width"), v.get("height")],
                                                     "fps": v.get("avg_frame_rate") or v.get("r_frame_rate"), "frames": int(v["nb_frames"]) if str(v.get("nb_frames") or "").isdigit() else None},
                  "sound": None if s is None else {"codec": s.get("codec_name"), "rate": int(s["sample_rate"]) if str(s.get("sample_rate") or "").isdigit() else None,
                                                   "channels": s.get("channels"), "start": secs(s["start_time"]) if re.fullmatch(r"-?[\d.]+", str(s.get("start_time"))) else None,
                                                   "duration": secs(s["duration"]) if re.fullmatch(r"[\d.]+", str(s.get("duration"))) else None}}
    out["picture"], out["sound"] = pic, snd
    notes = pnotes + snotes
    out["timeline"] = {"same": not notes, "notes": notes}
    seek = []
    for name, t in (("picture", pic), ("sound", snd)):
        for r in (t or {}).get("regions") or []:
            if r["where"] != "asked" and r.get("seconds"):
                seek.append({"t": r["seconds"][0], "track": name, "where": r["where"], "kind": r["kind"]})
    out["seek"] = sorted(seek, key=lambda x: (x["t"], x["track"]))
    return out


# ---- what it says ----

def say(res):
    A, B = res["a"], res["b"]
    head = f"audit: {A.get('version') or A.get('file')} → {B.get('version') or B.get('file')}"
    if res["asked"]["seconds"]:
        head += " · asked " + ", ".join(f"{s:.2f}–{e:.2f} s" for s, e in res["asked"]["seconds"]) + f" ({' and '.join(res['asked']['change'])})"
    lines = [head]
    for name in ("picture", "sound"):
        t = res[name]
        if t is None:
            lines.append(f"  {name}: none in either")
            continue
        bits = []
        if t.get("asked"):
            c = t["asked"]["changed"]
            bits.append("changed where asked" if c else "not checked where asked" if c is None else
                        "where asked, it came back looking the same" if name == "picture" else "where asked, the same")
        for r in t["regions"]:
            if r["where"] == "asked":
                continue
            span = f"{r['seconds'][0]:.2f}–{r['seconds'][1]:.2f} s" if r.get("seconds") else "the whole film"
            what = {"close": "a small difference", "changed": "changed", "unchecked": "not decoded", "gone": "gone in B", "added": "only in B",
                    "moved": "moved"}.get(r["kind"], r["kind"])
            where = {"beside": "drawn again with the keyframes" if name == "picture" else "beside a span", "outside": "outside what was asked" + (" (in the span, this track was to stay)" if r.get("in_span") else "")}[r["where"]]
            extra = (f", PSNR {r['psnr']} dB" if "psnr" in r else
                     f", the difference {abs(r['snr'])} dB {'below' if r['snr'] >= 0 else 'above'} the sound" if "snr" in r else "")
            bits.append(f"{span} {what}{extra} · {where}" + (f" ({r['why']})" if r.get("why") else ""))
        if t.get("moved"):
            bits.append(f"every packet the same, {abs(t['moved']):.3f} s {'later' if t['moved'] > 0 else 'earlier'}")
        for u in t["unverified"]:
            if not any(r.get("why") == u["why"] for r in t["regions"]):
                bits.append(f"not told: {u['why']}")
        verdict = t["verdict"] + (" (exact)" if t["verdict"] == "unchanged" and t["exact"] else " (small differences in parts)" if t["verdict"] == "unchanged" else "")
        lines.append(f"  {name}: {verdict}" + (": " + "; ".join(bits) if bits else ", the same throughout"))
    ks = res.get("keeps") or {}
    if ks and not ks.get("known"):
        lines.append(f"  keeps: which hold for B cannot be told ({ks.get('why')})")
    for k in ks.get("items") or []:
        what = f"{k['version']}'s {k['track']}" + (f" {k['seconds'][0]:.2f}–{k['seconds'][1]:.2f} s" if k.get("seconds") else "")
        status = {"held": "held", "held_close": "held, with a small difference (look or listen)", "broken": "broken", "unverified": "not told"}.get(k["status"], k["status"])
        bits = [f"{r['seconds'][0]:.2f}–{r['seconds'][1]:.2f} s {r['kind']}" for r in k["regions"] if r.get("seconds")]
        lines.append(f"  keep {k['id']} ({what}, “{k['said']}”): {status}" + (": " + "; ".join(bits) if bits else "") + (f" ({k['why']})" if k.get("why") else ""))
    if res["seek"]:
        lines.append("  to look at: " + ", ".join(f"{s['t']:.2f} s ({s['track']})" for s in res["seek"][:8]) + (" …" if len(res["seek"]) > 8 else ""))
    return lines


# ---- the command line ----

def span(v):
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*", v)
    if not m or not float(m[2]) > float(m[1]):
        raise Usage(f"--span {v}: the seconds s-e, e after s (34-35.5)")
    return float(m[1]), float(m[2])


def main(argv):
    if not argv or "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0 if argv else 2
    o = {"spans": [], "change": "picture", "level": "full", "min_psnr": 40.0, "revision": None, "json": False}
    pos, i = [], 0
    while i < len(argv):
        a = argv[i]
        if a == "--json":
            o["json"] = True; i += 1; continue
        name = a.split("=", 1)[0]
        if name in ("--span", "--change", "--level", "--min-psnr", "--revision"):
            if "=" in a:
                v = a.split("=", 1)[1]; i += 1
            elif i + 1 < len(argv):
                v = argv[i + 1]; i += 2
            else:
                raise Usage(f"{a} needs a value")
            if name == "--span":
                o["spans"] += [span(x) for x in v.split(",") if x.strip()]
            elif name == "--change":
                if v not in ("picture", "sound", "both"):
                    raise Usage(f"--change {v}: picture, sound or both")
                o["change"] = v
            elif name == "--level":
                if v not in ("packets", "full"):
                    raise Usage(f"--level {v}: packets or full")
                o["level"] = v
            elif name == "--min-psnr":
                try:
                    o["min_psnr"] = float(v)
                except ValueError:
                    raise Usage(f"--min-psnr {v}: a number of dB")
                if not 0 < o["min_psnr"] < 200:
                    raise Usage(f"--min-psnr {v}: a number of dB")
            else:
                o["revision"] = v
        elif a.startswith("-"):
            raise Usage(f"unknown option {a}")
        else:
            pos.append(a); i += 1
    want = 1 if o["revision"] else 3
    if len(pos) != want:
        raise Usage("bin/vh versions audit <project> <A> <B> [--span s-e]… [--change picture|sound|both] [--level packets|full] [--min-psnr 40] [--json]"
                    " | bin/vh versions audit <project> --revision <id> [--change …] [--level …] [--json]")
    if o["revision"] and o["spans"]:
        raise Usage("--revision brings its own span: leave --span out")
    import versions as V
    project = V.find(pos[0])
    if project is None:
        return jsonerr.fail("no_project", f"versions: no project at {pos[0]} (a folder with BRIEF.md, or a name under projects/)")
    try:
        broken = None
        try:
            listing = V.listing(project)
        except ValueError as e:   # a record that cannot be read: files can still be compared, versions cannot be named
            listing, broken = None, str(e)
        if o["revision"]:
            rev, spans, sides, problems = revision(project, o["revision"], listing)
            res = audit(project, sides[0], sides[1], spans, o["change"], o["level"], o["min_psnr"], listing, rev, problems)
        else:
            a, b = cut(project, pos[1], listing, broken), cut(project, pos[2], listing, broken)
            res = audit(project, a, b, o["spans"], o["change"], o["level"], o["min_psnr"], listing)
    except ValueError as e:
        return jsonerr.fail("invalid", f"versions: {e}")
    except LookupError as e:
        return jsonerr.fail("not_found", f"versions: {e}", rc=1)
    except (RuntimeError, OSError) as e:
        return jsonerr.fail("failed", f"versions: {e}", rc=1)
    if o["json"]:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        print("\n".join(say(res)))
    return 0


if __name__ == "__main__":
    sys.exit(jsonerr.guard(lambda: main(sys.argv[1:])))
