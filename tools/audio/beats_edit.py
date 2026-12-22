"""Calibrate an analysed or score beat map in place without re-running librosa (stdlib only).

usage (via bin/vh beats edit):
  python tools/audio/beats_edit.py <beats.json>
    [--shift S] [--half-beat] [--downbeat-phase 0|1|2|3]
    [--pin T[:LABEL]] [--unpin T] [--clear-pins]
    [--snap-mode beats|free] [--mode music_first|picture_first]
    [--track-in S] [--track-out S] [--film-start S] [--fade-in S] [--fade-out S]
    [--verified | --unverified] [--json]

Keeps human beat corrections, pinned emphasis moments, snap mode ("beats" vs "free"),
and music placement metadata (track_in, track_out, film_start, mode) persisted cleanly
inside the project's *.beats.json file. Score-derived maps (containing "bars") shift
their bars alongside downbeats so MusicClock invariants hold.
"""
import argparse
import contextlib
import json
import math
import os
import re
import sys
import tempfile
import time
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path[0] = str(Path(__file__).resolve().parents[1])

import jsonerr  # noqa: E402
import ovh_filelock  # noqa: E402

SNAP_MODES = ("beats", "free")
WORKFLOW_MODES = ("music_first", "picture_first")
PIN_TOL = 0.06


def _finite(v, label):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(f"{label} must be a finite number")
    return float(v)


def _clean_label(raw):
    s = re.sub(r"[\x00-\x1f\x7f]+", " ", str(raw or "")).strip()
    return s[:60]


def _parse_pin(raw):
    text = str(raw or "").strip()
    if ":" in text:
        t_part, lbl = text.split(":", 1)
    else:
        t_part, lbl = text, ""
    try:
        t = _finite(float(t_part.strip()), "--pin")
    except ValueError:
        raise ValueError(f"--pin {raw!r}: expected SECONDS or SECONDS:LABEL") from None
    if t < 0:
        raise ValueError(f"--pin {raw!r}: seconds must be >= 0")
    return round(t, 3), _clean_label(lbl)


def _iso_utc():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def _zero(val):
    return 0.0 if val == 0 else val


def _shift_times(vals, delta, dur):
    out = []
    for x in vals:
        if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x):
            nx = _zero(round(float(x) + delta, 3))
            if 0.0 <= nx < dur + 1e-6:
                out.append(nx)
    return out


def _shift_events(items, delta, dur):
    out = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("t"), (int, float)) or isinstance(item.get("t"), bool):
            continue
        nt = _zero(round(float(item["t"]) + delta, 3))
        if not (0.0 <= nt < dur + 1e-6):
            continue
        row = dict(item, t=nt)
        if isinstance(row.get("dip"), (int, float)) and not isinstance(row.get("dip"), bool):
            row["dip"] = _zero(round(max(0.0, float(row["dip"]) + delta), 3))
        out.append(row)
    return out


def _shift_sections(secs, delta, dur):
    out = []
    for s in secs:
        if not isinstance(s, dict):
            continue
        a, b = s.get("start"), s.get("end")
        if not (isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool)):
            continue
        na = round(max(0.0, min(dur, float(a) + delta)), 3)
        nb = round(max(0.0, min(dur, float(b) + delta)), 3)
        if nb > na + 1e-3:
            out.append(dict(s, start=na, end=nb))
    return out


def _shift_bars(bars, delta, dur):
    out = []
    for row in bars:
        if not (isinstance(row, list) and len(row) == 3):
            raise ValueError("bars table has an invalid entry")
        ident, start, nbeats = row
        ns = round(float(start) + delta, 4)
        if ns < 0.0 or ns >= dur:
            raise ValueError(f"shifting score bars by {delta:+.3f} s puts bar {ident} outside [0, {dur:.3f} s)")
        out.append([ident, ns, nbeats])
    return out


def _shift_notes(notes, delta, dur):
    out = []
    for n in notes:
        if not isinstance(n, dict):
            continue
        a, b = n.get("t"), n.get("end")
        if not (isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool)):
            continue
        na = round(float(a) + delta, 4)
        nb = round(float(b) + delta, 4)
        if na < 0.0 or na >= dur or nb < na:
            continue
        out.append(dict(n, t=na, end=min(round(dur, 4), nb)))
    return out


@contextlib.contextmanager
def _locked(target):
    if ovh_filelock.is_reparse_or_symlink(target):
        raise ValueError(f"{target}: symlinks are not allowed")
    lock = target.with_name(f".{target.name}.lock")
    if ovh_filelock.is_reparse_or_symlink(lock):
        raise ValueError(f"{lock}: symlinks are not allowed")
    with ovh_filelock.hold(lock, shared=False, blocking=True):
        yield


def _atomic_write_json(target, data):
    fd, name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    try:
        mask = os.umask(0)
        os.umask(mask)
        try:
            os.chmod(name, 0o666 & ~mask)
        except OSError:
            pass
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(name, target)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def apply_edits(data, *, shift=0.0, half_beat=False, downbeat_phase=None, pins_add=None, pins_remove=None,
                clear_pins=False, snap_mode=None, mode=None, track_in=None, track_out=None, film_start=None,
                fade_in=None, fade_out=None, verified=None):
    """Apply requested calibration edits to a beat map dict and return a new updated dict."""
    if not isinstance(data, dict):
        raise ValueError("beat map must be a JSON object")
    if not isinstance(data.get("beats"), list):
        raise ValueError("beat map is missing a beats list")
    out = json.loads(json.dumps(data))
    bpm = out.get("bpm")
    has_bpm = isinstance(bpm, (int, float)) and not isinstance(bpm, bool) and math.isfinite(bpm) and bpm > 0
    dur = out.get("duration")
    if not (isinstance(dur, (int, float)) and not isinstance(dur, bool) and math.isfinite(dur) and dur > 0):
        all_t = [float(x) for x in out.get("beats") or [] if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)]
        dur = round(max(all_t) + 0.5, 3) if all_t else 0.0
    else:
        dur = float(dur)

    is_score = isinstance(out.get("bars"), list) and bool(out["bars"])
    if not out.get("source_kind"):
        out["source_kind"] = "score" if is_score else "analyzed"

    delta = _finite(shift, "--shift") if shift else 0.0
    if half_beat:
        if not has_bpm:
            raise ValueError("--half-beat requires a positive bpm in the beat map")
        delta += 30.0 / float(bpm)

    if abs(delta) > 1e-9:
        if dur <= 0:
            raise ValueError("cannot shift an empty beat map without duration")
        if is_score:
            out["bars"] = _shift_bars(out["bars"], delta, dur)
            if isinstance(out.get("notes"), list):
                out["notes"] = _shift_notes(out["notes"], delta, dur)
        out["beats"] = _shift_times(out.get("beats") or [], delta, dur)
        if isinstance(out.get("downbeats"), list):
            out["downbeats"] = _shift_times(out["downbeats"], delta, dur)
        if isinstance(out.get("offset"), (int, float)) and not isinstance(out.get("offset"), bool):
            out["offset"] = round(out["beats"][0], 3) if out["beats"] else round(max(0.0, float(out["offset"]) + delta), 3)
        for key in ("hits", "kick", "snare", "lifts"):
            if isinstance(out.get(key), list):
                out[key] = _shift_events(out[key], delta, dur)
        if isinstance(out.get("sections"), list):
            out["sections"] = _shift_sections(out["sections"], delta, dur)
        if isinstance(out.get("pins"), list):
            out["pins"] = _shift_events(out["pins"], delta, dur)

    if downbeat_phase is not None:
        if is_score:
            raise ValueError("--downbeat-phase applies to analysed external tracks, not bar-structured scores")
        if isinstance(downbeat_phase, bool) or not isinstance(downbeat_phase, int) or downbeat_phase not in (0, 1, 2, 3):
            raise ValueError("--downbeat-phase must be 0, 1, 2, or 3")
        beats = [float(x) for x in out.get("beats") or [] if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)]
        if not beats:
            raise ValueError("--downbeat-phase requires a non-empty beats list")
        out["downbeats"] = [_zero(round(t, 3)) for t in beats[downbeat_phase::4]]

    pins = []
    if not clear_pins and isinstance(out.get("pins"), list):
        for p in out["pins"]:
            if isinstance(p, dict) and isinstance(p.get("t"), (int, float)) and not isinstance(p.get("t"), bool) and math.isfinite(p["t"]) and p["t"] >= 0:
                pins.append({"t": round(float(p["t"]), 3), "label": _clean_label(p.get("label"))})
    for raw_rm in (pins_remove or []):
        rt = _finite(raw_rm, "--unpin")
        pins = [p for p in pins if abs(p["t"] - rt) > PIN_TOL]
    for raw_add in (pins_add or []):
        pt, plbl = _parse_pin(raw_add) if isinstance(raw_add, str) else (round(_finite(raw_add[0], "--pin"), 3), _clean_label(raw_add[1]))
        if dur > 0 and pt > dur + 0.05:
            raise ValueError(f"--pin {pt} s exceeds track duration ({dur:.3f} s)")
        replaced = False
        for p in pins:
            if abs(p["t"] - pt) <= PIN_TOL:
                p["t"] = pt
                if plbl:
                    p["label"] = plbl
                replaced = True
                break
        if not replaced:
            pins.append({"t": pt, "label": plbl})
    pins.sort(key=lambda p: (p["t"], p["label"]))
    if pins or clear_pins or pins_remove or "pins" in out:
        out["pins"] = pins

    if snap_mode is not None:
        if snap_mode not in SNAP_MODES:
            raise ValueError(f"--snap-mode must be one of {', '.join(SNAP_MODES)}")
        out["snap_mode"] = snap_mode
    elif not out.get("snap_mode"):
        out["snap_mode"] = "beats" if out.get("beats") else "free"

    placement = dict(out["placement"]) if isinstance(out.get("placement"), dict) else {}
    if mode is not None:
        if mode not in WORKFLOW_MODES:
            raise ValueError(f"--mode must be one of {', '.join(WORKFLOW_MODES)}")
        out["mode"] = mode
        placement["mode"] = mode
    for key, val in (("track_in", track_in), ("track_out", track_out), ("film_start", film_start), ("fade_in", fade_in), ("fade_out", fade_out)):
        if val is not None:
            fv = _finite(val, f"--{key.replace('_', '-')}")
            if fv < 0:
                raise ValueError(f"--{key.replace('_', '-')} must be >= 0")
            placement[key] = round(fv, 3)
    if placement.get("track_in") is not None and placement.get("track_out") is not None and placement["track_out"] <= placement["track_in"]:
        raise ValueError("placement track_out must be greater than track_in")
    if placement:
        out["placement"] = placement

    corr = dict(out["corrections"]) if isinstance(out.get("corrections"), dict) else {}
    if abs(delta) > 1e-9:
        prev_shift = float(corr.get("shift_s") or 0.0) if isinstance(corr.get("shift_s"), (int, float)) else 0.0
        corr["shift_s"] = round(prev_shift + delta, 3)
    if downbeat_phase is not None:
        corr["downbeat_phase"] = downbeat_phase
    if verified is True:
        corr["verified_by"] = "person"
    elif verified is False:
        corr["verified_by"] = None
    elif abs(delta) > 1e-9 or downbeat_phase is not None or pins_add or pins_remove or clear_pins or snap_mode is not None:
        if not corr.get("verified_by"):
            corr["verified_by"] = "person"
    corr["updated_at"] = _iso_utc()
    out["corrections"] = corr
    return out


def parser():
    ap = argparse.ArgumentParser(prog="bin/vh beats edit", description=__doc__.split("\n\n")[0])
    ap.add_argument("beats_file", help="path to audio/<name>.beats.json")
    ap.add_argument("--shift", type=float, default=0.0, help="shift the whole grid by signed seconds")
    ap.add_argument("--half-beat", action="store_true", help="shift the grid by +0.5 beat (30 / bpm seconds)")
    ap.add_argument("--downbeat-phase", type=int, choices=(0, 1, 2, 3), help="set 4/4 downbeat phase (0..3)")
    ap.add_argument("--pin", action="append", default=[], help="pin an emphasis beat at SECONDS or SECONDS:LABEL (repeatable)")
    ap.add_argument("--unpin", type=float, action="append", default=[], help="remove pinned beat near SECONDS (repeatable)")
    ap.add_argument("--clear-pins", action="store_true", help="remove all pinned emphasis beats")
    ap.add_argument("--snap-mode", choices=SNAP_MODES, help="beats (follow grid) or free (no snapping)")
    ap.add_argument("--mode", choices=WORKFLOW_MODES, help="music_first (music leads) or picture_first (picture locked)")
    ap.add_argument("--track-in", type=float, help="source track in-point in seconds")
    ap.add_argument("--track-out", type=float, help="source track out-point in seconds")
    ap.add_argument("--film-start", type=float, help="film placement start in seconds")
    ap.add_argument("--fade-in", type=float, help="fade-in duration in seconds")
    ap.add_argument("--fade-out", type=float, help="fade-out duration in seconds")
    ver = ap.add_mutually_exclusive_group()
    ver.add_argument("--verified", action="store_true", help="mark the beat map as verified by ear")
    ver.add_argument("--unverified", action="store_true", help="clear verified_by flag")
    ap.add_argument("--json", action="store_true", help="print structured JSON summary to stdout")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    target = Path(a.beats_file)
    if not target.is_file():
        return jsonerr.fail("not_found", f"beats edit: no such file: {target}")
    verified = True if a.verified else (False if a.unverified else None)
    try:
        with _locked(target):
            try:
                raw = json.loads(target.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                return jsonerr.fail("invalid", f"beats edit: {target}: invalid JSON ({e})", rc=2)
            updated = apply_edits(
                raw,
                shift=a.shift,
                half_beat=a.half_beat,
                downbeat_phase=a.downbeat_phase,
                pins_add=a.pin,
                pins_remove=a.unpin,
                clear_pins=a.clear_pins,
                snap_mode=a.snap_mode,
                mode=a.mode,
                track_in=a.track_in,
                track_out=a.track_out,
                film_start=a.film_start,
                fade_in=a.fade_in,
                fade_out=a.fade_out,
                verified=verified,
            )
            _atomic_write_json(target, updated)
    except ValueError as e:
        return jsonerr.fail("usage", f"beats edit: {e}", rc=2)
    except OSError as e:
        return jsonerr.fail("failed", f"beats edit: {e}", rc=1)

    summary = {
        "version": 1,
        "tool": "bin/vh beats edit",
        "file": str(target),
        "bpm": updated.get("bpm"),
        "duration": updated.get("duration"),
        "source_kind": updated.get("source_kind"),
        "snap_mode": updated.get("snap_mode"),
        "mode": updated.get("mode") or (updated.get("placement") or {}).get("mode"),
        "placement": updated.get("placement"),
        "corrections": updated.get("corrections"),
        "pins": updated.get("pins") or [],
        "beats_count": len(updated.get("beats") or []),
        "downbeats_count": len(updated.get("downbeats") or []),
        "sections": updated.get("sections") or [],
    }
    if a.json:
        print(json.dumps(summary, ensure_ascii=False, indent=1))
    else:
        print(
            f"beats edit: {target} · bpm {summary['bpm']} · {summary['beats_count']} beats / "
            f"{summary['downbeats_count']} downbeats · {len(summary['pins'])} pin(s) · "
            f"snap={summary['snap_mode']}" + (f" · mode={summary['mode']}" if summary["mode"] else "")
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(jsonerr.guard(lambda: main()))
    except BrokenPipeError:
        sys.exit(0)
