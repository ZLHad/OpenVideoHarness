"""bin/vh status of a film that went out: a page from before that which nobody answered waits for no one; a page made after it (the
same day too) does, and so does a stop after gate ③ while the final only passed its check or only an upload copy was made; a film
whose type is not named still has its next step."""
import json, os, subprocess, sys, tempfile, time
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
bash = sys.argv[1]
DAY = 86400


def main(p):
    def put(rel, text, at):
        f = p / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
        os.utime(f, (at, at))
        return f

    def status():
        r = subprocess.run([bash, str(ROOT / "bin/vh"), "status", str(p), "--json"], capture_output=True, text=True, encoding="utf-8",
                           env={**os.environ, "OVH_ACTIVITY": "0"}, stdin=subprocess.DEVNULL)
        assert r.returncode == 0, r.stderr[-400:]
        d = json.loads(r.stdout)
        return {s["id"]: s["state"] for s in d["stations"]}, d["waiting_on"], d
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    day_start = datetime.fromisoformat(yesterday).timestamp()
    now = day_start + 12 * 3600   # yesterday midday: in the past, DST-safe, and now - 60 never crosses midnight
    page = lambda pid, at: (put(f"out/review/gate-{pid}.json", json.dumps({"title": pid}), at), put(f"out/review/gate-{pid}.html", "<p>x</p>", at))
    day = time.strftime("%Y-%m-%d", time.localtime(now - 3 * DAY))
    review = "# REVIEW\n\n## 关卡 ① 立意和大纲\n- 原话：可以\n- 定了：A\n\n## 关卡 ③ 初版\n- 页面：out/review/gate-3.html\n- 原话：可以\n- 定了：就这样\n"
    put("BRIEF.md", "# BRIEF: 走了的片子\n\n## Spec\n- Output: 1920x1080, 30 fps, 30 s\n- Effort: standard\n- Stops: 1, 3\n", now - 9 * DAY)
    page("1", now - 8 * DAY)
    put(".ovh/activity.jsonl", "".join(json.dumps({"v": 1, "event": e, "t": now - 7 * DAY, "run": "r1", "cmd": "render", "exit": 0}) + "\n" for e in ("start", "end")),
        now - 7 * DAY)   # rendered with the log on: not the older rule for films from before it
    page("3", now - 6 * DAY)
    page("1b", now - 5 * DAY)
    put("out/review/.current", "1b", now - 5 * DAY)
    put("REVIEW.md", review, now - 4 * DAY)
    st, on, d = status()
    assert st["1"] == "waiting_person" and on == "person", (st, on)   # not out yet: the page waits
    put("REVIEW.md", f"{review}\n- 成片（{day}）：out/final.mp4\n", now - 3 * DAY)
    st, on, d = status()
    assert (st["1"], st["deliver"], on) == ("done", "done", "nobody") and d["now"]["code"] == "delivered", (st, on, d["now"])
    assert "1b was not answered" in next(s for s in d["stations"] if s["id"] == "1")["note"]
    put("REVIEW.md", f"{review}\n- 成片（{time.strftime('%Y-%m-%d', time.localtime(now))}）：out/final.mp4\n", now)
    page("1c", now)   # a remake after it went out, that same day: asked again
    put("out/review/.current", "1c", now)
    st, on, _ = status()
    assert st["1"] == "waiting_person" and on == "person", (st, on)
    # no 成片 line: the final passed its check, and its upload copy was made (bin/vh deliver). Neither says it went out
    put("BRIEF.md", "# BRIEF: 没走的片子\n\n## Spec\n- Output: 1920x1080, 30 fps, 30 s\n- Effort: standard\n- Stops: 1, 3, E5\n", now - 9 * DAY)
    for ext in ("json", "html"):
        (p / f"out/review/gate-1c.{ext}").unlink()
    put("REVIEW.md", review, now - 4 * DAY)
    put("LESSONS.md", "# LESSONS\n\n- 灯光先定\n", now)
    final = put("out/final.mp4", "x", now - 2 * DAY)
    put("out/check/final.check.json", json.dumps({"version": 1, "video": "out/final.mp4", "verdict": "pass", "exit": 0, "t": now, "findings": [], "counts": {},
        "size": final.stat().st_size, "mtime": final.stat().st_mtime, "at": time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now))}), now)
    page("E5", now - DAY)
    put("out/review/.current", "E5", now - DAY)

    def e5_waits(why):
        st, on, d = status()
        assert st["E5"] == "waiting_person" and on == "person", (why, st, on, d["now"])
        return st
    e5_waits("the final passed its check")
    copy = put("out/final.upload.mp4", "x", now)
    put("out/final.upload.mp4.deliver.json", json.dumps({"version": 1, "tool": "bin/vh deliver", "output": copy.name, "master": "final.mp4", "master_size": 1,
                                                         "time": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now))}), now)
    e5_waits("an upload copy was made")
    for ext in ("json", "html"):
        (p / f"out/review/gate-E5.{ext}").unlink()
    page("1b", now - 7 * DAY)   # older than gate ③'s page, which the person passed: that round is over
    put("out/review/.current", "1b", now - 7 * DAY)
    assert status()[0]["1"] == "done", status()[2]["stations"]
    page("1b", now - DAY)   # sent again after it: asked again
    assert status()[0]["1"] == "waiting_person", status()[2]["stations"]
    # lessons noted on the way and a cut that was removed are no delivery
    for f in ("out/final.mp4", "out/final.upload.mp4", "out/final.upload.mp4.deliver.json", "out/review/gate-1b.json", "out/review/gate-1b.html"):
        (p / f).unlink()
    st, on, _ = status()
    assert st["deliver"] != "done" and on != "nobody", (st, on)
    # a film from before the activity log and the delivery record: its lessons are written, its notes say when it was finalised. A page
    # from before that day waits for no one; one sent now still does, whatever a note of today says of the finished film
    for f in p.rglob("*"):
        if f.is_file() and f.name not in ("BRIEF.md", "REVIEW.md", "LESSONS.md"):
            f.unlink()
    put("REVIEW.md", review, now - 6 * DAY)
    page("1", now - 8 * DAY), page("3", now - 7 * DAY), page("1b", now - 6 * DAY)
    put("NOTES.md", f"# NOTES\n\n[定稿 · out/final.mp4]（{day}）\n", now - 3 * DAY)
    st, on, d = status()
    assert (st["1"], st["deliver"], on) == ("done", "done", "nobody"), (st, on, d["now"])
    page("1z", now - 60)
    put("out/review/.current", "1z", now - 60)
    put("NOTES.md", f"# NOTES\n\n[定稿 · out/final.mp4]（{day}）\n\n- {time.strftime('%Y-%m-%d', time.localtime(now))} 用户说：上次定稿的开头想重做，先看 1z 那页\n", now)
    st, on, d = status()
    assert st["1"] == "waiting_person" and on == "person", (st, on, d["now"])
    page("1z", day_start)   # exact start of that day still waits (outlived uses strict <)
    put("out/review/.current", "1z", day_start)
    st, on, d = status()
    assert st["1"] == "waiting_person" and on == "person", (st, on, d["now"])
    page("1z", day_start - 1)   # one second before that day is older than the delivery day
    put("out/review/.current", "1z", day_start - 1)
    st, on, d = status()
    assert st["1"] == "done" and on == "nobody", (st, on, d["now"])
    # a BRIEF that names no type (or one whose pack is not here): the next step is still said
    (p / "REVIEW.md").unlink(), (p / "BRIEF.md").write_text("# BRIEF: {片名}\n\n## Spec\n- Output: {尺寸}\n", encoding="utf-8")
    d = status()[2]
    assert "could not be worked out" not in json.dumps(d, ensure_ascii=False), d.get("next")


with tempfile.TemporaryDirectory(prefix="ovh-delivered-") as d:
    main(Path(d).resolve())
print("status: a page nobody answered waits for no one once the film went out, or once gate ③, sent after it, was passed; a page made later still waits, "
      "and so does one after gate ③ while the final only passed its check or only has an upload copy, and an older film's remake page whatever its notes of today say; a film with no type named has its next step")
