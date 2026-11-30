import subprocess, sys
from pathlib import Path
sys.path.insert(0, "tools")
from assets import footage
d, bad = Path(sys.argv[1]), []
p = footage.probe(d / "orig.mkv")
try:
    footage.conform_argv(d / "orig.mkv", d / "x.mp4", p)
    bad.append("HDR footage without --tonemap was conformed")
except footage.Failed:
    pass
argv = footage.conform_argv(d / "orig.mkv", d / "x.mp4", p, "hable")[0]
vf = argv[argv.index("-vf") + 1]
sc = vf[vf.index(",scale="):]
if "tonemap=hable" not in vf or "in_color_matrix=bt709:in_range=tv" not in sc:
    bad.append(f"the scale after the tone map: {sc[:160]}")
zs = " zscale " in subprocess.run(["ffmpeg", "-hide_banner", "-filters"], capture_output=True, text=True).stdout
if zs and not bad:
    def yuv(path, vf=None):   # the middle pixel's Y, U, V
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path)] + (["-vf", vf] if vf else []) + ["-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "yuv444p", "-"],
                             capture_output=True, check=True).stdout
        n = len(raw) // 3; c = n // 2 + 160
        return raw[c], raw[n + c], raw[2 * n + c]
    ref = yuv(d / "orig.mkv", vf[:vf.index(",scale=")])
    footage.conform(d, d / "orig.mkv", "hable")
    got = yuv(d / "clip.mp4")
    if max(abs(x - y) for x, y in zip(ref, got)) > 2:
        bad.append(f"tone-mapped pixels: the clip has YUV {got}, the tone map {ref}")
print("\n".join(bad) if bad else ("compared" if zs else "")); sys.exit(1 if bad else 0)
