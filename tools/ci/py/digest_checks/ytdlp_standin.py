import json, os, re, shutil, subprocess, sys
a = sys.argv[1:]; t = os.environ["FAKE_DIR"]
out = a[a.index("-o") + 1] if "-o" in a else None
open(f"{t}/ytdlp.log", "a").write(" ".join(a) + "\n")
if "--no-cookies" not in a or "--no-cookies-from-browser" not in a or a[-2] != "--":
    sys.exit("ERROR: called without --no-cookies --no-cookies-from-browser, or the URL not after --")
if "-J" in a:
    print(json.dumps({"id": "AAAAAAAAAA1", "title": "The Doppler effect, slowed down", "duration": 150, "language": "en", "subtitles": {"danmaku": [{"ext": "xml"}]},
                      "automatic_captions": {"en-orig": [{"ext": "vtt"}], "en": [{"ext": "vtt"}], "zh-Hans": [{"ext": "vtt"}]}}))
elif "--skip-download" in a:
    lang = a[a.index("--sub-langs") + 1]
    shutil.copy(f"{t}/track.vtt", out.replace("%(ext)s", f"{lang}.vtt"))
elif "--download-sections" in a:
    x, y = re.fullmatch(r"\*([\d.]+)-([\d.]+)", a[a.index("--download-sections") + 1]).groups()
    open(f"{t}/sections.log", "a").write(f"{x}-{y}\n")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", x, "-to", y, "-i", f"{t}/talk.mp4", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "12", "-an", out.replace("%(ext)s", "mp4")], check=True)
elif "-f" in a and "/audio." in out:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{t}/talk.mp4", "-vn", "-c:a", "copy", out.replace("%(ext)s", "m4a")], check=True)
elif "-f" in a and "/video." in out:
    shutil.copy(f"{t}/talk.mp4", out.replace("%(ext)s", "mp4"))
else:
    sys.exit("the stand-in yt-dlp got: " + " ".join(a))
