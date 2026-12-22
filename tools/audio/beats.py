"""Beat grid + accents for an external music track → beats.json (feeds bpm/offset in engines, cut timing, SFX and hit placement).

usage (via bin/vh beats): python tools/audio/beats.py <audio> [out.json] [--no-drums] [--lift-window 2.0] [--lift-dip 6]
                          python tools/audio/beats.py <audio> [grid.beats.json] --check [--png f.png]
--check: is the grid on the beat? A tracker can lock onto the off-beat, and it shows only under 120 Hz, where the kick
is. The kicks (below) are placed within the grid's beats; their circular mean says where they fall (0 on the beat, 0.5
halfway) and its strength how much they agree. Half a beat off: "locked to the off-beat", with the offset to shift by;
another steady offset: by how much; kicks that agree on nothing (or under 8 of them): nothing to say. Exit 1 when the
grid is off (usable as a gate), 0 otherwise. A grid file given (an outside track's, bin/vh music's own) is the one
checked; without one, the track's own is tracked first. --png: eight bars from the first downbeat, the track under
120 Hz with the grid (beats grey, downbeats dark) and the kicks (red) over it, to see what the numbers say.
Output: {"bpm","offset","beats":[s…],"downbeats":[s…],"duration","note",
         "source_kind":"analyzed","snap_mode":"beats",
         "sections":[{"name","start","end","energy_db","mood"}…],     structural energy arc
         "hits":[{"t","strength"}…],                                   every onset peak (any instrument)
         "kick":[{"t","strength"}…], "snare":[{"t","strength"}…],      drums only (omitted with --no-drums)
         "lifts":[{"t","dip","depth_db","rise_db","strength","on"}…]}  candidate "breath, then the hit" points
lifts: a downbeat or a strong accent (strength ≥ 0.5) that comes within --lift-window s (2.0) after a dip in the track's
level — the 100 ms level falls at least --lift-dip dB (6) under the median of the 4 s before it — and lands at least
1.5 × that above the dip. t is the accent's own time (so as exact as the beat or hit it is), dip where the level is lowest,
strength 0..1 from the depth, the rise and the accent's strength; one per dip (the first accent after it). Candidates
only, for a person or the project to pick from: where a hero hit, a title or a cut could land (tools/audio/README.md).
strength is 0..1 relative to the track's own strong hits (1 = at or above the 90th percentile), for scaling accents.
kick/snare: percussive part of the track (librosa HPSS) → zero-phase band split → onset = sharpest rise of a trailing
energy window. Low band 40–150 Hz = kick; mid/high 1.2–5 kHz = snare/clap, kept only if noise-like (spectral flatness),
so hats (above the band) and pitched plucks drop out. Timing on synthetic loops with known hits: ~0–3 ms mean, ≤ 25 ms max
(playbook/04-audio.md); design for ±1 frame (33 ms at 30 fps). Limits: a plucked bass in the kick register reads as kick,
toms as kick, very soft ghost notes can be missed — check against the beat grid before hard-cutting.
downbeats assume 4/4 and start on the first detected beat — check them against the music and shift if needed.
On calm music the detected BPM is an imposed metronome; don't hard-cut to it (see playbook/04-audio.md).
For higher-accuracy downbeats use beat_this (CPJKU) instead.
"""
import json, sys, warnings
from pathlib import Path
import numpy as np
from scipy.signal import butter, sosfiltfilt
try:
    import librosa  # provided by `uv run --with librosa` (with numpy + scipy)
except ImportError:  # lifts() needs only numpy: tools/ci.sh tests it without librosa
    librosa = None

HOP = 128                                                  # accent frames: 5.8 ms at 22.05 kHz
DRUMS = {"kick": (40, 150, .020), "snare": (1200, 5000, .010)}   # band (Hz) and trailing energy window (s)

def rel(v):  # strengths relative to the strong hits (90th percentile), so one huge impact doesn't flatten the rest
    return np.minimum(1, v / (np.percentile(v, 90) or 1)) if len(v) else v

def hits(y, sr):
    env = librosa.onset.onset_strength(y=y, sr=sr, hop_length=HOP, n_fft=1024)
    fr = librosa.onset.onset_detect(onset_envelope=env, sr=sr, hop_length=HOP, units="frames")
    return [{"t": round(float(f * HOP / sr), 3), "strength": round(float(s), 3)} for f, s in zip(fr, rel(env[fr]))]

def flatness(x, i, lo, hi, sr, n=1024):  # geometric / arithmetic mean power in the band just after an onset (noise ≈ 0.5+)
    X = np.abs(np.fft.rfft(np.pad(x[i:i + n], (0, max(0, i + n - len(x)))) * np.hanning(n))) ** 2 + 1e-12
    f = np.fft.rfftfreq(n, 1 / sr); B = X[(f >= lo) & (f < hi)]
    return float(np.exp(np.log(B).mean()) / B.mean())

def drums(y, sr):
    if len(y) <= 27:
        return {name: [] for name in DRUMS}
    yp = librosa.effects.percussive(y, margin=3.0); k = lambda s: max(1, int(s * sr / HOP)); out = {}
    if len(yp) <= 27:
        return {name: [] for name in DRUMS}
    for name, (lo, hi, win) in DRUMS.items():
        x = sosfiltfilt(butter(4, [lo, hi], "band", fs=sr, output="sos"), yp)
        c = np.concatenate([[0], np.cumsum(x ** 2)]); w = int(win * sr); n = np.arange(0, len(x), HOP)
        e = (c[n + 1] - c[np.maximum(0, n + 1 - w)]) / w                       # trailing window: rises AT the onset
        if not len(e):
            out[name] = []
            continue
        L = 10 * np.log10(e + e.max() * 1e-3 + 1e-20)                            # dB above a −30 dB floor
        rise = np.concatenate([[0], np.maximum(0, L[2:] - L[:-2]), [0]]); rise /= rise.max() or 1
        fr = librosa.util.peak_pick(rise, pre_max=k(.03), post_max=k(.03) + 1, pre_avg=k(.1), post_avg=k(.1) + 1, delta=.1, wait=k(.06))
        fr = [f for f in fr if rise[f] >= .3 and (name == "kick" or flatness(yp, f * HOP, lo, hi, sr) >= .35)]
        amp = np.sqrt(np.array([e[f:f + k(.05)].max() for f in fr]))
        out[name] = [{"t": round(float(f * HOP / sr), 3), "strength": round(float(s), 3)} for f, s in zip(fr, rel(amp))]
    return out

LIFT = {"window": 2.0, "dip": 6.0}                          # s before the accent the dip may be in; dB under what came before

def level(y, sr, win=0.1, hop=0.01):
    """The track's level (dB) every hop s, each a centred win s mean of the power."""
    c = np.concatenate([[0.0], np.cumsum(np.asarray(y, float) ** 2)]); h, w = int(hop * sr), int(win * sr)
    n = np.arange(0, len(y), h); lo, hi = np.maximum(n - w // 2, 0), np.minimum(n + w // 2, len(y))
    return 10 * np.log10((c[hi] - c[lo]) / np.maximum(hi - lo, 1) + 1e-10)

def lifts(y, sr, events, window=LIFT["window"], dip_db=LIFT["dip"]):
    """Candidate lifts: an accent (events: [{"t","strength","on"}]) soon after a dip in the level → see the module doc."""
    H = 0.01; L = level(y, sr, hop=H); at = lambda t: min(max(int(round(t / H)), 0), len(L))
    out, used = [], set()
    for ev in sorted(events, key=lambda e: e["t"]):
        t = ev["t"]; a, b = at(t - window), at(t - 0.05)
        if b - a < 5:
            continue
        k = a + int(np.argmin(L[a:b]))
        ctx = L[at(k * H - 4.0):at(k * H - 0.25)]             # what came before the dip
        if k in used or len(ctx) < 25:                        # one per dip; a quiet opening is an intro, not a breath
            continue
        depth, rise = float(np.median(ctx) - L[k]), float(L[at(t):max(at(t + 0.3), at(t) + 1)].max() - L[k])
        if depth < dip_db or rise < 1.5 * dip_db:
            continue
        used.add(k)
        s = ev.get("strength", 1.0) * (0.5 * min(1.0, depth / (3 * dip_db)) + 0.5 * min(1.0, rise / (4 * dip_db)))
        out.append({"t": round(t, 3), "dip": round(k * H, 3), "depth_db": round(depth, 1), "rise_db": round(rise, 1),
                    "strength": round(s, 3), "on": ev.get("on", [])})
    return out

def sections(y, sr, downbeats=None, min_sec=3.0, max_sections=6):
    """Structural energy-arc sections for an external music track (numpy only: works without librosa).
    Returns [{"name", "start", "end", "energy_db", "mood"}] covering [0, duration]."""
    dur = round(len(y) / sr, 3) if sr and len(y) else 0.0
    if dur <= 0.0:
        return []
    hop = 0.25
    L = level(y, sr, win=1.0, hop=hop)
    if len(L) == 0:
        return [{"name": "main", "start": 0.0, "end": dur, "energy_db": -60.0, "mood": "steady"}]
    if dur < 2.0 * min_sec or len(L) < 8:
        med = round(float(np.median(L)), 1)
        return [{"name": "main", "start": 0.0, "end": dur, "energy_db": med, "mood": "steady"}]
    # Step-contrast novelty between a trailing and leading window (2.5 s each)
    hw = max(3, min(int(round(2.5 / hop)), len(L) // 4))
    novelty = np.zeros(len(L), dtype=float)
    for i in range(hw, len(L) - hw):
        left = float(np.median(L[i - hw:i]))
        right = float(np.median(L[i:i + hw]))
        novelty[i] = abs(right - left)
    # Pick non-overlapping local peaks separated by >= min_sec with meaningful energy shift (>= 3.0 dB)
    min_gap = max(1, int(round(min_sec / hop)))
    cand = []
    for i in range(min_gap, len(L) - min_gap):
        if novelty[i] < 3.0:
            continue
        w0, w1 = max(0, i - min_gap // 2), min(len(L), i + min_gap // 2 + 1)
        if novelty[i] >= float(np.max(novelty[w0:w1])) - 1e-9:
            cand.append((novelty[i], i))
    cand.sort(key=lambda x: (-x[0], x[1]))
    chosen = []
    for _score, idx in cand:
        if len(chosen) >= max_sections - 1:
            break
        if all(abs(idx - c) >= min_gap for c in chosen):
            chosen.append(idx)
    chosen.sort()
    downs = sorted(float(d) for d in (downbeats or []) if isinstance(d, (int, float)) and 0.0 < d < dur)
    bounds = [0.0]
    for idx in chosen:
        t = idx * hop
        if downs:
            near = min(downs, key=lambda d: abs(d - t))
            if abs(near - t) <= 0.65 and near - bounds[-1] >= min_sec * 0.75 and dur - near >= min_sec * 0.75:
                t = near
        t = round(t, 3)
        if t - bounds[-1] >= min_sec * 0.6 and dur - t >= min_sec * 0.6:
            bounds.append(t)
    bounds.append(dur)
    # Measure per-section median energy and assign honest structural names + moods
    raw_secs = []
    for a, b in zip(bounds[:-1], bounds[1:]):
        ia, ib = int(round(a / hop)), max(int(round(a / hop)) + 1, int(round(b / hop)))
        seg_l = L[min(ia, len(L) - 1):min(ib, len(L))]
        e_db = round(float(np.median(seg_l)) if len(seg_l) else -60.0, 1)
        raw_secs.append({"start": round(a, 3), "end": round(b, 3), "energy_db": e_db})
    overall_med = float(np.median([s["energy_db"] for s in raw_secs]))
    max_e = max(s["energy_db"] for s in raw_secs)
    min_e = min(s["energy_db"] for s in raw_secs)
    spread = max_e - min_e
    used_names = {}
    out = []
    n_secs = len(raw_secs)
    for i, s in enumerate(raw_secs):
        rel_db = s["energy_db"] - overall_med
        prev_e = raw_secs[i - 1]["energy_db"] if i > 0 else s["energy_db"]
        next_e = raw_secs[i + 1]["energy_db"] if i + 1 < n_secs else s["energy_db"]
        if n_secs == 1:
            base, mood = "main", "steady"
        elif i == 0 and (rel_db <= -2.0 or next_e - s["energy_db"] >= 3.0):
            base, mood = "intro", "calm"
        elif i == n_secs - 1 and (rel_db <= -2.0 or prev_e - s["energy_db"] >= 3.0):
            base, mood = "outro", "calm"
        elif spread >= 3.0 and abs(s["energy_db"] - max_e) < 0.8 and (rel_db >= 1.5 or s["energy_db"] - min_e >= 3.5):
            base, mood = "climax", "energetic"
        elif rel_db <= -2.5:
            base, mood = "break", "calm"
        elif next_e - s["energy_db"] >= 2.5 and i + 1 < n_secs:
            base, mood = "build", "rising"
        elif rel_db >= 1.5:
            base, mood = "drive", "energetic"
        else:
            base, mood = "groove", "steady"
        cnt = used_names.get(base, 0) + 1
        used_names[base] = cnt
        name = base if cnt == 1 else f"{base}_{cnt}"
        out.append({"name": name, "start": s["start"], "end": s["end"], "energy_db": s["energy_db"], "mood": mood})
    return out


def accents(res, floor=0.5):
    """Downbeats and strong hits / kicks / snares, merged within 50 ms: the events a lift can land on."""
    ev = [{"t": t, "strength": 0.5, "on": ["downbeat"]} for t in res.get("downbeats", [])]
    ev += [{"t": h["t"], "strength": h["strength"], "on": [k]} for k in ("hits", "kick", "snare") for h in res.get(k, []) if h["strength"] >= floor]
    out = []
    for e in sorted(ev, key=lambda e: e["t"]):
        if out and e["t"] - out[-1]["t"] <= 0.05:
            m = out[-1]; m["on"] = sorted(set(m["on"]) | set(e["on"]))
            if e["strength"] > m["strength"]:                 # the time of the strongest one (an onset over the beat grid's)
                m["t"], m["strength"] = e["t"], e["strength"]
        else:
            out.append(dict(e))
    return out

def offbeat(kicks, beats):
    """(phase, strength, n): the circular mean of where the kicks fall within the grid's beats (0 on the beat, 0.5 halfway),
    its mean resultant length (1: every kick at that phase, 0: anywhere) and how many kicks lay inside the grid. Numpy
    only (tools/ci.sh tests it without librosa)."""
    b = np.asarray(sorted(float(x) for x in beats))
    k = np.asarray([float(x) for x in kicks])
    if len(b) < 2 or not len(k):
        return 0.0, 0.0, 0
    k = k[(k >= b[0]) & (k < b[-1])]
    if not len(k):
        return 0.0, 0.0, 0
    i = np.searchsorted(b, k, side="right") - 1
    ang = 2 * np.pi * (k - b[i]) / (b[i + 1] - b[i])
    c, s = float(np.cos(ang).mean()), float(np.sin(ang).mean())
    return round((np.arctan2(s, c) / (2 * np.pi)) % 1.0, 3), round(float(np.hypot(c, s)), 3), int(len(k))


def verdict(phase, strength, n, bpm):
    """(off, the line to print) for offbeat()'s numbers."""
    beat = 60.0 / bpm if bpm else 0.5
    d = phase if phase <= 0.5 else phase - 1.0                   # −0.5 … 0.5 of a beat, signed
    head = f"{n} kicks, {d:+.2f} of a beat from the grid (strength {strength:.2f})"
    if n < 8 or strength < 0.3:
        return False, f"check: {head}: too few or too scattered to say (a track without a steady kick)"
    if abs(abs(d) - 0.5) <= 0.12:
        return True, (f"check: {head}: the grid is locked to the off-beat. Shift it by half a beat ({beat / 2:.3f} s): "
                      "offset, every beat and downbeat; then check again")
    if abs(d) > 0.12:
        return True, f"check: {head}: the grid sits {d:+.2f} of a beat from the kicks ({d * beat:+.3f} s): shift it by that much, then check again"
    return False, f"check: {head}: on the beat"


def picture(y, sr, res, kicks, dest):
    """Eight bars from the first downbeat: the track under 120 Hz, the grid and the kicks."""
    from PIL import Image, ImageDraw
    if len(y) > 27:
        sos = butter(4, 120, btype="low", fs=sr, output="sos")
        low = sosfiltfilt(sos, y)
    else:
        low = np.asarray(y, float)
    downs = res.get("downbeats") or res.get("beats") or [0.0]
    t0 = float(downs[0])
    bar = 4 * 60.0 / res["bpm"] if res.get("bpm") else 2.0
    t1 = min(len(y) / sr, t0 + 8 * bar)
    W, H = 1600, 360
    img = Image.new("RGB", (W, H), (250, 250, 248))
    d = ImageDraw.Draw(img)
    seg = low[int(t0 * sr):int(t1 * sr)]
    if len(seg):
        peak = float(np.max(np.abs(seg))) or 1.0
        cols = np.array_split(seg, W)
        for xpx, c in enumerate(cols):
            if len(c):
                d.line([xpx, H / 2 - c.max() / peak * (H / 2 - 20), xpx, H / 2 - c.min() / peak * (H / 2 - 20)], fill=(60, 90, 160))
    xt = lambda t: int((t - t0) / max(t1 - t0, 1e-9) * (W - 1))   # noqa: E731
    for t in res.get("beats") or []:
        if t0 <= t <= t1:
            d.line([xt(t), 0, xt(t), H], fill=(180, 180, 180))
    for t in downs:
        if t0 <= t <= t1:
            d.line([xt(t), 0, xt(t), H], fill=(40, 40, 40), width=2)
    for t in kicks:
        if t0 <= t <= t1:
            d.line([xt(t), H - 30, xt(t), H - 4], fill=(220, 30, 60), width=3)
    d.text((6, 6), f"under 120 Hz · grid {res.get('bpm')} bpm (grey beats, dark downbeats) · kicks (red)", fill=(60, 60, 60))
    img.save(dest)


def main():
    for k in ("window", "dip"):                               # --lift-window S, --lift-dip DB
        if f"--lift-{k}" in sys.argv:
            i = sys.argv.index(f"--lift-{k}")
            try:
                LIFT[k] = float(sys.argv[i + 1]); del sys.argv[i:i + 2]
            except (IndexError, ValueError):
                sys.exit(f"--lift-{k} wants a number (default {LIFT[k]:g})")
    png = None
    if "--png" in sys.argv:
        i = sys.argv.index("--png")
        if i + 1 >= len(sys.argv) or sys.argv[i + 1].startswith("--"):
            print("beats: --png wants a file (f.png)", file=sys.stderr); sys.exit(2)
        png = sys.argv[i + 1]; del sys.argv[i:i + 2]
    check = "--check" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    def no(msg): print(f"beats: {msg}", file=sys.stderr); sys.exit(2)   # one line, not a traceback
    if not args: no("which track? usage: bin/vh beats <audio> [out.json] [--no-drums] [--lift-window 2.0] [--lift-dip 6]")
    src = args[0]
    out = Path(args[1]) if len(args) > 1 else Path(src).with_suffix(".beats.json")
    if not Path(src).is_file(): no(f"no such file: {src}")
    grid = None
    if check and len(args) > 1:   # --check with a grid: that grid, read, never written
        try:
            grid = json.loads(out.read_text(encoding="utf-8"))
            assert isinstance(grid, dict) and isinstance(grid.get("beats"), list)
        except (OSError, ValueError, AssertionError):
            no(f"{out}: not a beat map (a JSON object with beats)")
    elif not out.parent.is_dir(): no(f"no such folder for the beat map: {out.parent}")
    try:
        with warnings.catch_warnings():   # librosa's "PySoundFile failed. Trying audioread instead" on an mp3 or a bad file
            warnings.simplefilter("ignore"); y, sr = librosa.load(src, sr=22050, mono=True)
    except Exception as e:   # soundfile, audioread and ffmpeg each raise their own kind for a file they cannot decode
        why = str(e).strip().splitlines()[-1] if str(e).strip() else ""
        no(f"{src}: not audio librosa can read ({type(e).__name__}{': ' + why if why else ''})")
    if len(y) == 0:
        no(f"{src}: empty audio")
    if check:
        res = grid
        if res is None:
            tempo, frames = librosa.beat.beat_track(y=y, sr=sr, units="frames")
            beats = [round(float(t), 3) for t in librosa.frames_to_time(frames, sr=sr)]
            res = {"bpm": round(float(tempo[0] if hasattr(tempo, "__len__") else tempo), 2), "beats": beats, "downbeats": beats[::4]}
        kicks = [k["t"] for k in drums(y, sr)["kick"]]
        off, line = verdict(*offbeat(kicks, res["beats"]), res.get("bpm") or 0)
        print(line)
        if png:
            picture(y, sr, res, kicks, png); print(f"  picture: {png}")
        sys.exit(1 if off else 0)
    tempo, frames = librosa.beat.beat_track(y=y, sr=sr, units="frames")
    beats = [round(float(t), 3) for t in librosa.frames_to_time(frames, sr=sr)]
    bpm = round(float(tempo[0] if hasattr(tempo, "__len__") else tempo), 2)
    res = {"bpm": bpm, "offset": beats[0] if beats else 0.0, "beats": beats, "downbeats": beats[::4],
           "duration": round(len(y) / sr, 3), "source_kind": "analyzed", "snap_mode": "beats",
           "note": "downbeats assume 4/4 from the first beat; verify by ear and shift if needed"}
    res["sections"] = sections(y, sr, res["downbeats"])
    res["hits"] = hits(y, sr)
    if "--no-drums" not in sys.argv: res.update(drums(y, sr))
    res["lifts"] = lifts(y, sr, accents(res), LIFT["window"], LIFT["dip"])
    out.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    extra = (f"  kick {len(res['kick'])}  snare {len(res['snare'])}" if "kick" in res else "") + f"  sections {len(res['sections'])}  lifts {len(res['lifts'])}"
    print(f"bpm {bpm}  offset {res['offset']}s  {len(beats)} beats  {len(res['hits'])} hits{extra} → {out}")

if __name__ == "__main__":
    main()
