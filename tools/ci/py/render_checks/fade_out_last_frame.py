import glob, subprocess, sys
fs = sorted(glob.glob(sys.argv[1] + "/*.png"))
top = [max(subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True).stdout) for f in fs]
sys.exit(0 if len(top) == 2 and top[0] > 20 and top[1] == 0 else 1)
