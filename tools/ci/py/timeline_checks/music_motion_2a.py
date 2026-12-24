"""2A Core regression suite: beats energy sections, bin/vh beats edit, bin/vh bgm import/pick slicing,
timeline --resolved music metadata, bin/vh motion presets/plan/audit (with read-time/keep conflict checks
and ROI anti-spoofing), plus motion.js & ui-stage JS primitives."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))

import schemalite  # noqa: E402
from audio import beats_edit, music_clock  # noqa: E402


def run(args, *, cwd=ROOT, check=True):
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if check and r.returncode != 0:
        raise AssertionError(f"command failed ({r.returncode}): {args}\nSTDOUT:\n{r.stdout}\nSTDERR:\n{r.stderr}")
    return r


def probe_wav(path):
    r = run(["ffprobe", "-v", "error", "-select_streams", "a:0",
             "-show_entries", "stream=sample_rate:format=duration", "-of", "json", str(path)])
    j = json.loads(r.stdout)
    return int(j["streams"][0]["sample_rate"]), float(j["format"]["duration"])


def test_beats_sections_numpy():
    """beats.sections() runs with pure numpy (no librosa) and finds intro -> climax -> outro sections."""
    try:
        import numpy as np
    except ImportError:
        return  # optional in bare-python environments; tested when numpy is installed
    from audio import beats as B
    sr = 22050
    t = np.arange(int(16 * sr)) / sr
    env = np.where(t < 4.0, 0.08, np.where(t < 12.0, 0.75, 0.09))
    y = env * np.sin(2 * np.pi * 220 * t)
    secs = B.sections(y, sr, downbeats=[0.0, 2.0, 4.0, 6.0, 8.0, 10.0, 12.0, 14.0])
    assert len(secs) >= 3, f"expected >=3 sections, got {secs}"
    assert secs[0]["start"] == 0.0 and abs(secs[-1]["end"] - 16.0) < 0.05, secs
    assert any(s["mood"] == "energetic" for s in secs), secs
    assert secs[0]["energy_db"] < max(s["energy_db"] for s in secs) - 6.0, secs


def test_beats_edit_and_score_clock(tmp):
    """bin/vh beats edit handles half-beat, downbeat phase, pins, free snap_mode, mode, placement & score bars."""
    bf = tmp / "track.beats.json"
    bf.write_text(json.dumps({
        "bpm": 120.0,
        "offset": 0.0,
        "duration": 10.0,
        "beats": [round(i * 0.5, 3) for i in range(20)],
        "downbeats": [0.0, 2.0, 4.0, 6.0, 8.0],
        "hits": [{"t": 0.5, "strength": 0.8}, {"t": 4.0, "strength": 0.9}],
        "lifts": [{"t": 4.0, "dip": 3.5, "depth_db": 8.0, "rise_db": 14.0, "strength": 0.8, "on": ["downbeat"]}],
        "sections": [{"name": "intro", "start": 0.0, "end": 4.0, "energy_db": -22.0, "mood": "calm"},
                     {"name": "climax", "start": 4.0, "end": 10.0, "energy_db": -10.0, "mood": "energetic"}],
    }), encoding="utf-8")

    # Half-beat shift (+0.25s at 120 BPM) + pins + mode + snap-mode
    r = run(["bash", str(ROOT / "bin/vh"), "beats", "edit", str(bf),
             "--half-beat", "--pin", "8.0:按钮点击", "--pin", "3.78:工作台入场",
             "--mode", "music_first", "--film-start", "0.5", "--json"])
    res = json.loads(r.stdout)
    assert res["source_kind"] == "analyzed" and res["mode"] == "music_first", res
    assert res["corrections"]["shift_s"] == 0.25 and res["corrections"]["verified_by"] == "person", res
    assert len(res["pins"]) == 2 and res["pins"][1]["t"] == 8.0 and res["pins"][1]["label"] == "按钮点击", res["pins"]

    data = json.loads(bf.read_text(encoding="utf-8"))
    assert data["beats"][0] == 0.25 and data["downbeats"][0] == 0.25, data
    assert data["lifts"][0]["t"] == 4.25 and data["lifts"][0]["dip"] == 3.75, data["lifts"]
    assert data["placement"]["film_start"] == 0.5, data["placement"]

    # Unpin + downbeat phase + free snap mode
    r2 = run(["bash", str(ROOT / "bin/vh"), "beats", "edit", str(bf),
              "--unpin", "3.78", "--downbeat-phase", "2", "--snap-mode", "free", "--mode", "picture_first", "--json"])
    res2 = json.loads(r2.stdout)
    assert res2["snap_mode"] == "free" and res2["mode"] == "picture_first", res2
    assert len(res2["pins"]) == 1 and res2["pins"][0]["t"] == 8.0, res2["pins"]
    data2 = json.loads(bf.read_text(encoding="utf-8"))
    assert data2["downbeats"][0] == data2["beats"][2], (data2["downbeats"], data2["beats"])

    # Score-derived beat map keeps MusicClock bars/downbeats AND notes consistent when shifted
    score_map = {
        "bpm": 120.0, "duration": 10.0,
        "beats": [round(i * 0.5, 3) for i in range(16)],
        "downbeats": [0.0, 2.0, 4.0, 6.0],
        "bars": [[1, 0.0, 4], [2, 2.0, 4], [3, 4.0, 4], [4, 6.0, 4]],
        "notes": [{"part": "lead", "t": 0.5, "end": 1.0, "pitch": "C4"}],
    }
    shifted_score = beats_edit.apply_edits(score_map, shift=0.5)
    mc = music_clock.MusicClock(shifted_score)
    assert abs(mc.at(1, 1) - 0.5) < 1e-6 and abs(mc.at(2, 1) - 2.5) < 1e-6, mc.bars
    assert mc.notes("lead")[0]["t"] == 1.0 and mc.notes("lead")[0]["end"] == 1.5, mc.notes("lead")

    # beats edit --json error envelope on missing file
    miss = run(["bash", str(ROOT / "bin/vh"), "beats", "edit", str(tmp / "missing.beats.json"), "--json"], check=False)
    assert miss.returncode == 2, miss.returncode
    err_j = json.loads(miss.stdout)
    assert err_j["version"] == 1 and err_j["error"]["code"] == "not_found", err_j


def test_bgm_import_timeline_and_motion_plan(tmp):
    """bgm import + phrase slicing + --replace + timeline --resolved music schema + motion presets/plan conflicts."""
    proj = tmp / "p2a"
    (proj / "assets/uploads").mkdir(parents=True)
    (proj / "audio").mkdir(parents=True)
    (proj / "out/versions").mkdir(parents=True)
    (proj / "BRIEF.md").write_text("# 2A Test\n\n- Output: 1920x1080, 60 fps, 12 s\n- Assets: strict\n", encoding="utf-8")
    (proj / "shots.json").write_text(json.dumps({
        "shots": [
            {"id": "S01", "start": 0.0, "end": 6.0, "label": "片头"},
            {"id": "S02", "start": 6.0, "end": 10.0, "label": "片尾操作"},
        ]
    }, ensure_ascii=False), encoding="utf-8")

    # Synthesize a real 12-second audio file inside assets/uploads
    src_wav = proj / "assets/uploads/my-song.wav"
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi",
         "-i", "sine=frequency=330:sample_rate=44100:duration=12", "-c:a", "pcm_s16le", str(src_wav)])
    grid = tmp / "whole.beats.json"
    grid.write_text(json.dumps({
        "bpm": 120.0, "offset": 0.0, "duration": 12.0,
        "beats": [round(i * 0.5, 3) for i in range(24)],
        "downbeats": [0.0, 2.0, 4.0, 6.0, 8.0, 10.0],
        "sections": [
            {"name": "intro", "start": 0.0, "end": 4.0, "energy_db": -20.0, "mood": "calm"},
            {"name": "climax", "start": 4.0, "end": 10.0, "energy_db": -9.0, "mood": "energetic"},
            {"name": "outro", "start": 10.0, "end": 12.0, "energy_db": -22.0, "mood": "calm"},
        ],
    }), encoding="utf-8")

    # 1) Import phrase [2.0, 8.0) with fade-in & fade-out
    r = run(["bash", str(ROOT / "bin/vh"), "bgm", "import", str(proj), "assets/uploads/my-song.wav",
             "--start", "2.0", "--end", "8.0", "--fade-in", "0.2", "--fade", "0.4",
             "--mode", "music_first", "--beats", str(grid), "--json"])
    imp = json.loads(r.stdout)
    assert imp["file"] == "audio/music.wav" and imp["cut"] == 6.0, imp
    assert imp["placement"]["source_file"] == "assets/uploads/my-song.wav", imp["placement"]
    assert imp["placement"]["track_in"] == 2.0 and imp["placement"]["track_out"] == 8.0, imp["placement"]
    sr, dur = probe_wav(proj / "audio/music.wav")
    assert sr == 48000 and abs(dur - 6.0) < 0.01, (sr, dur)

    bm = json.loads((proj / "audio/music.beats.json").read_text(encoding="utf-8"))
    assert bm["duration"] == 6.0 and bm["downbeats"] == [0.0, 2.0, 4.0], bm
    assert bm["sections"][0]["name"] == "intro" and bm["sections"][0]["end"] == 2.0, bm["sections"]

    # 2) Re-slice the same uploaded song with --replace to [1.0, 11.0) in picture_first mode
    # First attach a CC-BY attribution on the previous record to verify --replace does NOT leak stale attribution!
    r_cc = run(["bash", str(ROOT / "bin/vh"), "bgm", "import", str(proj), "assets/uploads/my-song.wav",
                "--as", "cc_test", "--origin", "download", "--class", "cc-by",
                "--attribution", "Old Artist CC-BY", "--no-beats", "--fade", "0.8", "--json"])
    cc_imp = json.loads(r_cc.stdout)
    assert cc_imp["record"]["attribution"] == "Old Artist CC-BY", cc_imp["record"]
    # Verify --fade alone (no --start/--end/--len) genuinely attenuated tail audio!
    vol = run(["ffmpeg", "-nostdin", "-i", str(proj / "audio/cc_test.wav"), "-ss", "11.8", "-af", "volumedetect", "-f", "null", "-"])
    assert "max_volume:" in vol.stderr, vol.stderr
    max_db = float([ln for ln in vol.stderr.splitlines() if "max_volume:" in ln][-1].split("max_volume:")[1].split("dB")[0].strip())
    assert max_db < -10.0, f"--fade alone did not attenuate tail: {max_db} dB"
    # Replace cc_test with own track: old attribution MUST be archived, not leaked onto new record!
    r_own = run(["bash", str(ROOT / "bin/vh"), "bgm", "import", str(proj), "assets/uploads/my-song.wav",
                 "--as", "cc_test", "--no-beats", "--replace", "--json"])
    own_imp = json.loads(r_own.stdout)
    assert "attribution" not in own_imp["record"] and own_imp["record"]["license"]["class"] == "own", own_imp["record"]
    # Strict policy MUST refuse --origin download without a licence/class!
    r_ref = run(["bash", str(ROOT / "bin/vh"), "bgm", "import", str(proj), "assets/uploads/my-song.wav",
                 "--as", "refused_dl", "--origin", "download", "--no-beats", "--json"], check=False)
    assert r_ref.returncode == 1, (r_ref.returncode, r_ref.stdout, r_ref.stderr)

    r2 = run(["bash", str(ROOT / "bin/vh"), "bgm", "import", str(proj), "assets/uploads/my-song.wav",
              "--start", "1.0", "--end", "11.0", "--fade", "0.3",
              "--mode", "picture_first", "--beats", str(grid), "--replace", "--json"])
    imp2 = json.loads(r2.stdout)
    assert imp2["cut"] == 10.0 and imp2["placement"]["mode"] == "picture_first", imp2
    sr2, dur2 = probe_wav(proj / "audio/music.wav")
    assert sr2 == 48000 and abs(dur2 - 10.0) < 0.01, (sr2, dur2)

    # Pin an emphasis beat at 8.05s to test opt-in beat snapping vs explicit time preservation
    run(["bash", str(ROOT / "bin/vh"), "beats", "edit", str(proj / "audio/music.beats.json"),
         "--pin", "8.05:重拍强调", "--json"])

    # 3) Verify timeline --resolved --json exposes music metadata and passes strict schema + undeclared check
    tl_raw = run(["bash", str(ROOT / "bin/vh"), "timeline", str(proj), "--resolved", "--json"]).stdout
    tl = json.loads(tl_raw)
    assert tl["music"]["mode"] == "picture_first" and tl["music"]["snap_mode"] == "beats", tl["music"]
    assert len(tl["music"]["pins"]) == 1 and tl["music"]["pins"][0]["t"] == 8.05, tl["music"]["pins"]
    assert len(tl["music"]["sections"]) >= 2, tl["music"]["sections"]
    schema = json.loads((ROOT / "tools/schemas/output/timeline.schema.json").read_text(encoding="utf-8"))
    errs = schemalite.problems(schema, tl)
    assert not errs, f"timeline schema errors: {errs}"
    und = schemalite.undeclared(schema, tl)
    assert not und, f"timeline undeclared fields: {und}"

    # 4) motion presets --json
    pr = json.loads(run(["bash", str(ROOT / "bin/vh"), "motion", "presets", "--json"]).stdout)
    ids = [p["id"] for p in pr["presets"]]
    assert ids == ["push_land", "settle_reveal", "follow_smooth", "pull_hold", "snap_beat"], ids

    # 5) motion plan: landing at 8.00s, duration 0.50s (from 0.30s) -> start 7.50s, NO unsolicited snap to 8.05s!
    mp = json.loads(run(["bash", str(ROOT / "bin/vh"), "motion", "plan", str(proj),
                         "--land", "8.0", "--duration", "0.5", "--from-duration", "0.3",
                         "--preset", "push_land", "--json"]).stdout)
    assert mp["land_at"] == 8.0 and mp["start_at"] == 7.5 and mp["delta_start"] == -0.2, mp
    assert mp["start_frame"] == 450 and mp["land_frame"] == 480 and mp["snapped_to"] is None, mp
    assert mp["nearest_beat"]["t"] == 8.05 and mp["conflicts"] == [], mp

    # With explicit --snap-beat: snaps to pinned 8.05s
    mp_snap = json.loads(run(["bash", str(ROOT / "bin/vh"), "motion", "plan", str(proj),
                              "--land", "8.0", "--duration", "0.5", "--snap-beat", "--json"]).stdout)
    assert mp_snap["land_at"] == 8.05 and mp_snap["snapped_to"]["kind"] == "pin", mp_snap

    # With film_start=1.5: timeline --resolved shifts beats/pins/sections into film time while beats.json stays track-relative,
    # and motion plan --snap-beat snaps film-time --land to the film-shifted pin (8.05 + 1.50 = 9.55s)!
    run(["bash", str(ROOT / "bin/vh"), "beats", "edit", str(proj / "audio/music.beats.json"),
         "--film-start", "1.5", "--json"])
    raw_bm_fs = json.loads((proj / "audio/music.beats.json").read_text(encoding="utf-8"))
    assert raw_bm_fs["pins"][0]["t"] == 8.05 and raw_bm_fs["beats"][0] == 0.0, raw_bm_fs
    tl_fs = json.loads(run(["bash", str(ROOT / "bin/vh"), "timeline", str(proj), "--resolved", "--json"]).stdout)
    assert tl_fs["beats"][0]["t"] == 1.5 and tl_fs["beats"][0]["frame"] == 90, tl_fs["beats"][:2]
    assert tl_fs["music"]["pins"][0]["t"] == 9.55 and tl_fs["music"]["pins"][0]["frame"] == 573, tl_fs["music"]["pins"]
    assert tl_fs["music"]["sections"][0]["start"] == 1.5, tl_fs["music"]["sections"][0]
    mp_fs = json.loads(run(["bash", str(ROOT / "bin/vh"), "motion", "plan", str(proj),
                            "--land", "9.5", "--duration", "0.5", "--snap-beat", "--json"]).stdout)
    assert mp_fs["land_at"] == 9.55 and mp_fs["snapped_to"]["kind"] == "pin", mp_fs
    # Reset film_start back to 0.0 for remaining assertions
    run(["bash", str(ROOT / "bin/vh"), "beats", "edit", str(proj / "audio/music.beats.json"),
         "--film-start", "0.0", "--json"])

    # Verify bin/vh bgm pick records canonical lib:<id> in placement.source for lossless re-slicing
    slib = tmp / "sound_lib"
    slib.mkdir()
    run(["bash", str(ROOT / "bin/vh"), "sound", "add", str(src_wav), "--kind", "bgm",
         "--source", "localtest", "--class", "cc0", "--lib", str(slib), "--json"])
    pick_r = json.loads(run(["bash", str(ROOT / "bin/vh"), "bgm", "pick", str(proj), "lib:localtest-my-song",
                             "--lib", str(slib), "--as", "lib_pick_check", "--start", "1.0", "--end", "4.0",
                             "--no-beats", "--json"]).stdout)
    assert pick_r["placement"]["source"] == "lib:localtest-my-song", pick_r["placement"]
    pick_bm = json.loads((proj / "audio/lib_pick_check.beats.json").read_text(encoding="utf-8"))
    assert pick_bm["placement"]["source"] == "lib:localtest-my-song", pick_bm["placement"]
    (proj / "audio/lib_pick_check.beats.json").unlink()
    (proj / "audio/lib_pick_check.wav").unlink()

    # In free snap_mode: even --snap-beat refuses to move explicit land_at!
    run(["bash", str(ROOT / "bin/vh"), "beats", "edit", str(proj / "audio/music.beats.json"), "--snap-mode", "free", "--json"])
    mp_free = json.loads(run(["bash", str(ROOT / "bin/vh"), "motion", "plan", str(proj),
                              "--land", "8.0", "--duration", "0.5", "--snap-beat", "--json"]).stdout)
    assert mp_free["land_at"] == 8.0 and mp_free["snapped_to"] is None, mp_free
    # asked to snap and it did not: said, with why
    said = run(["bash", str(ROOT / "bin/vh"), "motion", "plan", str(proj), "--land", "8.0", "--duration", "0.5", "--snap-beat"]).stdout
    assert "not snapped" in said and "free mode" in said, said

    # 6) M05 Conflict check: mandatory caption reads until 7.65s -> start 7.50s MUST flag read_overlap + safe_fallback 0.35s!
    (proj / "audio/captions.json").write_text(json.dumps([
        {"id": "c1", "start": 6.2, "end": 7.65, "zh": ["这里必须读完再推近"]},
    ], ensure_ascii=False), encoding="utf-8")
    # Also add active picture keep [6.0, 7.55] and sound keep
    (proj / ".ovh").mkdir(exist_ok=True)
    (proj / ".ovh/keeps.json").write_text(json.dumps({
        "version": 1, "next": 3,
        "keeps": [
            {"id": "k1", "film": "out/draft.mp4", "track": "sound", "seconds": None, "version": "v1", "lasts": "film", "said": "音乐别动", "at": "2026-12-21T00:00:00Z"},
            {"id": "k2", "film": "out/draft.mp4", "track": "picture", "seconds": [6.0, 7.55], "version": "v1", "lasts": "round", "said": "前段别动", "at": "2026-12-21T00:00:00Z"},
        ],
    }), encoding="utf-8")
    mp_conf = json.loads(run(["bash", str(ROOT / "bin/vh"), "motion", "plan", str(proj),
                              "--land", "8.0", "--duration", "0.5", "--min-start", "7.6", "--json"]).stdout)
    kinds = {c["kind"] for c in mp_conf["conflicts"]}
    assert {"before_selection", "read_overlap", "keep_picture_overlap"} <= kinds, mp_conf["conflicts"]
    assert mp_conf["safe_fallback"]["duration"] == 0.35 and mp_conf["safe_fallback"]["start_at"] == 7.65, mp_conf["safe_fallback"]
    assert len(mp_conf["protected_sound_keeps"]) == 1 and mp_conf["protected_sound_keeps"][0]["id"] == "k1", mp_conf

    # Picture keep covering landing itself [7.6, 8.5] MUST NOT emit an invalid safe_fallback!
    (proj / ".ovh/keeps.json").write_text(json.dumps({
        "version": 1, "next": 2,
        "keeps": [
            {"id": "k9", "film": "out/draft.mp4", "track": "picture", "seconds": [7.6, 8.5], "version": "v1", "lasts": "film", "said": "落点也别动", "at": "2026-12-21T00:00:00Z"},
        ],
    }), encoding="utf-8")
    mp_cov = json.loads(run(["bash", str(ROOT / "bin/vh"), "motion", "plan", str(proj),
                             "--land", "8.0", "--duration", "0.5", "--json"]).stdout)
    assert mp_cov["safe_fallback"] is None, f"keep spanning landing must disable safe_fallback: {mp_cov}"


def test_plan_past_the_end(tmp):
    """A move that lands after the film's end is a conflict no shorter duration mends; past the last line known it is not."""
    import motion_plan
    from unittest.mock import patch
    known = {"duration": 10.0, "duration_from": "out/film.mp4.render.json", "shots": [{"id": "S01", "start": 0, "end": 10}]}
    for doc, land, kinds in ((known, 12.0, ["after_end"]), (dict(known, duration_from="the last end"), 12.0, []),
                             (known, 10.0, []), (known, 0.2, ["before_zero"])):
        with patch.object(motion_plan.R, "document", lambda _p, doc=doc: doc):
            r = motion_plan.compute_plan(tmp, land=land, duration=0.5)
        assert [c["kind"] for c in r["conflicts"]] == kinds, (land, r["conflicts"])
        assert bool(r["safe_fallback"]) == (kinds == ["before_zero"]), r


def test_import_takes_the_map_beside_the_track(tmp):
    """bin/vh music's exact beat map beside its track is used as it is; one of another length, or a slice's, is not."""
    from audio import library
    wav = tmp / "song.wav"
    side = tmp / "song.beats.json"
    exact = {"bpm": 112, "beats": [0.0, 0.536], "downbeats": [0.0], "duration": 12.0}
    for doc, taken in ((exact, True), (dict(exact, duration=20.0), False), (dict(exact, placement={"track_in": 2}), False), ([1], False)):
        side.write_text(json.dumps(doc), encoding="utf-8")
        assert (library.own_grid(wav, 12.0) == doc) is taken, doc
    side.unlink()
    assert library.own_grid(wav, 12.0) is None


def test_motion_roi_audit(tmp):
    """M06 anti-spoofing: background flash outside ROI must NOT spoof target arrival; moving-then-settled ROI passes."""
    # Clip 1: Left half flashes red/white every frame; right half (target button ROI) stays completely static!
    flash_clip = tmp / "flash_only.mp4"
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi",
         "-i", "color=c=0x111111:s=160x90:r=20:d=1.6",
         "-vf", "drawbox=x=0:y=0:w=70:h=90:color=white@1:t=fill:enable='eq(mod(n,2),0)'",
         "-pix_fmt", "yuv420p", str(flash_clip)])
    a_full = json.loads(run(["bash", str(ROOT / "bin/vh"), "motion", "audit", str(flash_clip), "--at", "1.0", "--json"]).stdout)
    a_roi = json.loads(run(["bash", str(ROOT / "bin/vh"), "motion", "audit", str(flash_clip),
                            "--at", "1.0", "--roi", "0.55,0.1,0.4,0.8", "--json"]).stdout)
    assert a_full["motion_p75"] > 10.0, a_full
    assert a_roi["arrival"]["verdict"] == "no_motion_at_target" and a_roi["arrival"]["arrived"] is False, a_roi

    # Clip 2: Target box inside right half moves smoothly during 0.5-1.0s and holds still during 1.0-1.6s!
    settle_clip = tmp / "arrive_settle.mp4"
    run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi",
         "-i", "color=c=0x10141b:s=160x90:r=20:d=1.6",
         "-vf", "geq=r='if(between(X,95+min(30,max(0,(T-0.5)*60)),115+min(30,max(0,(T-0.5)*60)))*between(Y,25,65),230,16)':g='16':b='30'",
         "-pix_fmt", "yuv420p", str(settle_clip)])
    a_ok = json.loads(run(["bash", str(ROOT / "bin/vh"), "motion", "audit", str(settle_clip),
                           "--at", "1.0", "--window", "0.5", "--settle", "0.35", "--roi", "0.55,0.1,0.44,0.8", "--json"]).stdout)
    assert a_ok["arrival"]["verdict"] == "arrived_and_settled" and a_ok["arrival"]["arrived"] is True and a_ok["arrival"]["settled"] is True, a_ok

    # Out-of-range --at past clip end reports verdict=out_of_range (not no_motion_at_target)
    a_oor = json.loads(run(["bash", str(ROOT / "bin/vh"), "motion", "audit", str(settle_clip),
                            "--at", "5.0", "--window", "0.4", "--json"]).stdout)
    assert a_oor["arrival"]["verdict"] == "out_of_range" and a_oor["arrival"]["clip_end"] < 2.0, a_oor

    # Tiny right/bottom edge normalized ROI must clamp cleanly without ffmpeg crop overflow
    a_edge = json.loads(run(["bash", str(ROOT / "bin/vh"), "motion", "audit", str(settle_clip),
                             "--at", "1.0", "--roi", "0.995,0.995,0.005,0.005", "--json"]).stdout)
    assert a_edge["frames"] > 10 and a_edge["arrival"]["verdict"] in ("no_motion_at_target", "arrived_and_settled", "still_moving_after_land"), a_edge


def test_sfx_pin_and_polish_regressions(tmp):
    """Experiment B (bin/vh sfx pin), mix placement.film_start delay, library jsonerr/--replace, cli/resolved/keeps parity."""
    from audio import sfx_pin, beats_edit, mixstate
    import resolved as R
    import keeps as K

    # 1) sfx pin: header form with time refs, built-ins, fixed signal, already-pinned, and recording
    p = tmp / "sfx_pin_proj"
    (p / "audio").mkdir(parents=True)
    (p / "data").mkdir(parents=True)
    (p / "BRIEF.md").write_text("# BRIEF: sfx pin\n- Output: 1920x1080, 60 fps\n", encoding="utf-8")
    (p / "data/time.map.json").write_text(json.dumps({
        "version": 1, "knots": [[0, 0], [4, 10]],
        "events": [{"id": "e1", "u": 2.0, "t": 0.8}, {"id": "e2", "u": 5.0, "t": 2.0}],
    }), encoding="utf-8")
    (p / "audio/custom.wav").write_bytes(b"RIFF")
    ev_path = p / "audio/events.json"
    ev_doc = {
        "refs": {"timemap": "../data/time.map.json"},
        "events": [
            {"id": "c1", "t": "@#e1", "sfx": "click"},
            {"id": "w1", "t": "@#e2", "sfx": "whoosh"},
            {"t": 2.5, "sfx": "ding"},
            {"t": 3.0, "sfx": "click", "variant": 42001},
            {"t": 3.2, "sfx": "audio/custom.wav"},
        ],
    }
    ev_path.write_text(json.dumps(ev_doc, indent=1), encoding="utf-8")
    dry = json.loads(run(["bash", str(ROOT / "bin/vh"), "sfx", "pin", str(ev_path), "--dry-run", "--json"]).stdout)
    assert dry["dry_run"] is True and dry["wrote"] is False and dry["pinned"] == 2 and dry["already_pinned"] == 1 and dry["skipped"] == 2, dry
    # Dry run left file untouched
    assert "variant" not in json.loads(ev_path.read_text(encoding="utf-8"))["events"][0]

    pinned = json.loads(run(["bash", str(ROOT / "bin/vh"), "sfx", "pin", str(ev_path), "--json"]).stdout)
    assert pinned["wrote"] is True and pinned["pinned"] == 2 and pinned["already_pinned"] == 1 and pinned["skipped"] == 2, pinned
    after = json.loads(ev_path.read_text(encoding="utf-8"))
    # Dynamic refs preserved verbatim, fixed signal & recording NOT given variant, already-pinned untouched
    assert after["events"][0]["t"] == "@#e1" and isinstance(after["events"][0]["variant"], int) and after["events"][0]["variant"] > 0
    assert after["events"][1]["t"] == "@#e2" and isinstance(after["events"][1]["variant"], int) and after["events"][1]["variant"] > 0
    assert "variant" not in after["events"][2] and "variant" not in after["events"][4]
    assert after["events"][3]["variant"] == 42001

    # Re-running after adding a brand new click leaves all previously pinned variants completely unchanged!
    v_c1, v_w1 = after["events"][0]["variant"], after["events"][1]["variant"]
    after["events"].append({"id": "c_new", "t": 1.2, "sfx": "click"})
    ev_path.write_text(json.dumps(after, indent=1), encoding="utf-8")
    pinned2 = json.loads(run(["bash", str(ROOT / "bin/vh"), "sfx", "pin", str(ev_path), "--json"]).stdout)
    assert pinned2["pinned"] == 1 and pinned2["already_pinned"] == 3, pinned2
    after2 = json.loads(ev_path.read_text(encoding="utf-8"))
    assert after2["events"][0]["variant"] == v_c1 and after2["events"][1]["variant"] == v_w1, after2

    # 2) beats_edit empty grid & -0.0 normalization
    empty_bm = beats_edit.apply_edits({"beats": [], "downbeats": [], "duration": 4.0}, mode="music_first")
    assert empty_bm["snap_mode"] == "free", empty_bm
    neg_zero = beats_edit.apply_edits({"beats": [0.1, 0.6], "downbeats": [0.1], "duration": 2.0}, shift=-0.1)
    assert json.dumps(neg_zero["beats"]).find("-0.0") == -1, neg_zero["beats"]
    try:
        beats_edit.apply_edits({"beats": [], "downbeats": [], "duration": 4.0}, downbeat_phase=1)
        raise AssertionError("expected ValueError for --downbeat-phase on empty beats")
    except ValueError:
        pass

    # 3) resolved._safe_rel blocks Windows backslash traversal
    assert R._safe_rel("assets\\..\\secret.png") is None
    assert R._safe_rel("assets\\img.png") == "assets/img.png"

    # 4) keeps.py rejects --lasts film on list; status exposes orphaned keeps when versions.json is absent
    bad_keep = run(["bash", str(ROOT / "bin/vh"), "versions", "keep", "list", str(p), "--lasts", "film", "--json"], check=False)
    assert bad_keep.returncode == 2 and json.loads(bad_keep.stdout)["error"]["code"] == "usage", bad_keep.stdout
    (p / ".ovh").mkdir(exist_ok=True)
    (p / ".ovh/keeps.json").write_text(json.dumps({
        "version": 1, "next": 2,
        "keeps": [{"id": "k1", "film": "out/final.mp4", "track": "sound", "seconds": None, "version": "v1", "lasts": "film", "said": "保留原声", "at": "2026-12-22T00:00:00Z"}],
    }), encoding="utf-8")
    st_keep = json.loads(run(["bash", str(ROOT / "bin/vh"), "status", str(p), "--light", "--json"]).stdout)
    assert st_keep["versions"] is not None and len(st_keep["versions"]["keeps"]) == 1, st_keep["versions"]

    # 6) library.py --json structured errors, external --no-beats writes placement, and mix honors placement.film_start
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        bad_imp = run(["bash", str(ROOT / "bin/vh"), "bgm", "import", str(p), str(tmp / "missing.wav"), "--no-beats", "--json"], check=False)
        assert bad_imp.returncode == 2 and json.loads(bad_imp.stdout)["error"]["code"] == "not_found", bad_imp.stdout
        ext_wav = tmp / "ext_tone.wav"
        run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:r=48000:d=1.5", str(ext_wav)])
        imp_ok = json.loads(run(["bash", str(ROOT / "bin/vh"), "bgm", "import", str(p), str(ext_wav),
                                 "--as", "delayed", "--no-beats", "--film-start", "1.0", "--class", "own", "--json"]).stdout)
        assert imp_ok["beats_file"] == "audio/delayed.beats.json" and (p / "audio/delayed.beats.json").is_file(), imp_ok
        # Non-dict --beats returns structured invalid error
        bad_beats = tmp / "list.beats.json"
        bad_beats.write_text("[]\n", encoding="utf-8")
        r_bad_b = run(["bash", str(ROOT / "bin/vh"), "bgm", "import", str(p), str(ext_wav),
                       "--as", "badb", "--beats", str(bad_beats), "--class", "own", "--json"], check=False)
        assert r_bad_b.returncode == 2 and json.loads(r_bad_b.stdout)["error"]["code"] == "invalid", r_bad_b.stdout
        # mix.py default chain delays audio/delayed.wav by placement.film_start (1.0 s -> total ~2.5 s) and tracks beats.json
        mix_out = p / "audio/mix_fs.wav"
        run(["bash", str(ROOT / "bin/vh"), "mix", str(mix_out), f"music={p / 'audio/delayed.wav'}"])
        dur_s = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mix_out)]).stdout.strip())
        assert abs(dur_s - 2.5) < 0.05, f"expected ~2.5s mix with film_start=1.0, got {dur_s}"
        # Exact sample check: 0..0.99s is digital zero, 1.02..1.20s carries the delayed signal
        import struct, wave
        with wave.open(str(mix_out), "rb") as wf:
            nf, nch = wf.getnframes(), wf.getnchannels()
            pcm = struct.unpack(f"<{nf * nch}h", wf.readframes(nf))
        assert max(abs(x) for x in pcm[:47500 * nch]) == 0, "expected digital silence before film_start=1.0s"
        assert max(abs(x) for x in pcm[49000 * nch:56000 * nch]) > 500, "expected audio signal after film_start=1.0s"
        rec = json.loads(mixstate.record_path(mix_out).read_text(encoding="utf-8"))
        assert any(i["path"].endswith("delayed.beats.json") and i["sha256"] for i in rec["inputs"]), rec["inputs"]
        # delta_start under --snap-beat reflects original land, not post-snap land
        run(["bash", str(ROOT / "bin/vh"), "beats", "edit", str(p / "audio/delayed.beats.json"),
             "--pin", "1.05:hit", "--snap-mode", "beats", "--json"])
        mp_snap = json.loads(run(["bash", str(ROOT / "bin/vh"), "motion", "plan", str(p),
                                  "--land", "2.0", "--from-duration", "0.3", "--duration", "0.5", "--snap-beat", "--json"]).stdout)
        # pin at 1.05 + film_start 1.0 = 2.05; orig start 2.0-0.3=1.70, new start 2.05-0.5=1.55 -> delta_start = -0.15
        assert mp_snap["land_at"] == 2.05 and abs(mp_snap["delta_start"] - (-0.15)) < 1e-4, mp_snap
        _ = (sfx_pin, K)


def test_js_motion_primitives():
    """Verify motion.js (MOTION_PRESETS, planMove, followPath) and ui-stage (cameraAt curves, click IDs, motionCues)."""
    node = shutil.which("node")
    if not node:
        return
    script = f"""
import {{ MOTION_PRESETS, planMove, followPath }} from {json.dumps((ROOT / "components/lib/motion.js").as_uri())};
import {{ cameraAt, events, motionCues }} from {json.dumps((ROOT / "components/ui-stage/component.js").as_uri())};

if (!MOTION_PRESETS.push_land || !MOTION_PRESETS.settle_reveal) throw Error("missing presets");
const mv = planMove({{ landAt: 8.0, duration: 0.5, from: [960, 540, 1], to: [1200, 600, 1.8], preset: "settle_reveal", readEndsAt: 7.65 }});
if (mv.startAt !== 7.5 || mv.landAt !== 8.0 || mv.maxSafeDuration !== 0.35 || mv.conflicts[0].kind !== "read_overlap") {{
  throw Error("planMove mismatch: " + JSON.stringify(mv));
}}
const fp = followPath([[0, 100, 100], [0.2, 104, 102], [1.0, 500, 300]], {{ deadzone: 20, lead: 0.05 }});
const mid = fp(0.5);
if (!Number.isFinite(mid.x) || mid.x <= 104 || mid.x >= 500) throw Error("followPath failed: " + JSON.stringify(mid));
const emptyFp = followPath([])(0);
if (emptyFp.x !== 0 || emptyFp.y !== 0) throw Error("empty followPath failed");
const protoSafe = planMove({{ landAt: 4.0, duration: 0.4, preset: "constructor" }});
if (!Number.isFinite(protoSafe.peakVelocityAt) || protoSafe.preset !== "push_land") throw Error("proto preset not guarded");

const fit = {{ cx: 960, cy: 540, z: 1 }};
const c1 = cameraAt([[0, 960, 540, 1], [1, 960, 540, 2, 0, 0, "inOutCubic"]], 0.25, fit);
const c2 = cameraAt([[0, 960, 540, 1], [1, 960, 540, 2, 0, 0, "outExpo"]], 0.25, fit);
if (!(c2.z > c1.z + 0.2)) throw Error("cameraAt per-keyframe curve ignored: " + JSON.stringify([c1, c2]));

const ev = events({{ cursor: {{ keys: [[0, 100, 100]], clicks: [{{ id: "btn_submit", t: 8.0 }}, 2.0] }} }});
if (ev.length !== 2 || ev[1].id !== "btn_submit" || ev[1].t !== 8.0) throw Error("events click id lost: " + JSON.stringify(ev));

const cues = motionCues({{ camera: [[7.5, 960, 540, 1], [8.0, 1200, 600, 1.8, 0, 0, "outExpo"]] }});
if (cues.length !== 1 || cues[0].startAt !== 7.5 || cues[0].landAt !== 8.0 || cues[0].curve !== "outExpo") {{
  throw Error("motionCues failed: " + JSON.stringify(cues));
}}
console.log("ok");
"""
    r = run([node, "--input-type=module", "-e", script])
    assert r.stdout.strip() == "ok", r.stdout


def main():
    test_beats_sections_numpy()
    test_js_motion_primitives()
    with tempfile.TemporaryDirectory(prefix="ovh-2a-") as td:
        tmp = Path(td)
        test_beats_edit_and_score_clock(tmp)
        if shutil.which("ffmpeg") and shutil.which("ffprobe"):
            test_bgm_import_timeline_and_motion_plan(tmp)
            test_plan_past_the_end(tmp)
            test_import_takes_the_map_beside_the_track(tmp)
            test_motion_roi_audit(tmp)
        test_sfx_pin_and_polish_regressions(tmp)
    print("ok: 2A music import/slicing, beat calibration, resolved music schema, motion presets/plan/conflicts, ROI audit & JS primitives passed")


if __name__ == "__main__":
    main()
