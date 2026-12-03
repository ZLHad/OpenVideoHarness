"""Subtitles shorter than it takes to read them: the film's subtitle tracks and the SRT files beside it.

usage: python3 tools/subcheck.py <video> [more.srt …] [--json f]      (bin/vh check runs it on the video it checks;
       --json f: the sources and their short entries in a file, for its record)

Each subtitle must show for at least readcheck's subtitle rule: 1.8 s, or its characters at 9 a second for Chinese
(half-width characters count half) and 20 a second otherwise, whichever is longer (tools/readcheck.py, subtitle_check).
Where the subtitles come from: the video's own subtitle tracks (an MP4's mov_text, read with ffmpeg), and the .srt files
in the video's folder whose name starts with the video's (film.zh.srt beside film.mp4), plus any given; an .srt with the
same entries as a track is that track, listed once. Times as SRT writes them (00:01:02,500) or without the hours
(01:02.500). Captions burned into the picture are not here: bin/vh readcheck <project> judges those.
Prints one line per source, and the short entries (the 12 shortest). Exit: 0 none short · 1 some short · 2 no video ·
3 could not read them (the error).
"""
import json, re, subprocess, sys
from pathlib import Path
import platform_env
from readcheck import subtitle_check

def ts(x):
    parts = x.strip().replace(",", ".").split(":")
    return sum(float(p) * 60 ** k for k, p in enumerate(reversed(parts)))

TIME = r"((?:\d+:)?\d+:\d+[,.]\d+)"

def parse(srt):
    out = []
    for b in re.split(r"\r?\n\s*\r?\n", srt.lstrip("\ufeff").strip()):
        m = re.search(TIME + r"\s*-->\s*" + TIME, b)
        if not m: continue
        text = " ".join(l.strip() for l in b[m.end():].strip().splitlines() if l.strip())
        text = re.sub(r"<[^>]+>|\{\\[^}]*\}", "", text)
        if text: out.append((ts(m.group(1)), ts(m.group(2)), text))
    return out

def tracks(video):
    ffprobe = platform_env.resolve_exe("ffprobe", "OVH_FFPROBE")
    ffmpeg = platform_env.resolve_exe("ffmpeg", "OVH_FFMPEG")
    r = subprocess.run([ffprobe, "-v", "error", "-select_streams", "s", "-show_entries", "stream=index:stream_tags=language", "-of", "csv=p=0", str(video)],
                       capture_output=True, text=True)
    out = []
    for k, line in enumerate(l for l in r.stdout.splitlines() if l.strip()):
        lang = (line.split(",") + [""])[1] or "und"
        x = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-i", str(video), "-map", f"0:s:{k}", "-f", "srt", "-"], capture_output=True, text=True)
        if x.returncode == 0: out.append((f"track {k + 1} ({lang})", parse(x.stdout)))
    return out

def main():
    args, jpath = list(sys.argv[1:]), None
    if "--json" in args:
        i = args.index("--json"); jpath = args[i + 1] if i + 1 < len(args) else None; del args[i:i + 2]
    if not args:
        sys.exit("usage: python3 tools/subcheck.py <video> [more.srt …] [--json f]")
    video = Path(args[0])
    if not video.is_file():
        print(f"subcheck: no such file {video}", file=sys.stderr); sys.exit(2)
    sources = tracks(video)
    srts = [p for p in sorted(video.parent.glob("*.srt")) if p.name.startswith(video.stem)] + [Path(p) for p in args[1:]]
    for p in dict.fromkeys(srts):
        try: items = parse(p.read_text(encoding="utf-8", errors="replace"))
        except OSError: continue
        key = [(round(a, 2), round(b, 2), t) for a, b, t in items]
        if any(key == [(round(a, 2), round(b, 2), t) for a, b, t in its] for _, its in sources):
            continue   # the same entries as a track: it is that track
        sources.append((p.name, items))
    rec = []
    if not sources:
        save(jpath, rec)
        print("subtitles: none in the video or beside it (captions burned into the picture: bin/vh readcheck <project>)"); sys.exit(0)
    bad = 0
    for name, items in sources:
        short = []
        for a, b, text in items:
            need, rate, limit = subtitle_check(text, b - a)
            if b - a < need - 1e-3: short.append((b - a, need, a, text))
        bad += bool(short)
        rec.append({"name": name, "entries": len(items), "short": [{"t": round(a, 3), "t1": round(a + d, 3), "need": round(need, 3), "text": text[:80]}
                                                                    for d, need, a, text in sorted(short, key=lambda x: x[2])]})
        if not short:
            print(f"subtitles · {name}: {len(items)} entries, each on screen long enough to read (1.8 s, or 9 Chinese / 20 other characters a second)")
            continue
        print(f"subtitles · {name}: {len(short)} of {len(items)} entries are shorter than it takes to read them (1.8 s, or 9 Chinese / 20 other characters a second):")
        for d, need, a, text in sorted(short)[:12]:
            m, s = divmod(a, 60)
            print(f"    {int(m)}:{s:06.3f}  {d:.2f} s, needs {need:.2f} s  {text[:40]}")
        if len(short) > 12: print(f"    … {len(short) - 12} more")
    save(jpath, rec)
    sys.exit(1 if bad else 0)

def save(path, sources):
    if path:
        try: Path(path).write_text(json.dumps({"sources": sources}, ensure_ascii=False), encoding="utf-8")
        except OSError as e: print(f"subcheck: could not write {path} ({e.strerror or e})", file=sys.stderr)

if __name__ == "__main__":
    try:
        main()
    except Exception as e:   # not "some are short": bin/vh check says the check failed
        print(f"subcheck: {type(e).__name__}: {e}", file=sys.stderr); sys.exit(3)
