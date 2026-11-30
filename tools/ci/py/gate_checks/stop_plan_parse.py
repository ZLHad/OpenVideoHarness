import sys
sys.path.insert(0, "tools")
import gatecheck as G
bad = []
for line, want in (("default", None), ("", None), ("{x}", None), ("1, 3", {"1", "3"}), ("①②③", {"1", "2", "3"}), ("1, E3, 3", {"1", "3", "E3"}), ("每步都看", {"1", "2", "3"}), ("all, E1", {"1", "2", "3", "E1"}), ("13", None),
                   ("1-3", {"1", "2", "3"}), ("①–③, E3", {"1", "2", "3", "E3"}), ("1, E9, 3", {"1", "3"}), ("1, 2, E3, 3", {"1", "2", "3", "E3"})):
    if G.named_stops(line) != want:
        bad.append(f"named_stops({line!r}) = {G.named_stops(line)}")
for line, want in (("1920x1080, 30 fps, exactly 103.0s (3090 frames)", 103), ("{W}x{H}, {fps} fps, exactly {N}s ({frames} frames)", None), ("1080x1920, 30 fps, {60–90}s", 90),
                   ("1920x1080, 30 fps, 12 min", 720), ("1920x1080, 30 fps, 约 45 秒", 45), ("1:30", 90), ("3 minutes", 180), ("5 mins", 300), ("120 seconds", 120), ("100 sec", 100),
                   ("两分钟", 120), ("十五分钟", 900), ("1分30秒", 90), ("2m30s", 150), ("1 min 40 s", 100), ("1 小时 5 分钟", 3900), ("30 fps, 1:02:03", 3723), ("2–3 min", 180),
                   ("1080x1920, 9:16, 30 fps, exactly 20s", 20), ("h264, 30 fps", None), ("out.mp4 s", None), ("1920x1080, 24 fps, exactly 8s (192 frames)", 8),
                   ("1920x1080, 30 fps, 12:40（23:42 亲手改稿后估约）", 760), ("1920x1080, 30 fps (about 45s)", 45)):
    if G.film_seconds(line) != want:
        bad.append(f"film_seconds({line!r}) = {G.film_seconds(line)}")
for path, want in (("out/final.mp4", True), ("out/final/film-4k.mp4", True), ("media/film.mp4", True), ("media/videos/s/1080p30/S.mp4", True), ("media/videos/s/480p15/S.mp4", False),
                   ("out/draft.mp4", False), ("out/animatic.mp4", False), ("out/final.failed.mp4", False)):
    if G.is_final(path) != want:
        bad.append(f"is_final({path!r}) = {G.is_final(path)}")
# which films come after the storyboard: any whole film, whatever it is called; not an animatic, a sample, a failed patch's film, a draft scene of Manim's, a part
for path, args, want in (("out/final.mp4", (), True), ("out/film.mp4", (), True), ("out/video_4k.mp4", (), True), ("renders/x.mp4", (), True), ("out/draft.mp4", (), True),
                         ("media/videos/s/1080p30/S.mp4", (), True), ("out/draft.mp4", (100, 120), True), ("out/animatic.mp4", (), False), ("out/animatic-v2.mp4", (), False),
                         ("out/review/sketch/a.mp4", (), False), ("out/check/x.mp4", (), False), ("out/proxy/final.mp4", (), False), ("out/final.failed.mp4", (), False),
                         ("media/videos/s/480p15/S.mp4", (), False), ("out/lookdev.mp4", (15, 120), False), ("../elsewhere/final.mp4", (), False)):
    if G.asks_gate2(path, *args) != want:
        bad.append(f"asks_gate2({path!r}, {args}) = {G.asks_gate2(path, *args)}")
print("; ".join(bad))
