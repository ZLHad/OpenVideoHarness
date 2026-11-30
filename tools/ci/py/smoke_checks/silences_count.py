import subprocess, sys
import numpy as np
raw = subprocess.run(["ffmpeg", "-v", "error", "-i", sys.argv[1], "-f", "f32le", "-ac", "2", "-ar", "48000", "-"], capture_output=True, check=True).stdout
q = (np.abs(np.frombuffer(raw, "<f4").reshape(-1, 2)).max(1) < 1e-3).astype(np.int8); d = np.diff(np.concatenate([[0], q, [0]]))
print(int(((np.flatnonzero(d == -1) - np.flatnonzero(d == 1)) >= 960).sum()))
