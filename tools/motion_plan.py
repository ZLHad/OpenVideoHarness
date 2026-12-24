"""Landing-anchored motion presets, music-linked move planning with conflict checks, and ROI arrival audits.

usage (via bin/vh motion):
  bin/vh motion presets [--json]
  bin/vh motion plan <project> --land S --duration D [--preset push_land] [--from-duration D0]
                     [--min-start S] [--target ID] [--snap-beat] [--snap-window 0.25] [--json]
  bin/vh motion audit <clip> --at S [--window 0.4] [--settle 0.25] [--roi x,y,w,h] [--json]

Keeps landing time (`--land`) anchored unless `--snap-beat` is explicitly passed (and the project's
beat map is not in `free` mode). Checks computed start time against shot bounds, prior narration /
caption read-times, user selection bounds (`--min-start`), and active `.ovh/keeps.json` picture keeps,
reporting safe bounded fallbacks and protected sound keeps.
"""
import argparse
import json
import math
import sys
from pathlib import Path

import jsonerr
import keeps as K
import motion as M
import resolved as R
from timegrid import frame_at

PRESETS = [
    {
        "id": "push_land",
        "name_zh": "推近到位",
        "name_en": "Push & land",
        "summary_zh": "平滑推近并在目标时刻准时停稳，适合强调按钮或结果",
        "summary_en": "Smooth push-in that lands precisely on the target beat or action",
        "curve": "inOutCubic",
        "peak_fraction": 0.50,
        "default_duration": 0.45,
        "min_duration": 0.15,
        "max_duration": 2.0,
        "hold_after": 0.35,
    },
    {
        "id": "settle_reveal",
        "name_zh": "停稳再出现",
        "name_en": "Settle then reveal",
        "summary_zh": "起步利落、后半程大幅减速停稳，留出阅读与结果展示空间",
        "summary_en": "Crisp launch with long deceleration and generous reading hold",
        "curve": "outExpo",
        "peak_fraction": 0.22,
        "default_duration": 0.55,
        "min_duration": 0.20,
        "max_duration": 2.5,
        "hold_after": 0.60,
    },
    {
        "id": "follow_smooth",
        "name_zh": "平滑跟随",
        "name_en": "Smooth follow",
        "summary_zh": "视线沿光标或主体平顺过渡，过滤细碎手抖",
        "summary_en": "Gentle tracking move that guides the eye while filtering micro-jitter",
        "curve": "inOutSine",
        "peak_fraction": 0.50,
        "default_duration": 0.65,
        "min_duration": 0.20,
        "max_duration": 3.0,
        "hold_after": 0.25,
    },
    {
        "id": "pull_hold",
        "name_zh": "拉远定格",
        "name_en": "Pull out & hold",
        "summary_zh": "从细节平稳拉开交代全局布局，到位后定格供观众看清",
        "summary_en": "Pull back to reveal full context and hold steady",
        "curve": "outQuint",
        "peak_fraction": 0.28,
        "default_duration": 0.60,
        "min_duration": 0.20,
        "max_duration": 2.5,
        "hold_after": 0.50,
    },
    {
        "id": "snap_beat",
        "name_zh": "踩拍轻弹",
        "name_en": "Beat snap",
        "summary_zh": "短促蓄力后将最显眼变化推到拍点上，适合强节奏短片",
        "summary_en": "Compact acceleration placing peak visual impact right onto a beat",
        "curve": "inOutQuart",
        "peak_fraction": 0.45,
        "default_duration": 0.32,
        "min_duration": 0.12,
        "max_duration": 1.2,
        "hold_after": 0.25,
    },
]
PRESETS_BY_ID = {p["id"]: p for p in PRESETS}


def _finite(v, label):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        raise ValueError(f"{label} must be a finite number")
    return float(v)


def _nearest_music_anchor(tl, target_t, window):
    """Find nearest human-pinned beat first, else nearest downbeat within window."""
    music = tl.get("music") if isinstance(tl.get("music"), dict) else None
    pins = music.get("pins") if music and isinstance(music.get("pins"), list) else []
    beats = tl.get("beats") if isinstance(tl.get("beats"), list) else []
    downbeats = [b for b in beats if isinstance(b, dict) and b.get("downbeat") and isinstance(b.get("t"), (int, float))]

    def best(items, kind):
        hit = None
        for item in items:
            t = float(item["t"])
            d = abs(t - target_t)
            if d <= window and (hit is None or d < hit[0]):
                hit = (d, {"kind": kind, "t": round(t, 3), "label": str(item.get("label") or ""), "delta_s": round(t - target_t, 4)})
        return hit[1] if hit else None

    return best(pins, "pin") or best(downbeats, "downbeat")


def compute_plan(project, *, land, duration, preset="push_land", from_duration=None, min_start=None,
                 target=None, snap_beat=False, snap_window=0.25):
    if preset not in PRESETS_BY_ID:
        raise ValueError(f"unknown preset {preset!r} (choose one of {', '.join(PRESETS_BY_ID)})")
    p = PRESETS_BY_ID[preset]
    orig_land = _finite(land, "--land")
    land_t = orig_land
    dur = _finite(duration, "--duration")
    if land_t < 0:
        raise ValueError("--land must be >= 0")
    if dur <= 0:
        raise ValueError("--duration must be > 0")
    if from_duration is not None:
        from_dur = _finite(from_duration, "--from-duration")
        if from_dur <= 0:
            raise ValueError("--from-duration must be > 0")
    else:
        from_dur = None
    min_s = _finite(min_start, "--min-start") if min_start is not None else None
    if min_s is not None and min_s < 0:
        raise ValueError("--min-start must be >= 0")
    snap_w = _finite(snap_window, "--snap-window")
    if snap_w <= 0:
        raise ValueError("--snap-window must be > 0")

    tl = R.document(project)
    music = tl.get("music") if isinstance(tl.get("music"), dict) else None
    snap_mode = (music or {}).get("snap_mode") or "beats"
    nearest = _nearest_music_anchor(tl, land_t, max(snap_w, 0.5))
    snapped_to = None
    if snap_beat and snap_mode != "free":
        cand = _nearest_music_anchor(tl, land_t, snap_w)
        if cand is not None:
            land_t = cand["t"]
            snapped_to = cand

    start_at = round(land_t - dur, 4)
    peak_at = round(start_at + dur * p["peak_fraction"], 4)
    hold_end = round(land_t + p["hold_after"], 4)

    cfr = bool(tl.get("cfr"))
    rate = tl.get("fps_rate") if cfr and tl.get("fps_rate") else None
    start_frame = frame_at(max(0.0, start_at), rate) if rate else None
    peak_frame = frame_at(max(0.0, peak_at), rate) if rate else None
    land_frame = frame_at(land_t, rate) if rate else None

    conflicts = []
    tightest_limit = 0.0

    if start_at < -1e-6:
        conflicts.append({
            "kind": "before_zero",
            "limit": 0.0,
            "overlap_s": round(-start_at, 3),
            "max_duration": round(land_t, 3),
            "detail": f"move starts before 0.00 s ({start_at:.2f} s)",
        })

    if min_s is not None and start_at < min_s - 1e-6:
        tightest_limit = max(tightest_limit, min_s)
        conflicts.append({
            "kind": "before_selection",
            "limit": round(min_s, 3),
            "overlap_s": round(min_s - start_at, 3),
            "max_duration": round(max(0.0, land_t - min_s), 3),
            "detail": f"move starts at {start_at:.2f} s, before selection start {min_s:.2f} s",
        })

    # A move that lands after the film's last frame is never seen to land; a shorter one does not help
    length = tl.get("duration")
    after_end = (isinstance(length, (int, float)) and not isinstance(length, bool) and length > 0 and land_t > length + 1e-6
                 and tl.get("duration_from") != "the last end")   # that is the last line or shot known, not the film's end
    if after_end:
        conflicts.append({
            "kind": "after_end",
            "limit": round(float(length), 3),
            "overlap_s": round(land_t - float(length), 3),
            "max_duration": 0.0,
            "detail": f"move lands at {land_t:.2f} s, after the film ends at {length:.2f} s",
        })

    # Check if move crosses a shot boundary where landing lives in a later shot
    for s in tl.get("shots") or []:
        sa, sb = s.get("start"), s.get("end")
        if isinstance(sa, (int, float)) and isinstance(sb, (int, float)) and sa - 1e-6 <= land_t <= sb + 1e-6:
            if start_at < sa - 1e-3 and sa > 1e-6:   # the first shot's start is the film's: before_zero says it
                tightest_limit = max(tightest_limit, float(sa))
                conflicts.append({
                    "kind": "shot_boundary",
                    "shot_id": str(s.get("id") or ""),
                    "limit": round(float(sa), 3),
                    "overlap_s": round(float(sa) - start_at, 3),
                    "max_duration": round(max(0.0, land_t - float(sa)), 3),
                    "detail": f"move starts at {start_at:.2f} s before shot {s.get('id')} begins at {sa:.2f} s",
                })
            break

    # Check overlap with prior mandatory captions / narration lines ending before landing
    for source_key, items in (("caption", tl.get("captions") or []), ("narration", tl.get("narration") or [])):
        for row in items:
            ra, rb = row.get("start"), row.get("end")
            if not (isinstance(ra, (int, float)) and isinstance(rb, (int, float))):
                continue
            if rb <= land_t + 1e-6 and start_at < rb - 1e-3 and ra < rb:
                tightest_limit = max(tightest_limit, float(rb))
                txt = row.get("text") or (" ".join(row.get("zh") or row.get("en") or []) if isinstance(row.get("zh") or row.get("en"), list) else "")
                conflicts.append({
                    "kind": "read_overlap",
                    "source": source_key,
                    "id": str(row.get("id") or ""),
                    "limit": round(float(rb), 3),
                    "overlap_s": round(float(rb) - start_at, 3),
                    "max_duration": round(max(0.0, land_t - float(rb)), 3),
                    "text": str(txt)[:80],
                    "detail": f"move starts at {start_at:.2f} s while prior {source_key} reads until {rb:.2f} s",
                })

    # Check active keeps (.ovh/keeps.json)
    protected_sound = []
    keeps_unreadable = False
    keep_covers_landing = False
    try:
        open_ks = K.open_keeps(project)
    except (ValueError, OSError):
        open_ks = []
        keeps_unreadable = True
    for k in open_ks:
        if k.get("track") == "sound":
            protected_sound.append({"id": k["id"], "film": k.get("film"), "seconds": k.get("seconds"), "lasts": k.get("lasts")})
        elif k.get("track") == "picture" and isinstance(k.get("seconds"), list) and len(k["seconds"]) == 2:
            ka, kb = float(k["seconds"][0]), float(k["seconds"][1])
            if start_at < kb - 1e-3 and land_t > ka + 1e-3:
                if kb <= land_t + 1e-6:
                    tightest_limit = max(tightest_limit, kb)
                else:
                    keep_covers_landing = True
                conflicts.append({
                    "kind": "keep_picture_overlap",
                    "keep_id": k["id"],
                    "span": [round(ka, 3), round(kb, 3)],
                    "limit": round(kb, 3) if kb <= land_t + 1e-6 else round(ka, 3),
                    "overlap_s": round(min(land_t, kb) - max(start_at, ka), 3),
                    "max_duration": round(max(0.0, land_t - kb), 3) if kb <= land_t + 1e-6 else 0.0,
                    "detail": f"move [{max(0.0, start_at):.2f}–{land_t:.2f} s] overlaps protected picture keep {k['id']} [{ka:.2f}–{kb:.2f} s]",
                })

    safe_fallback = None
    if conflicts and not keep_covers_landing and not after_end:
        safe_dur = round(max(0.0, land_t - tightest_limit), 3)
        if safe_dur >= 0.12 and safe_dur < dur - 1e-3:
            safe_fallback = {
                "duration": safe_dur,
                "start_at": round(land_t - safe_dur, 3),
                "land_at": round(land_t, 3),
                "note": "fits before landing without crossing the earliest boundary/read-time limit; or keep duration and switch to a gentler curve",
            }

    delta_start = round(start_at - (orig_land - from_dur), 4) if from_dur is not None else None
    return {
        "version": 1,
        "tool": "bin/vh motion plan",
        "project": str(project),
        "target": target,
        "preset": p["id"],
        "curve": p["curve"],
        "cfr": cfr,
        "fps": tl.get("fps"),
        "fps_rate": tl.get("fps_rate"),
        "duration": round(dur, 4),
        "from_duration": round(from_dur, 4) if from_dur is not None else None,
        "start_at": round(start_at, 4),
        "peak_velocity_at": round(peak_at, 4),
        "land_at": round(land_t, 4),
        "hold_end": round(hold_end, 4),
        "delta_start": delta_start,
        "start_frame": start_frame,
        "peak_frame": peak_frame,
        "land_frame": land_frame,
        "music_mode": (music or {}).get("mode"),
        "snap_mode": snap_mode,
        "snapped_to": snapped_to,
        "nearest_beat": nearest,
        "protected_sound_keeps": protected_sound,
        "keeps_unreadable": keeps_unreadable,
        "conflicts": conflicts,
        "safe_fallback": safe_fallback,
    }


def parser():
    ap = argparse.ArgumentParser(prog="bin/vh motion", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("presets", prog="bin/vh motion presets")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("plan", prog="bin/vh motion plan")
    p.add_argument("project")
    p.add_argument("--land", type=float, required=True, help="fixed arrival/landing time in seconds")
    p.add_argument("--duration", type=float, required=True, help="move duration in seconds")
    p.add_argument("--preset", default="push_land", choices=tuple(PRESETS_BY_ID), help="motion curve preset")
    p.add_argument("--from-duration", type=float, help="previous move duration (for before/after start delta)")
    p.add_argument("--min-start", type=float, help="earliest allowed start time (e.g. selection start)")
    p.add_argument("--target", help="optional target identifier (shot/event/occurrence)")
    p.add_argument("--snap-beat", action="store_true", help="explicitly snap landing to nearest pinned beat or downbeat")
    p.add_argument("--snap-window", type=float, default=0.25, help="beat snap search radius in seconds (default 0.25)")
    p.add_argument("--json", action="store_true")

    p = sub.add_parser("audit", prog="bin/vh motion audit")
    p.add_argument("clip", help="video clip path")
    p.add_argument("--at", type=float, required=True, help="expected arrival timestamp in seconds")
    p.add_argument("--window", type=float, default=0.4, help="pre-arrival motion window in seconds")
    p.add_argument("--settle", type=float, default=0.25, help="post-arrival settle window in seconds")
    p.add_argument("--roi", help="crop region x,y,w,h (normalized 0..1 or pixels)")
    p.add_argument("--json", action="store_true")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    if not a.cmd:
        parser().print_usage(sys.stderr)
        return 2
    if a.cmd == "presets":
        if a.json:
            print(json.dumps({"version": 1, "tool": "bin/vh motion presets", "presets": PRESETS}, ensure_ascii=False, indent=1))
        else:
            for p in PRESETS:
                print(f"  {p['id']:<15} {p['curve']:<12} default {p['default_duration']:.2f}s  {p['name_en']} / {p['name_zh']}")
        return 0
    if a.cmd == "plan":
        project = jsonerr.project_arg(a.project, "motion plan")
        if project is None:
            return 2
        try:
            res = compute_plan(
                project,
                land=a.land,
                duration=a.duration,
                preset=a.preset,
                from_duration=a.from_duration,
                min_start=a.min_start,
                target=a.target,
                snap_beat=a.snap_beat,
                snap_window=a.snap_window,
            )
        except ValueError as e:
            return jsonerr.fail("usage", f"motion plan: {e}")
        if a.json:
            print(json.dumps(res, ensure_ascii=False, indent=1))
        else:
            print(f"motion plan ({res['preset']}, {res['curve']}): start {res['start_at']:.2f} s → peak {res['peak_velocity_at']:.2f} s → land {res['land_at']:.2f} s")
            if res["delta_start"] is not None:
                print(f"  start shift: {res['delta_start']:+.2f} s (landing anchored at {res['land_at']:.2f} s)")
            if a.snap_beat and res["snapped_to"]:
                s = res["snapped_to"]
                print(f"  snapped to the {'pinned beat' if s['kind'] == 'pin' else 'downbeat'} at {s['t']:.2f} s ({s['delta_s']:+.2f} s from the {a.land:.2f} s given)")
            elif a.snap_beat:
                near = res["nearest_beat"]
                print("  not snapped, the landing is as given: " + (
                    "the beat map is in free mode (bin/vh beats edit --snap-mode beats)" if res["snap_mode"] == "free" else
                    f"no pinned beat or downbeat within {a.snap_window:g} s" + (f"; the nearest is at {near['t']:.2f} s (--snap-window)" if near else
                    "; another beat can be pinned: bin/vh beats edit <beats.json> --pin SECONDS")))
            for c in res["conflicts"]:
                print(f"  ! conflict ({c['kind']}): {c['detail']}")
            if res["safe_fallback"]:
                fb = res["safe_fallback"]
                print(f"  → safe fallback: duration {fb['duration']:.2f} s (start {fb['start_at']:.2f} s)")
        return 0
    if a.cmd == "audit":
        clip = Path(a.clip)
        if not clip.is_file():
            return jsonerr.fail("not_found", f"motion audit: no such clip: {a.clip}")
        try:
            at_t = _finite(a.at, "--at")
            win_s = _finite(a.window, "--window")
            set_s = _finite(a.settle, "--settle")
            if at_t < 0:
                raise ValueError("--at must be >= 0")
            if win_s <= 0:
                raise ValueError("--window must be > 0")
            if set_s < 0:
                raise ValueError("--settle must be >= 0")
        except ValueError as e:
            return jsonerr.fail("usage", f"motion audit: {e}")
        roi = None
        if a.roi:
            try:
                roi = M.parse_roi(a.roi)
            except ValueError as e:
                return jsonerr.fail("usage", f"motion audit: {e}")
        import shutil
        if shutil.which("ffmpeg") is None:
            return jsonerr.fail("missing_tool", "motion audit: ffmpeg not found on PATH (bin/vh doctor)", rc=1)
        try:
            pts, val = M.energy(str(clip), roi=roi)
        except SystemExit as e:
            raw_msg = str(e.code if isinstance(e.code, str) else e).strip()
            msg = " ".join(line.strip() for line in raw_msg.splitlines() if line.strip()) or f"motion audit: could not inspect {clip}"
            return jsonerr.fail("failed", msg, rc=1)
        smooth, summary = M.summarize(pts, val)
        arr = M.arrival_audit(pts, smooth, at_t, window=win_s, settle=set_s)
        out = {
            "version": 1,
            "tool": "bin/vh motion audit",
            "clip": str(clip),
            **({"roi": {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3], "normalized": roi[4]}} if roi else {}),
            **summary,
            "arrival": arr,
        }
        if a.json:
            print(json.dumps(out, ensure_ascii=False, indent=1))
        else:
            print(f"motion audit {clip.name} @ {arr['at']:.2f} s: {arr['verdict']} (move_max={arr['move_max']}, settle_mean={arr['settle_mean']})")
        return 0
    return 2


if __name__ == "__main__":
    try:
        sys.exit(jsonerr.guard(lambda: main()))
    except BrokenPipeError:
        sys.exit(0)
