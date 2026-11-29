import hashlib, json, subprocess, sys
from pathlib import Path
p = Path(sys.argv[1]); d = p / "assets/footage/cam"
lum = "if(lt(Y,20),16+219*mod(floor(N/pow(2,floor(X/20))),2),126)"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=gray:s=160x90:r=24000/1001:d=2", "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000:duration=2",
                "-vf", f"format=yuv420p,geq=lum='{lum}':cb=128:cr=128,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv",
                "-c:v", "libx264", "-crf", "12", "-g", "24", "-keyint_min", "24", "-sc_threshold", "0", "-flags", "+cgop", "-color_range", "tv", "-colorspace", "bt709",
                "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-shortest", "-movflags", "+faststart", str(d / "clip.mp4")], check=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(d / "clip.mp4"), "-vn", "-c:a", "pcm_s16le", "-ar", "48000", str(d / "audio.wav")], check=True)
n = int(subprocess.run(["ffprobe", "-v", "error", "-count_packets", "-select_streams", "v:0", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(d / "clip.mp4")],
                       capture_output=True, text=True).stdout.strip())
sha = lambda f: hashlib.sha256(f.read_bytes()).hexdigest()   # noqa: E731
(d / "words.json").write_text(json.dumps({"segments": [
    {"id": "1", "start": 0.6, "end": 1.3, "text": "码头上的人", "words": [{"w": "码头", "start": 0.6, "end": 0.9}, {"w": "上的人", "start": 0.95, "end": 1.3}]},
    {"id": "2", "start": 1.33, "end": 1.7, "text": "船来了", "words": [{"w": "船", "start": 1.33, "end": 1.45}, {"w": "来了", "start": 1.45, "end": 1.7}]}]}, ensure_ascii=False))
json.dump({"v": 1, "id": "cam", "asset": "cam", "file": "clip.mp4", "sha256": sha(d / "clip.mp4"), "rate": "24000/1001", "frames": n, "duration": round(n * 1001 / 24000, 3),
           "size": [160, 90], "sar": "1:1", "color": ["tv", "bt709", "bt709", "bt709"], "assumed": [], "gop": 24,
           "audio": {"file": "audio.wav", "sha256": sha(d / "audio.wav"), "rate": 48000, "channels": 1}, "from": None, "crop": None, "cuts": [],
           "words": "words.json", "sync": {"group": "g", "c": 0.5, "k": 1}, "source": {}}, open(d / "clip.json", "w"))
(p / "audio/timeline.zh.json").write_text(json.dumps({"lang": "zh", "segments": [
    {"id": "l1", "start": 0.05, "end": 0.45, "text": "第一句话", "zh": "第一句话", "words": [{"w": "第一句话", "start": 0.05, "end": 0.45}]}]}, ensure_ascii=False))
json.dump({"v": 1, "fps": 30, "size": [160, 90], "refs": {"timeline": "audio/timeline.zh.json"},
           "sources": {"title": {"page": "title.html", "clock": "local"}, "cam": {"clip": "assets/footage/cam", "sound": {"role": "voice"}}, "black": {"color": "#000000"}},
           "tracks": [{"id": "V1", "entries": [{"id": "S01", "src": "title", "dur": 0.5}, {"id": "S02", "src": "cam", "in": 0.5, "dur": 1},
                                               {"id": "S03", "src": "black", "dur": 0.3}]}]}, open(p / "edit.json", "w"))
