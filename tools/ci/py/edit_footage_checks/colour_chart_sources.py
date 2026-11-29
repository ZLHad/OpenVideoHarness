import hashlib, json, struct, subprocess, sys, zlib
from pathlib import Path
p = Path(sys.argv[1]); (p / "img").mkdir(parents=True); (p / "cl").mkdir()
C = [(200, 60, 60), (60, 180, 60), (60, 80, 200), (128, 128, 128), (210, 160, 120), (32, 40, 48)]
box = [(i % 3 * 50 + 5, i // 3 * 45 + 7) for i in range(6)]
def px(x, y):
    return next((c for (bx, by), c in zip(box, C) if bx <= x < bx + 40 and by <= y < by + 30), (232, 226, 208))
raw = b"".join(b"\x00" + bytes(v for x in range(160) for v in px(x, y)) for y in range(90))
chunk = lambda k, d: struct.pack(">I", len(d)) + k + d + struct.pack(">I", zlib.crc32(k + d) & 0xFFFFFFFF)   # noqa: E731
(p / "img/chart.png").write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 160, 90, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", "30", "-i", str(p / "img/chart.png"), "-frames:v", "4", "-vf",
                "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p,setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv",
                "-c:v", "libx264", "-qp", "0", "-g", "30", "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", str(p / "cl/clip.mp4")], check=True)
json.dump({"v": 1, "id": "cl", "file": "clip.mp4", "sha256": hashlib.sha256((p / "cl/clip.mp4").read_bytes()).hexdigest(), "rate": "30", "frames": 4, "duration": 0.133,
           "size": [160, 90], "color": ["tv", "bt709", "bt709", "bt709"], "assumed": [], "audio": None, "words": None}, open(p / "cl/clip.json", "w"))
fills = "".join(f'x.fillStyle = "rgb{c}"; x.fillRect({bx}, {by}, 40, 30);' for (bx, by), c in zip(box, C))
(p / "chart.html").write_text('<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=160, height=90"><style>html,body{margin:0}'
                              'canvas{display:block}</style></head><body><canvas id="c" width="160" height="90"></canvas><script>const x = document.getElementById("c").getContext("2d");'
                              f'window.film = {{ duration: 1, frame(t) {{ x.fillStyle = "rgb(232, 226, 208)"; x.fillRect(0, 0, 160, 90); {fills} }} }};</script></body></html>\n')
two = 2 / 30
json.dump({"v": 1, "fps": 30, "size": [160, 90], "sources": {"page": {"page": "chart.html", "clock": "film"}, "img": {"image": "img/chart.png"}, "cl": {"clip": "cl"}},
           "tracks": [{"id": "V1", "entries": [{"id": "S01", "src": "page", "dur": two}, {"id": "S02", "src": "img", "dur": two}, {"id": "S03", "src": "cl", "dur": two}]}]},
          open(p / "edit.json", "w"))
