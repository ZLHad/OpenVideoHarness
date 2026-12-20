"""Core 1A regression checks: rational frame round-trip, resolved events, asset occurrences, and VFR truthfulness."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(ROOT / "tools"))

import timegrid  # noqa: E402


def fail(msg):
    print(msg)
    sys.exit(1)


def check_frame_roundtrip():
    if not hasattr(timegrid, "rational_rate") or not hasattr(timegrid, "frame_seconds"):
        fail("timegrid missing rational_rate or frame_seconds")
    for spec, expected in [(24, (24, 1)), (30, (30, 1)), (60, (60, 1)), ("30000/1001", (30000, 1001)), ([24000, 1001], (24000, 1001))]:
        got = timegrid.rational_rate(spec)
        if got != expected:
            fail(f"rational_rate({spec!r}) = {got!r}, expected {expected!r}")
        for f in range(601):
            t = timegrid.frame_seconds(f, got)
            at = timegrid.frame_at(t, got)
            fr = timegrid.frame_from(t, got)
            if at != f or fr != f:
                fail(f"round-trip drift at rate={got} frame={f}: t={t!r} frame_at={at} frame_from={fr}")


def vh(proj, *args):
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "resolved.py"), str(proj), *args],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if r.returncode != 0:
        fail(f"timeline {' '.join(args)} failed ({r.returncode}): {r.stderr[:400]}")
    return json.loads(r.stdout)


def check_resolved_anchors():
    with tempfile.TemporaryDirectory(prefix="ovh-1a-core-") as tmp:
        p = Path(tmp) / "2026-12-20-selection-demo"
        (p / "audio").mkdir(parents=True)
        (p / "data").mkdir(parents=True)
        (p / "assets").mkdir(parents=True)
        (p / "assets" / "ui.png").write_bytes(b"png")
        (p / "BRIEF.md").write_text("# BRIEF\n## Spec\n- Output: 1920x1080, 60 fps, 12 s\n", encoding="utf-8")
        (p / "shots.json").write_text(json.dumps({
            "shots": [
                {"id": "S01", "start": 0.0, "end": 4.0, "label": "片头", "asset": "assets/ui.png"},
                {"id": "S02", "start": 4.0, "end": 10.0, "label": "片尾", "asset": "assets/ui.png"},
            ]
        }, ensure_ascii=False), encoding="utf-8")
        (p / "data" / "time.map.json").write_text(json.dumps({
            "version": 1,
            "axis": {"kind": "seconds"},
            "knots": [[0.0, 0.0], [12.0, 12.0]],
            "events": [
                {"id": "click_1", "u": 478 / 60, "t": 478 / 60},
                {"id": "click_2", "u": 482 / 60, "t": 482 / 60},
            ]
        }, ensure_ascii=False), encoding="utf-8")
        (p / "audio" / "events.json").write_text(json.dumps({
            "refs": {"timemap": "../data/time.map.json"},
            "events": [
                {"id": "click_1", "t": "@#click_1", "sfx": "click"},
                {"id": "click_2", "t": "@#click_2", "sfx": "click"},
                {"t": 9.0, "sfx": "pop"},
            ]
        }, ensure_ascii=False), encoding="utf-8")

        doc = vh(p, "--resolved", "--json")
        if doc.get("cfr") is not True or doc.get("fps_rate") != [60, 1]:
            fail(f"expected cfr=True, fps_rate=[60, 1]; got cfr={doc.get('cfr')!r} fps_rate={doc.get('fps_rate')!r}")

        evs = doc.get("events")
        if not isinstance(evs, list) or len(evs) != 3:
            fail(f"expected 3 resolved events, got {evs!r}")
        by_id = {e["id"]: e for e in evs if e.get("id")}
        if set(by_id) != {"click_1", "click_2"}:
            fail(f"expected explicit IDs only (click_1, click_2), got {evs!r}")
        if by_id["click_1"]["frame"] != 478 or by_id["click_2"]["frame"] != 482:
            fail(f"wrong event frames: {by_id!r}")
        if by_id["click_1"]["shot_id"] != "S02" or by_id["click_2"]["shot_id"] != "S02":
            fail(f"expected events mapped to shot S02: {by_id!r}")
        unnamed = [e for e in evs if e.get("id") is None]
        if len(unnamed) != 1 or unnamed[0]["frame"] != 540:
            fail(f"unnamed event should keep id=None and frame=540: {unnamed!r}")

        occs = doc.get("occurrences")
        if not isinstance(occs, list) or len(occs) != 2:
            fail(f"expected 2 asset occurrences, got {occs!r}")
        if [(o["id"], o["shot_id"], o["index"], o["total"], o["start_frame"], o["end_frame"]) for o in occs] != [
            ("S01:assets/ui.png", "S01", 1, 2, 0, 240),
            ("S02:assets/ui.png", "S02", 2, 2, 240, 600),
        ]:
            fail(f"unexpected occurrences: {occs!r}")

        # Moving click_2 to frame 489 updates its frame while preserving click_1; deleting click_2 removes it cleanly.
        (p / "data" / "time.map.json").write_text(json.dumps({
            "version": 1,
            "axis": {"kind": "seconds"},
            "knots": [[0.0, 0.0], [12.0, 12.0]],
            "events": [
                {"id": "click_1", "u": 478 / 60, "t": 478 / 60},
                {"id": "click_2", "u": 489 / 60, "t": 489 / 60},
            ]
        }, ensure_ascii=False), encoding="utf-8")
        doc2 = vh(p, "--resolved", "--json")
        by_id2 = {e["id"]: e for e in doc2["events"] if e.get("id")}
        if by_id2["click_1"]["frame"] != 478 or by_id2["click_2"]["frame"] != 489:
            fail(f"moved event not reflected: {by_id2!r}")

        # VFR / default FPS truthfulness: never fabricate CFR grid when source is VFR or unrecorded default.
        vfr = Path(tmp) / "2026-12-20-vfr-demo"
        (vfr / "out").mkdir(parents=True)
        (vfr / "BRIEF.md").write_text("# BRIEF\n", encoding="utf-8")
        (vfr / "out" / "draft.mp4").write_bytes(b"fake")
        (vfr / "out" / "draft.mp4.render.json").write_text(json.dumps({"fps": 30, "vfr": True, "frames": 90}), encoding="utf-8")
        vdoc = vh(vfr, "--resolved", "--json")
        if vdoc.get("cfr") is not False or vdoc.get("fps_rate") is not None:
            fail(f"VFR film must report cfr=False and fps_rate=None, got cfr={vdoc.get('cfr')!r} fps_rate={vdoc.get('fps_rate')!r}")

        # String rational sidecar fps ("30000/1001") resolves exact fps_rate without falling back to default.
        ntsc = Path(tmp) / "2026-12-20-ntsc-demo"
        (ntsc / "out").mkdir(parents=True)
        (ntsc / "BRIEF.md").write_text("# BRIEF\n", encoding="utf-8")
        (ntsc / "out" / "draft.mp4").write_bytes(b"fake")
        (ntsc / "out" / "draft.mp4.render.json").write_text(json.dumps({"fps": "30000/1001", "frames": 300}), encoding="utf-8")
        ndoc = vh(ntsc, "--resolved", "--json")
        if ndoc.get("cfr") is not True or ndoc.get("fps_rate") != [30000, 1001]:
            fail(f"string rational sidecar fps failed: cfr={ndoc.get('cfr')!r} fps_rate={ndoc.get('fps_rate')!r}")

        # edit.json uses doc["files"] for occurrences, skips external absolute paths, and edit.json fps beats stale sidecar fps_rate.
        ed = Path(tmp) / "2026-12-20-edit-occ"
        (ed / "assets").mkdir(parents=True)
        (ed / "out").mkdir(parents=True)
        (ed / "assets" / "ui.png").write_bytes(b"\x89PNG\r\n\x1a\n")
        (ed / "BRIEF.md").write_text("# BRIEF\n", encoding="utf-8")
        (ed / "edit.json").write_text(json.dumps({
            "v": 1, "fps": 60, "size": [1920, 1080],
            "sources": {"ui": {"image": "assets/ui.png"}},
            "tracks": [{"id": "V1", "entries": [
                {"id": "E1", "src": "ui", "dur": 2.0, "label": "片头"},
                {"id": "E2", "src": "ui", "dur": 3.0, "label": "片尾"},
            ]}]
        }, ensure_ascii=False), encoding="utf-8")
        (ed / "out" / "draft.mp4").write_bytes(b"fake")
        (ed / "out" / "draft.mp4.render.json").write_text(json.dumps({"fps": 30, "fps_rate": [30, 1], "frames": 150}), encoding="utf-8")
        edoc = vh(ed, "--resolved", "--json")
        if edoc.get("fps_rate") != [60, 1]:
            fail(f"edit.json 60fps should override stale sidecar 30fps, got {edoc.get('fps_rate')!r}")
        eoccs = edoc.get("occurrences") or []
        if [(o["id"], o["index"], o["total"], o["start_frame"], o["end_frame"]) for o in eoccs] != [
            ("E1:assets/ui.png", 1, 2, 0, 120),
            ("E2:assets/ui.png", 2, 2, 120, 300),
        ]:
            fail(f"edit.json occurrences wrong: {eoccs!r}")


if __name__ == "__main__":
    check_frame_roundtrip()
    check_resolved_anchors()
    print("selection_anchors ok")
