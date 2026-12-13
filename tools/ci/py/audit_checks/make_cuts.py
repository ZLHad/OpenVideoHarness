"""Makes the cuts bin/vh versions audit is held to: a project at <dir>/p with a film A and its other cuts, built from the same
sources the way bin/vh patch builds a film (the film cut on its keyframes, one GOP encoded again with the same settings,
the parts joined without encoding, the sound put back as it was), and a versions record that says B was patched from A.
Pure ffmpeg; nothing here draws in a browser. Beside them, cuts that do not line up the way a patch keeps them: sound in
PCM with its channels swapped, 40 ms short, or changed before a span; another sound track played first; a picture turned
by its display matrix (only when this ffmpeg can set one: -display_rotation), tagged full range, or shown at uneven times.

usage: python3 make_cuts.py <dir>    → prints the project's path
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

FPS, GOP, SECONDS, SIZE = 30, 10, 4, "320x180"
X264 = ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "20", "-g", str(GOP), "-keyint_min", str(GOP), "-sc_threshold", "0", "-pix_fmt", "yuv420p"]
SRC = f"testsrc2=s={SIZE}:r={FPS}:d={SECONDS}"
BOX = "drawbox=x=120:y=50:w=80:h=80:color=red@1:t=fill"


def ff(*args, cwd):
    subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", *args], check=True, cwd=cwd)


def master(cwd, name, burst=False):
    """A sound: a tone and soft noise, 48 kHz stereo, SECONDS long; burst: 1.40–1.60 s a 1 kHz tone instead."""
    g = (f"sine=frequency=440:sample_rate=48000:duration={SECONDS}[t];anoisesrc=d={SECONDS}:c=pink:a=0.04:r=48000:seed=7[n];"
         "[t][n]amix=inputs=2:normalize=0,aformat=channel_layouts=stereo")
    if burst:
        g += (f",volume=0:enable='between(t,1.4,1.6)'[m];sine=frequency=1000:sample_rate=48000:duration={SECONDS},"
              "volume=0:enable='not(between(t,1.4,1.6))',aformat=channel_layouts=stereo[b];[m][b]amix=inputs=2:normalize=0")
    ff("-filter_complex", g, name, cwd=cwd)


def picture(cwd, name, vf=None):
    ff("-f", "lavfi", "-i", SRC, *(["-vf", vf] if vf else []), *X264, name, cwd=cwd)


def mux(cwd, video, audio, out, *pre):
    ff("-i", video, *pre, "-i", audio, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", out, cwd=cwd)


def regop(cwd, film, out, first, vf):
    """bin/vh patch's way: the film's packets kept, frames first … first+GOP-1 encoded again from the source with vf, the
    parts joined without encoding, the film's sound put back."""
    end = first + GOP
    ff("-i", film, "-map", "0:v:0", "-c", "copy", "-f", "segment", "-segment_frames", f"{first},{end}", "-reset_timestamps", "1", "seg%d.mp4", cwd=cwd)
    ff("-f", "lavfi", "-i", SRC, "-vf", f"{vf},trim=start_frame={first}:end_frame={end},setpts=PTS-STARTPTS", *X264, "rep.mp4", cwd=cwd)
    n = [first, GOP, FPS * SECONDS - end]
    Path(cwd, "list.txt").write_text("".join(f"file '{f}'\nduration {k / FPS:.9f}\n" for f, k in zip(("seg0.mp4", "rep.mp4", "seg2.mp4"), n)))
    ff("-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy", "video.mp4", cwd=cwd)
    mux(cwd, "video.mp4", film, out)
    for f in ("seg0.mp4", "seg1.mp4", "seg2.mp4", "rep.mp4", "list.txt", "video.mp4"):
        Path(cwd, f).unlink(missing_ok=True)


def main(d):
    d = Path(d)
    p, w = d / "p", d / "work"
    for v in ("v1", "v3"):
        (p / "out" / "versions" / v).mkdir(parents=True, exist_ok=True)
    (p / "cuts").mkdir(parents=True, exist_ok=True)
    w.mkdir(parents=True, exist_ok=True)
    (p / "BRIEF.md").write_text("# BRIEF: cuts\n", encoding="utf-8")
    master(w, "master.wav")
    master(w, "burst.wav", burst=True)
    ff("-f", "lavfi", "-i", f"sine=frequency=330:sample_rate=48000:duration={SECONDS}", "-ac", "2", "other.wav", cwd=w)
    picture(w, "pic.mp4")
    ff("-i", "master.wav", "-c:a", "aac", "-b:a", "128k", "snd.m4a", cwd=w)
    mux(w, "pic.mp4", "snd.m4a", "a.mp4")
    # B: frames 42–47 (1.40–1.60 s) with a box, their GOP (40–49) encoded again; the sound the film's own
    regop(w, "a.mp4", "patched.mp4", 40, f"{BOX}:enable='between(n,42,47)'")
    # B: the same box in 42–47, and frame 49 too: inside the GOP drawn again, outside the frames asked for
    regop(w, "a.mp4", "beside.mp4", 40, f"{BOX}:enable='between(n,42,47)+eq(n,49)'")
    shutil.copy(w / "a.mp4", w / "copy.mp4")
    # the sound changed in 1.40–1.60 s alone (the picture's packets as they were)
    ff("-i", "burst.wav", "-c:a", "aac", "-b:a", "128k", "burst.m4a", cwd=w)
    mux(w, "pic.mp4", "burst.m4a", "sound_in_span.mp4")
    ff("-i", "other.wav", "-c:a", "aac", "-b:a", "128k", "other.m4a", cwd=w)
    mux(w, "pic.mp4", "other.m4a", "sound_replaced.mp4")
    ff("-i", "master.wav", "-c:a", "aac", "-b:a", "64k", "snd64.m4a", cwd=w)
    mux(w, "pic.mp4", "snd64.m4a", "reencoded.mp4")
    ff("-i", "pic.mp4", "-itsoffset", "0.25", "-i", "a.mp4", "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", "moved.mp4", cwd=w)
    ff("-i", "a.mp4", "-map", "0:v:0", "-c", "copy", "no_sound.mp4", cwd=w)
    ff("-f", "lavfi", "-i", f"testsrc2=s={SIZE}:r={FPS}:d=2", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo:d=2", "-i", "a.mp4",
       "-filter_complex", "[0:v][1:a][2:v][2:a]concat=n=2:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]", *X264, "-c:a", "aac", "-b:a", "128k", "longer.mp4", cwd=w)
    for f in ("copy", "sound_in_span", "sound_replaced", "reencoded", "moved", "no_sound", "longer"):
        shutil.move(w / f"{f}.mp4", p / "cuts" / f"{f}.mp4")
    # Same packets and timestamps but different samples: PCM byte order, or Opus
    # decoder gain in the stream header (when the encoder and filter are installed).
    ff("-i", "master.wav", "-ac", "1", "-f", "s16le", "samples.raw", cwd=w)
    for fmt in ("s16le", "s16be"):
        mux(w, "pic.mp4", "samples.raw", str(p / "cuts" / f"{fmt}.mov"), "-f", fmt, "-ar", "48000", "-ac", "1")
    def available(flag, name):
        return name in subprocess.check_output(["ffmpeg", "-hide_banner", flag], text=True)
    if available("-encoders", "libopus") and available("-bsfs", "opus_metadata"):
        opus = str(p / "cuts" / "opus.mp4")
        ff("-i", str(p / "cuts" / "s16le.mov"), "-map", "0", "-c:v", "copy", "-c:a", "libopus", opus, cwd=w)
        ff("-i", opus, "-map", "0", "-c", "copy", "-bsf:a", "opus_metadata=gain=-1536", str(p / "cuts" / "quieter.mp4"), cwd=w)
    # B saved as another file: the box in blue, from v1 (a patch's default output beside the film)
    regop(w, "a.mp4", "alt.mp4", 40, f"{BOX.replace('red', 'blue')}:enable='between(n,42,47)'")
    shutil.move(w / "alt.mp4", p / "out" / "film.alt.mp4")
    # sound that does not line up the way a patch keeps it: PCM, so every sample can be told
    tone, high = "0.15*sin(2*PI*440*t)", "0.15*sin(2*PI*880*t)"
    for name, src, secs_ in (("lr", f"{tone}|{high}", SECONDS), ("rl", f"{high}|{tone}", SECONDS), ("lr_short", f"{tone}|{high}", SECONDS - 0.04),
                             ("mono", tone, SECONDS), ("mono_before", f"if(between(t\\,1.31\\,1.33)\\,0.8\\,1)*{tone}+if(between(t\\,1.31\\,1.33)\\,0.3\\,0)*sin(2*PI*870*t)", SECONDS)):
        ff("-i", "pic.mp4", "-f", "lavfi", "-i", f"aevalsrc={src}:s=48000:d={secs_}", "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "pcm_s16le",
           str(p / "cuts" / f"{name}.mov"), cwd=w)
    # a second sound track, played first (its default) or not
    for name, first in (("second_first", 1), ("second_after", 0)):
        ff("-i", "a.mp4", "-i", "other.m4a", "-map", "0:v:0", "-map", "0:a:0", "-map", "1:a:0", "-c", "copy",
           f"-disposition:a:{first}", "default", f"-disposition:a:{1 - first}", "0", str(p / "cuts" / f"{name}.mp4"), cwd=w)
    # the same packets, shown otherwise: turned (when this ffmpeg can say so), tagged full range
    if subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-display_rotation:v:0", "90", "-i", "a.mp4", "-map", "0", "-c", "copy",
                       str(p / "cuts" / "turned.mp4")], cwd=w, capture_output=True).returncode:
        (p / "cuts" / "turned.mp4").unlink(missing_ok=True)
    ff("-i", "a.mp4", "-map", "0", "-c", "copy", "-bsf:v", "h264_metadata=video_full_range_flag=1", str(p / "cuts" / "full_range.mp4"), cwd=w)
    # a variable frame rate: the same times in both, frame 42 changed (shown at 2.1 s, not 42/30 s)
    for name, box in (("uneven", ""), ("uneven_42", "drawbox=t=fill:color=red:enable='eq(n,42)',")):
        ff("-f", "lavfi", "-i", f"color=black:s={SIZE}:r={FPS}:d={SECONDS}", "-vf", box + "settb=1/90000,setpts='if(lt(N,60),N*4500,270000+(N-60)*1500)'",
           "-fps_mode", "vfr", "-enc_time_base", "1/90000", "-c:v", "libx264", "-preset", "ultrafast", "-g", "1", "-crf", "0", str(p / "cuts" / f"{name}.mp4"), cwd=w)
    # the versions record: v1 (A) kept; v2, patched from v1, the current film; v3, another patch of v1, kept; v4, a patch of v1
    # saved as another file
    shutil.move(w / "a.mp4", p / "out" / "versions" / "v1" / "film.mp4")
    shutil.move(w / "patched.mp4", p / "out" / "film.mp4")
    shutil.move(w / "beside.mp4", p / "out" / "versions" / "v3" / "film.mp4")
    st = {k: os.stat(p / f) for k, f in (("v1", "out/versions/v1/film.mp4"), ("v2", "out/film.mp4"), ("v3", "out/versions/v3/film.mp4"), ("v4", "out/film.alt.mp4"))}
    patch = {"whole": False, "frames": [[42, 47]], "seconds": [[1.4, 1.6]], "drawn": [[40, 49]], "shots": []}
    base = {"film": "out/film.mp4", "sidecar": None, "note": None, "check": None, "frames": FPS * SECONDS, "fps": FPS, "pixels": [320, 180], "span": [0, SECONDS]}
    rec = {"version": 1, "next": 5, "events": [], "versions": [
        dict(base, id="v1", n=1, t=1.0, at="2026-12-13T10:00:00+0800", file="out/versions/v1/film.mp4", made_by="render", **{"from": None},
             changed={"whole": True}, size=st["v1"].st_size, mtime=round(st["v1"].st_mtime, 6)),
        dict(base, id="v2", n=2, t=2.0, at="2026-12-13T10:05:00+0800", file="out/film.mp4", made_by="patch", **{"from": "v1"},
             changed=patch, size=st["v2"].st_size, mtime=round(st["v2"].st_mtime, 6)),
        dict(base, id="v3", n=3, t=3.0, at="2026-12-13T10:10:00+0800", file="out/versions/v3/film.mp4", made_by="patch", **{"from": "v1"},
             changed=patch, size=st["v3"].st_size, mtime=round(st["v3"].st_mtime, 6)),
        dict(base, id="v4", n=4, t=4.0, at="2026-12-13T10:15:00+0800", film="out/film.alt.mp4", file="out/film.alt.mp4", made_by="patch", **{"from": "v1"},
             changed=patch, size=st["v4"].st_size, mtime=round(st["v4"].st_mtime, 6))]}
    (p / "out" / "versions" / "versions.json").write_text(json.dumps(rec, indent=1), encoding="utf-8")
    shutil.rmtree(w)
    print(p)


if __name__ == "__main__":
    main(sys.argv[1])
