import sys
sys.path.insert(0, "tools")
from assets import footage
d = sys.argv[1]
why = {k: footage.unfit(f"{d}/{k}.mp4", footage.probe(f"{d}/{k}.mp4"), footage.video_packets(f"{d}/{k}.mp4")) for k in ("closed", "open", "main")}
ok = why["closed"] == [] and any("open GOPs" in x for x in why["open"]) and len(why["open"]) == 1 and why["main"] == ["h264 Main, not H.264 High"]
print(why); sys.exit(0 if ok else 1)
