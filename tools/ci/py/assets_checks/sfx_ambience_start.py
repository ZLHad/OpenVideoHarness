"""A rain bed whose loudest moment is 1 s in, placed twice (library_checks): an ambience recording starts on its t, and the
same file as a hero lands its loudest moment on t.

usage: sfx_ambience_start.py <bed.wav> <hero.wav>    exit 0 when the bed's peak is at 1 s (placed at t = 0: its first sample
       on 0, nothing cut) and the hero's within a frame of 1.5 s; else it says where they are
"""
import array, sys, wave


def peak(f):
    with wave.open(f, "rb") as w:
        sr, ch = w.getframerate(), w.getnchannels()
        a = array.array("h", w.readframes(w.getnframes()))
    if sys.byteorder != "little":
        a.byteswap()
    m = [abs(a[i]) for i in range(0, len(a), ch)]
    return max(range(len(m)), key=lambda i: m[i]) / sr


bed, hero = peak(sys.argv[1]), peak(sys.argv[2])
if not (abs(bed - 1.0) <= 1 / 30 and abs(hero - 1.5) <= 1 / 30):
    sys.exit(f"the bed's peak at {bed:.4f} s (want 1.0: it starts on t = 0), the hero's at {hero:.4f} s (want 1.5)")
