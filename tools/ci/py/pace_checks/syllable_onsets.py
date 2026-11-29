import subprocess, numpy as np
def onsets(wav, sr=22050):
    y = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"],
                                     check=True, capture_output=True).stdout, "<f4")
    hop = sr // 100; n = len(y) // hop
    on = 10 * np.log10(np.mean(y[: n * hop].reshape(n, hop) ** 2, 1) + 1e-18) > -40
    up, down = (np.flatnonzero(np.diff(on.astype(int)) == 1) + 1) * 0.01, (np.flatnonzero(np.diff(on.astype(int)) == -1) + 1) * 0.01
    return up, np.array([up[0]] + [u - d for u, d in zip(up[1:], down)]), on
