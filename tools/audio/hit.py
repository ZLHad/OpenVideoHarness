"""Where a sound hits: the middle of its loudest 50 ms, in seconds from its first sample. Stdlib only, so the sound library's
commands (bin/vh sound add, sfx pick: tools/audio/library.py, plain python3) and the placer (tools/audio/sfx.py, which
lands a swell's hit and a recording's on the event's t) measure it the same way.

usage: python3 tools/audio/hit.py <sound file …>     each file's hit point in ms, a line each

loudest_middle(x, sr): x a sequence of samples (a numpy array too: the same sums, done at once); a sound no longer than
the window: half its length. Of equal windows (within TIE of the loudest, so a steady tone or a flat noise does not land
on rounding noise) the first. of_file(path): the file decoded as sfx.read decodes it (ffmpeg, 48 kHz, 32-bit float, the
channels averaged), read as it streams, one window held at a time (a long ambience takes seconds, not memory), → seconds.
ms(seconds): the whole milliseconds a record keeps.
"""
import array, json, subprocess, sys

SR = 48000
WINDOW = 0.05   # seconds: the loudest stretch of this length (its sum of squares) holds the hit
TIE = 1e-9      # windows within this share of the loudest are equal: the first of them is taken
CHUNK = 1 << 16   # frames read from ffmpeg at a time


class Loudest:
    """The loudest WINDOW of samples fed in order (feed(), then where()): a running sum of squares over a ring of the last
    window's squares."""

    def __init__(self, sr=SR):
        self.sr, self.w = sr, int(WINDOW * sr)
        self.ring, self.n, self.s = array.array("d", [0.0]) * max(1, self.w), 0, 0.0
        self.best, self.at = -1.0, 0

    def feed(self, samples):
        ring, w, n, s, best, at = self.ring, self.w, self.n, self.s, self.best, self.at
        for v in samples:
            q = float(v) * float(v)
            k = n % w
            s += q - ring[k]
            ring[k] = q
            n += 1
            if n >= w and s > best * (1 + TIE):   # the window that ends here, [n - w, n): the first of equals stays
                best, at = s, n - w
            elif n >= w and s > best:
                best = s
        self.n, self.s, self.best, self.at = n, s, best, at

    def where(self):
        if self.n <= self.w:
            return self.n / 2 / self.sr
        return (self.at + self.w / 2) / self.sr


def loudest_middle(x, sr=SR):
    """Seconds from the first sample to the middle of the loudest WINDOW of x (the first of equals)."""
    w, n = int(WINDOW * sr), len(x)
    if n <= w:
        return n / 2 / sr
    if hasattr(x, "dtype"):   # numpy: every window's sum of squares in float64 at once
        import numpy as np
        c = np.concatenate([[0.0], np.cumsum(np.asarray(x, np.float64) ** 2)])
        d = c[w:] - c[:-w]
        return (int(np.argmax(d >= d.max() / (1 + TIE))) + w / 2) / sr
    L = Loudest(sr)
    L.feed(x)
    return L.where()


def of_file(path, sr=SR):
    """The file's hit point in seconds. OSError, subprocess.CalledProcessError or ValueError (no audio stream, or nothing
    decoded): it could not be measured."""
    pr = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels", "-of", "json", str(path)],
                        capture_output=True, text=True, check=True)
    streams = json.loads(pr.stdout or "{}").get("streams") or []
    if not streams or not int(streams[0].get("channels") or 0):
        raise ValueError(f"{path}: no audio stream")
    ch = int(streams[0]["channels"])
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-nostdin", "-i", str(path), "-map", "0:a:0", "-ar", str(sr), "-f", "f32le", "-acodec", "pcm_f32le", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    L, frame, rest = Loudest(sr), 4 * ch, b""
    while True:
        buf = p.stdout.read(CHUNK * frame)
        if not buf:
            break
        buf, cut = rest + buf, (len(rest) + len(buf)) // frame * frame
        rest = buf[cut:]
        a = array.array("f")
        a.frombytes(buf[:cut])
        if sys.byteorder != "little":
            a.byteswap()
        L.feed(a if ch == 1 else (sum(float(a[i + j]) for j in range(ch)) / ch for i in range(0, len(a), ch)))
    err = p.stderr.read()
    if p.wait():
        raise subprocess.CalledProcessError(p.returncode, "ffmpeg", stderr=err)
    if not L.n:
        raise ValueError(f"{path}: nothing decoded")
    return L.where()


def ms(seconds):
    return int(round(seconds * 1000))


if __name__ == "__main__":
    if not sys.argv[1:] or sys.argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        sys.exit(0 if sys.argv[1:] else 2)
    for f in sys.argv[1:]:
        print(f"{ms(of_file(f))}\t{f}")
