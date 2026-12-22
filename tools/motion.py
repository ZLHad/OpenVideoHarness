"""Motion energy of a clip: where the action peaks, and frames that repeat in the middle of motion.

usage (from the repo root): python3 tools/motion.py <clip> [--out curve.json]

Energy of frame n = mean luma of |frame n - frame n-1| (ffmpeg `tblend=difference` into `signalstats` YAVG), measured on
a grey copy scaled to at most 480 px wide. Needs ffmpeg, nothing else. One JSON line on stdout:
  frames                          frame count of the clip
  motion_p75                      75th percentile of the energy; 0 means the clip does not move
  peak_frame_smoothed/peak_t_smoothed
                                  the middle of the frames whose smoothed energy (median of 5, then mean of 5 frames) is
                                  within 90 % of its maximum; null when nothing moves
  peak_window_frames              first and last frame of that run: the peak is a window, not a frame, because the top of a
                                  smooth move is flat. Settle the cut on a strip of frames
  peak_prominence                 the smoothed maximum divided by the median of the smoothed energy. Near 1 the curve is
                                  flat and the peak and its window are noise (uniform move: 1.0 to 1.14; smoothstep: 1.33)
  duplicate_frames_inside_motion  frame numbers (from 0) that equal the frame before them while both neighbours are moving:
                                  energy under 15 % of motion_p75 between two frames above 50 %. A fps conversion that
                                  repeats frames shows as a regular pattern (24 -> 30 fps with `fps=30`: every 5th frame).
                                  A list of candidates, not a verdict: a deliberate hold at the top of a move is listed too
--out writes the whole curve (pts, energy, energy_smoothed) next to that summary, for plotting.

Used for cut-on-action and for checking a generated clip or a frame-rate conversion (playbook/05-hybrid-genvideo.md).
Checked on synthetic clips only: look at the frames it names before trusting it.
"""
import argparse, json, os, re, shutil, statistics, subprocess, sys

# grey, at most 480 px wide, first frame dropped by tblend (it has no predecessor); -2 keeps the height even
FILTER = ("format=gray,scale='min(480,iw)':-2,tblend=all_mode=difference,signalstats,"
          "metadata=print:key=lavfi.signalstats.YAVG:file=-")
NUM = r"([-+0-9.eE]+)"   # ffmpeg prints values under 1e-4 as 7.7e-06: a bare [\d.]+ would read that as 7.7
PTS, YAVG = re.compile(r"pts_time:" + NUM), re.compile(r"YAVG=" + NUM)
K = 5   # median of K then mean of K: removes isolated spikes before looking for the peak


def parse(text):
    """The `metadata=print` text ffmpeg writes -> (timestamps in s, energies), one of each per frame."""
    pts, val = [], []
    for line in text.splitlines():
        m = PTS.search(line)
        if m:
            pts.append(float(m.group(1)))
        m = YAVG.search(line)
        if m:
            val.append(float(m.group(1)))
    return pts, val


def parse_roi(raw):
    """Parse --roi x,y,w,h (either normalized 0..1 fractions or pixel ints > 1) -> (x, y, w, h, normalized)."""
    parts = [s.strip() for s in str(raw or "").split(",")]
    if len(parts) != 4:
        raise ValueError(f"--roi {raw!r}: expected x,y,w,h")
    vals = [float(x) for x in parts]
    if any(v != v or v in (float("inf"), float("-inf")) for v in vals):
        raise ValueError(f"--roi {raw!r}: non-finite values")
    x, y, w, h = vals
    if x < 0 or y < 0 or w <= 0 or h <= 0:
        raise ValueError(f"--roi {raw!r}: x,y >= 0 and w,h > 0 required")
    norm = max(vals) <= 1.0 + 1e-9
    if norm and (x + w > 1.0 + 1e-6 or y + h > 1.0 + 1e-6):
        raise ValueError(f"--roi {raw!r}: normalized x+w and y+h must be <= 1")
    return x, y, w, h, norm


def _build_filter(roi=None):
    if roi is None:
        return FILTER
    x, y, w, h, norm = roi
    if norm:
        w_expr = f"max(2\\,trunc(iw*{w:.6f}/2)*2)"
        h_expr = f"max(2\\,trunc(ih*{h:.6f}/2)*2)"
        crop = f"crop={w_expr}:{h_expr}:min(trunc(iw*{x:.6f})\\,max(0\\,iw-{w_expr})):min(trunc(ih*{y:.6f})\\,max(0\\,ih-{h_expr}))"
    else:
        crop = f"crop={max(2, int(w) // 2 * 2)}:{max(2, int(h) // 2 * 2)}:{int(x)}:{int(y)}"
    return f"{crop},{FILTER}"


def energy(clip, roi=None):
    if shutil.which("ffmpeg") is None:
        sys.exit("motion.py: ffmpeg not found on PATH")
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-an", "-i", clip, "-vf", _build_filter(roi), "-f", "null", "-"],
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"motion.py: ffmpeg could not read {clip}:\n{r.stderr.strip()}")
    pts, val = parse(r.stdout)
    if len(val) < 3 or len(val) != len(pts):
        sys.exit(f"motion.py: {clip} has too few video frames to measure motion")
    return pts, val


def arrival_audit(pts, smooth, at_t, window=0.4, settle=0.25):
    """Evaluate whether motion genuinely arrived at `at_t` (active inside [at_t - window, at_t]) and settled in (at_t, at_t + settle]."""
    clip_end = round(float(pts[-1]), 3) if pts else 0.0
    if not pts or at_t - window > pts[-1] + 1e-6:
        return {
            "at": round(float(at_t), 3),
            "window": round(float(window), 3),
            "settle_window": round(float(settle), 3),
            "clip_end": clip_end,
            "move_max": 0.0,
            "move_mean": 0.0,
            "settle_mean": None,
            "arrived": False,
            "settled": None,
            "verdict": "out_of_range",
        }
    move_vals = [v for t, v in zip(pts, smooth) if at_t - window - 1e-6 <= t <= at_t + 1e-6]
    settle_vals = [v for t, v in zip(pts, smooth) if at_t + 1e-6 < t <= at_t + settle + 1e-6]
    move_max = round(max(move_vals), 3) if move_vals else 0.0
    move_mean = round(statistics.mean(move_vals), 3) if move_vals else 0.0
    settle_mean = round(statistics.mean(settle_vals), 3) if settle_vals else None
    arrived = move_max >= 0.35
    if not arrived:
        verdict = "no_motion_at_target"
        settled = False
    elif settle_mean is None:
        verdict = "arrived_no_tail"
        settled = None
    elif settle_mean <= max(0.35, 0.35 * move_max):
        verdict = "arrived_and_settled"
        settled = True
    else:
        verdict = "still_moving_after_land"
        settled = False
    return {
        "at": round(float(at_t), 3),
        "window": round(float(window), 3),
        "settle_window": round(float(settle), 3),
        "clip_end": clip_end,
        "move_max": move_max,
        "move_mean": move_mean,
        "settle_mean": settle_mean,
        "arrived": arrived,
        "settled": settled,
        "verdict": verdict,
    }


def summarize(pts, val):
    n = len(val)
    med = [statistics.median(val[max(0, i - K // 2):i + K // 2 + 1]) for i in range(n)]
    smooth = [statistics.mean(med[max(0, i - K // 2):i + K // 2 + 1]) for i in range(n)]
    p75 = sorted(val)[int(0.75 * (n - 1))]
    dups = [i + 1 for i in range(1, n - 1) if val[i] < 0.15 * p75 and val[i - 1] > 0.5 * p75 and val[i + 1] > 0.5 * p75]
    top = max(smooth)
    res = {"frames": n + 1, "motion_p75": round(p75, 3)}
    if top < 1e-3:   # nothing moves: the argmax of a flat-zero curve would be frame 1
        res.update(peak_frame_smoothed=None, peak_t_smoothed=None, peak_window_frames=None, peak_prominence=None)
    else:
        # the top of a smooth move is flat and noisy, so take the middle of the run of frames within 90 % of the maximum
        lo = hi = max(range(n), key=smooth.__getitem__)
        while lo > 0 and smooth[lo - 1] >= 0.9 * top:
            lo -= 1
        while hi < n - 1 and smooth[hi + 1] >= 0.9 * top:
            hi += 1
        mid = (lo + hi) // 2
        res.update(peak_frame_smoothed=mid + 1, peak_t_smoothed=pts[mid], peak_window_frames=[lo + 1, hi + 1],
                   peak_prominence=round(top / max(statistics.median(smooth), 1e-3), 2))
    res["duplicate_frames_inside_motion"] = dups
    return smooth, res


def main():
    ap = argparse.ArgumentParser(description="motion energy, peak frame, ROI arrival check and repeated frames of a clip")
    ap.add_argument("clip")
    ap.add_argument("--out", help="write the whole curve as JSON")
    ap.add_argument("--roi", help="crop region x,y,w,h (normalized 0..1 or pixels) before measuring motion")
    ap.add_argument("--at", type=float, help="check arrival & settle around this arrival timestamp (s)")
    ap.add_argument("--window", type=float, default=0.4, help="pre-arrival motion window (s, default 0.4)")
    ap.add_argument("--settle", type=float, default=0.25, help="post-arrival settle window (s, default 0.25)")
    args = ap.parse_args()
    roi = None
    if args.roi:
        try:
            roi = parse_roi(args.roi)
        except ValueError as e:
            sys.exit(f"motion.py: {e}")
    if args.out and not os.path.isdir(os.path.dirname(os.path.abspath(args.out))):
        sys.exit(f"motion.py: the folder for --out does not exist: {os.path.dirname(os.path.abspath(args.out))}")
    pts, val = energy(args.clip, roi=roi)
    smooth, res = summarize(pts, val)
    if roi is not None:
        res["roi"] = {"x": roi[0], "y": roi[1], "w": roi[2], "h": roi[3], "normalized": roi[4]}
    if args.at is not None:
        if args.at != args.at or args.at in (float("inf"), float("-inf")) or args.at < 0:
            sys.exit("motion.py: --at must be a finite number >= 0")
        if args.window != args.window or args.window in (float("inf"), float("-inf")) or args.window <= 0:
            sys.exit("motion.py: --window must be a finite number > 0")
        if args.settle != args.settle or args.settle in (float("inf"), float("-inf")) or args.settle < 0:
            sys.exit("motion.py: --settle must be a finite number >= 0")
        res["arrival"] = arrival_audit(pts, smooth, args.at, window=args.window, settle=args.settle)
    print(json.dumps(res))
    if args.out:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump({"pts": pts, "energy": val, "energy_smoothed": smooth, **res}, fh)


if __name__ == "__main__":
    main()
