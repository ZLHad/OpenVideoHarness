"""End-to-end tests for editable project snapshots & reversible version restore (interface 15).

Verifies:
  1. Real render v1 -> edit page/js/shots/events/wav/asset + add file + append REVIEW.md -> render v2
     -> switch to v1 (--project --expect-current --expect-stamp --json) -> files match v1, extra file
     removed, REVIEW.md & open keeps untouched -> re-render reproduces v1 pixels (PSNR inf), NOT v2.
  2. Undo switch back to v2 restores all v2 editable files and added files.
  3. Save-as candidate render leaving v2 current still restores v2's workspace on `versions use v2 --project`.
  4. Uncommitted workspace edits before switching are saved in `saved_before` and recoverable via `--snapshot`.
  5. Stale `--expect-current` / `--expect-stamp` refuses with code="refused" and zero disk mutation.
  6. Honesty boundary: legacy/found MP4-only version reports editable=false, refuses `--project`, allows `--video-only`;
     damaged snapshot object refuses both default and `--project` without mutating video or workspace.
  7. Security & scale: files with API-key-like tokens are never stored in `.ovh/snapshots/objects/` and restoring over
     a keyed file refuses; large assets above OVH_SNAPSHOT_MAX_FILE are verified via refs SHA-256; `clean --yes` keeps
     `.ovh/snapshots/` intact.
  8. keeps.py wording fixes: missing kept version hints `bin/vh versions keep end` and `for_film` does not mislabel
     it as "the versions record cannot be read".

usage: python3 versions_editable_restore.py <scratch-dir>
"""
import io, json, math, os, shutil, struct, subprocess, sys, wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
SCRATCH = Path(sys.argv[1]).resolve()
bad = []


def expect(name, cond):
    if not cond:
        bad.append(name)


def make_wav(freq_hz, duration=0.25, rate=16000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        frames = bytearray()
        n = int(rate * duration)
        for i in range(n):
            v = int(16000 * math.sin(2 * math.pi * freq_hz * i / rate))
            frames.extend(struct.pack("<h", v))
        w.writeframes(bytes(frames))
    return buf.getvalue()


def run_versions(*args, code=0, env=None):
    e = dict(os.environ, **(env or {}))
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "versions.py"), *args],
                       capture_output=True, text=True, env=e)
    if r.returncode != code:
        bad.append(f"versions {' '.join(str(a) for a in args)}: exit {r.returncode}, expected {code}: {(r.stderr or r.stdout)[-400:]}")
        return None
    return r


def run_versions_json(*args, code=0, env=None):
    r = run_versions(*args, "--json", code=code, env=env)
    if r is None:
        return None
    try:
        return json.loads(r.stdout)
    except ValueError:
        bad.append(f"versions {' '.join(str(a) for a in args)} --json: non-JSON stdout: {r.stdout[-300:]!r}")
        return None


def run_render(project, out_rel, env=None):
    e = dict(os.environ, **(env or {}))
    sh = os.environ.get("OVH_BASH") or "bash"
    r = subprocess.run([sh, str(ROOT / "bin" / "vh"), "render", str(project),
                        "--gop", "15", "--workers", "1", "--no-estimate", "--out", str(project / out_rel)],
                       capture_output=True, text=True, env=e)
    if r.returncode != 0:
        bad.append(f"render {out_rel}: exit {r.returncode}: {(r.stderr or r.stdout)[-500:]}")
        return False
    return True


def write_film_page(project):
    (project / "film.html").write_text("""<!doctype html>
<html><head><meta charset="utf-8"><meta name="viewport" content="width=160, height=90">
<style>html, body { margin: 0; background: #000; } canvas { display: block; }</style>
</head><body>
<canvas id="c" width="160" height="90"></canvas>
<script src="src/motion.js"></script>
<script>
const c = document.getElementById("c"), x = c.getContext("2d");
window.film = {
  duration: 1.0,
  fps: 30,
  frame(t) {
    const cfg = window.MOTION || { introColor: "#1a56db", speed: 1.0 };
    x.fillStyle = cfg.introColor;
    x.fillRect(0, 0, 160, 90);
    x.fillStyle = "#fff";
    x.fillRect(10 + t * 80 * cfg.speed, 30, 24, 24);
  },
};
</script>
</body></html>
""", encoding="utf-8")


def main():
    proj = SCRATCH / "editable-roundtrip"
    trash = SCRATCH / "trash-editable"
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "BRIEF.md").write_text("# BRIEF\n\n- Effort: quick\n", encoding="utf-8")
    (proj / "REVIEW.md").write_text("# REVIEW\n\n## Round 1\n- Initial look ok.\n", encoding="utf-8")
    write_film_page(proj)
    (proj / "src").mkdir()
    (proj / "audio").mkdir()
    (proj / "assets").mkdir()

    motion_v1 = 'window.MOTION = { introColor: "#1a56db", speed: 1.0 };\n'
    shots_v1 = json.dumps({"shots": [{"id": "S01", "start": 0, "end": 1.0, "label": "intro-v1"}]}, indent=1) + "\n"
    events_v1 = json.dumps({"events": [{"id": "click_1", "t": 0.5, "sound": "audio/click.wav"}]}, indent=1) + "\n"
    wav_v1 = make_wav(440)
    svg_v1 = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect fill="#1a56db" width="10" height="10"/></svg>\n'

    (proj / "src" / "motion.js").write_text(motion_v1, encoding="utf-8")
    (proj / "shots.json").write_text(shots_v1, encoding="utf-8")
    (proj / "audio" / "events.json").write_text(events_v1, encoding="utf-8")
    (proj / "audio" / "click.wav").write_bytes(wav_v1)
    (proj / "assets" / "badge.svg").write_text(svg_v1, encoding="utf-8")

    # 1. Render v1
    if not run_render(proj, "out/film.mp4"):
        return

    L1 = run_versions_json(str(proj))
    expect("v1 recorded with editable snapshot", L1 and len(L1["versions"]) == 1
           and L1["versions"][0]["id"] == "v1" and L1["versions"][0]["editable"] is True
           and isinstance(L1["versions"][0]["snapshot"], str) and L1["versions"][0]["snapshot"].startswith("p")
           and isinstance(L1.get("stamp"), str) and len(L1["stamp"]) == 16)
    expect("snapshots .gitignore created", (proj / ".ovh" / "snapshots" / ".gitignore").is_file())

    # 2. Edit project (v2) + add extra file + append REVIEW.md
    motion_v2 = 'window.MOTION = { introColor: "#dc2626", speed: 0.5 };\n'
    shots_v2 = json.dumps({"shots": [{"id": "S01", "start": 0, "end": 1.0, "label": "intro-v2-slow"}]}, indent=1) + "\n"
    events_v2 = json.dumps({"events": [{"id": "click_1", "t": 0.8, "sound": "audio/click.wav"}]}, indent=1) + "\n"
    wav_v2 = make_wav(880)
    svg_v2 = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect fill="#dc2626" width="10" height="10"/></svg>\n'
    extra_v2 = "// added only in v2\n"
    review_after_v2 = "# REVIEW\n\n## Round 1\n- Initial look ok.\n\n## Round 2\n- Slowed down S01; keep intro.\n"

    (proj / "src" / "motion.js").write_text(motion_v2, encoding="utf-8")
    (proj / "shots.json").write_text(shots_v2, encoding="utf-8")
    (proj / "audio" / "events.json").write_text(events_v2, encoding="utf-8")
    (proj / "audio" / "click.wav").write_bytes(wav_v2)
    (proj / "assets" / "badge.svg").write_text(svg_v2, encoding="utf-8")
    (proj / "src" / "extra.js").write_text(extra_v2, encoding="utf-8")
    (proj / "REVIEW.md").write_text(review_after_v2, encoding="utf-8")

    if not run_render(proj, "out/film.mp4"):
        return

    L2 = run_versions_json(str(proj))
    by2 = {v["id"]: v for v in (L2 or {}).get("versions") or []}
    expect("v1 kept & v2 current, distinct editable snapshots",
           "v1" in by2 and "v2" in by2 and by2["v1"]["state"] == "kept" and by2["v2"]["state"] == "current"
           and by2["v1"]["editable"] is True and by2["v2"]["editable"] is True
           and by2["v1"]["snapshot"] != by2["v2"]["snapshot"])

    st_r = subprocess.run([sys.executable, str(ROOT / "tools" / "status.py"), str(proj), "--json"],
                          capture_output=True, text=True)
    st_j = json.loads(st_r.stdout) if st_r.returncode == 0 else {}
    expect("status.versions exposes stamp and per-version editable/snapshot",
           st_j.get("versions") and st_j["versions"].get("stamp") == L2["stamp"]
           and all(x.get("editable") is True and x.get("snapshot") for x in st_j["versions"]["list"]))

    cmp12 = run_versions_json("compare", str(proj), "v1", "v2", "--t", "0.5")
    expect("v1 and v2 frames visibly differ", cmp12 and cmp12["psnr"] != "inf" and float(cmp12["psnr"]) < 25)

    # 3. Open keep on v1 must survive version switch untouched
    kadd = run_versions_json("keep", "add", str(proj), "v1", "--track", "picture", "--seconds", "0-0.5", "--said", "片头保留")
    expect("keep k1 added on v1", kadd and kadd["keep"]["id"] == "k1")

    # 4. Stale-window concurrency refusal (wrong current or wrong stamp)
    bad_cur = run_versions_json("use", str(proj), "v1", "--project", "--expect-current", "v9", code=1)
    expect("stale --expect-current refused", bad_cur and bad_cur["error"]["code"] == "refused"
           and "stale state" in bad_cur["error"]["message"]
           and (proj / "src" / "motion.js").read_text(encoding="utf-8") == motion_v2)
    bad_st = run_versions_json("use", str(proj), "v1", "--project", "--expect-stamp", "0000000000000000", code=1)
    expect("stale --expect-stamp refused", bad_st and bad_st["error"]["code"] == "refused"
           and "stale state" in bad_st["error"]["message"]
           and (proj / "src" / "motion.js").read_text(encoding="utf-8") == motion_v2)

    # 5. Switch to v1 with project restore + stale-base protection
    u1 = run_versions_json("use", str(proj), "v1", "--project", "--expect-current", "v2", "--expect-stamp", L2["stamp"])
    expect("versions use v1 --project succeeds and reports restored files + saved_before",
           u1 and u1["id"] == "v1" and u1["already"] is False and u1["video_switched"] is True
           and u1["project_restored"] is True and u1["displaced"] == "v2" and u1["saved_before"] is not None
           and u1["stamp"] != L2["stamp"]
           and "src/motion.js" in u1["written"] and "src/extra.js" in u1["removed"])
    expect("v1 editable files restored byte-for-byte",
           (proj / "src" / "motion.js").read_text(encoding="utf-8") == motion_v1
           and (proj / "shots.json").read_text(encoding="utf-8") == shots_v1
           and (proj / "audio" / "events.json").read_text(encoding="utf-8") == events_v1
           and (proj / "audio" / "click.wav").read_bytes() == wav_v1
           and (proj / "assets" / "badge.svg").read_text(encoding="utf-8") == svg_v1
           and not (proj / "src" / "extra.js").exists())
    expect("REVIEW.md is never rolled back", (proj / "REVIEW.md").read_text(encoding="utf-8") == review_after_v2)
    klist = run_versions_json("keep", "list", str(proj))
    expect("open keep k1 stays open after version switch", klist and [k["id"] for k in klist["keeps"]] == ["k1"])

    # 6. Re-render from restored v1 must reproduce v1 pixels (NOT v2!)
    if not run_render(proj, "out/rerender-v1.mp4"):
        return
    cmp_v1_re = run_versions_json("compare", str(proj), "v1", "v3", "--t", "0.5")
    cmp_v2_re = run_versions_json("compare", str(proj), "v2", "v3", "--t", "0.5")
    expect("re-render from restored v1 matches v1 pixels (PSNR inf) and differs from v2",
           cmp_v1_re and cmp_v1_re["psnr"] == "inf" and cmp_v2_re and cmp_v2_re["psnr"] != "inf" and float(cmp_v2_re["psnr"]) < 25)

    # 7. Undo switch back to v2
    L3 = run_versions_json(str(proj))
    expect("last_switch recorded in listing", L3 and L3.get("last_switch") and L3["last_switch"]["id"] == "v1" and L3["last_switch"]["displaced"] == "v2")
    u2 = run_versions_json("use", str(proj), "v2", "--project", "--expect-current", "v1", "--expect-stamp", L3["stamp"])
    expect("undo back to v2 restores v2 files and src/extra.js",
           u2 and u2["id"] == "v2" and u2["project_restored"] is True and u2["displaced"] == "v1"
           and (proj / "src" / "motion.js").read_text(encoding="utf-8") == motion_v2
           and (proj / "src" / "extra.js").read_text(encoding="utf-8") == extra_v2
           and (proj / "audio" / "events.json").read_text(encoding="utf-8") == events_v2
           and (proj / "audio" / "click.wav").read_bytes() == wav_v2)

    # 8. Save-as candidate leaves v2 current at out/film.mp4 while workspace changes; `versions use v2 --project` must still restore workspace!
    motion_cand = 'window.MOTION = { introColor: "#16a34a", speed: 0.25 };\n'
    (proj / "src" / "motion.js").write_text(motion_cand, encoding="utf-8")
    if not run_render(proj, "out/film.cand.mp4"):
        return
    u_same = run_versions_json("use", str(proj), "v2", "--project")
    expect("versions use on already-current film still restores workspace when modified by candidate",
           u_same and u_same["already"] is False and u_same["video_switched"] is False
           and u_same["project_restored"] is True
           and (proj / "src" / "motion.js").read_text(encoding="utf-8") == motion_v2)

    # 9. Uncommitted edit before switch is preserved in saved_before and recoverable via --snapshot
    motion_dirty = 'window.MOTION = { introColor: "#eab308", speed: 0.33 };\n'
    (proj / "src" / "motion.js").write_text(motion_dirty, encoding="utf-8")
    u_dirty = run_versions_json("use", str(proj), "v1", "--project")
    saved_dirty = (u_dirty or {}).get("saved_before")
    expect("uncommitted edit saved_before before switching to v1",
           u_dirty and saved_dirty and (proj / "src" / "motion.js").read_text(encoding="utf-8") == motion_v1)
    u_back_dirty = run_versions_json("use", str(proj), "v2", "--project", "--snapshot", saved_dirty)
    expect("--snapshot restores uncommitted workspace alongside v2 video",
           u_back_dirty and u_back_dirty["project_restored"] is True
           and (proj / "src" / "motion.js").read_text(encoding="utf-8") == motion_dirty)
    # Restore clean v2 before next checks
    run_versions_json("use", str(proj), "v2", "--project")

    # 10. clean --yes must leave .ovh/snapshots/ intact AND still clean unused audio even when snapshot manifests name it
    unused_wav = proj / "audio" / "scratch_unused.wav"
    unused_wav.write_bytes(make_wav(330))
    # Capture a snapshot while scratch_unused.wav exists so manifests/*.json mentions its filename
    import snapshots as SN
    SN.capture(proj, note="with unused wav")
    cl = subprocess.run([sys.executable, str(ROOT / "tools" / "clean.py"), str(proj),
                         "--final", "out/film.mp4", "--keep-versions", "5", "--yes"],
                        capture_output=True, text=True, env=dict(os.environ, OVH_TRASH_DIR=str(trash)))
    expect("clean --yes leaves .ovh/snapshots/ intact and still clears unused audio named in snapshot manifests",
           cl.returncode == 0
           and not unused_wav.exists()
           and (proj / ".ovh" / "snapshots" / "manifests").is_dir()
           and any((proj / ".ovh" / "snapshots" / "manifests").glob("p*.json")))

    # 10b. Reconciled stamp agreement: a stray out/versions/v99/ dir must NOT cause permanent stamp mismatch
    (proj / "out" / "versions" / "v99").mkdir(parents=True, exist_ok=True)
    Lst = run_versions_json(str(proj))
    u_st = run_versions_json("use", str(proj), "v1", "--project", "--expect-stamp", Lst["stamp"])
    expect("listing stamp matches reconciled use --expect-stamp even with stray out/versions/v99/",
           u_st and u_st["id"] == "v1" and u_st["video_switched"] is True)
    run_versions_json("use", str(proj), "v2", "--project")
    (proj / "out" / "versions" / "v99").rmdir()

    # 10c. Case-only rename (src/Motion.js <-> src/motion.js) + assets/media/ nested asset + safe_rel checks + subproject guard
    expect("safe_rel rejects drive-relative, ADS, non-canonical paths and accepts assets/media/bg.png",
           not SN.safe_rel("C:evil.js") and not SN.safe_rel("src/a.js:stream")
           and not SN.safe_rel("./src/a.js") and not SN.safe_rel("src//a.js")
           and SN.safe_rel("assets/media/bg.png"))
    cproj = SCRATCH / "editable-case-and-sub"
    cproj.mkdir(parents=True, exist_ok=True)
    (cproj / "BRIEF.md").write_text("# BRIEF\n\n- Effort: quick\n", encoding="utf-8")
    (cproj / "src").mkdir()
    (cproj / "assets" / "media").mkdir(parents=True)
    (cproj / "sub").mkdir()
    (cproj / "src" / "Motion.js").write_text("const v = 'upper';\n", encoding="utf-8")
    (cproj / "assets" / "media" / "bg.png").write_bytes(b"\x89PNG\r\n\x1a\nV1")
    (cproj / "sub" / "index.html").write_text("<p>v1</p>\n", encoding="utf-8")
    s_upper = SN.capture(cproj, note="upper")
    # Case-only rename on case-insensitive or case-sensitive disk
    (cproj / "src" / "Motion.js").unlink()
    (cproj / "src" / "motion.js").write_text("const v = 'lower';\n", encoding="utf-8")
    (cproj / "assets" / "media" / "bg.png").write_bytes(b"\x89PNG\r\n\x1a\nV2")
    s_lower = SN.capture(cproj, note="lower")
    r_up = SN.restore(cproj, s_upper["id"])
    expect("case-only rename restore keeps src/Motion.js intact and restores assets/media/bg.png",
           r_up["changed"] is True
           and (cproj / "src" / "Motion.js").is_file()
           and (cproj / "src" / "Motion.js").read_text(encoding="utf-8") == "const v = 'upper';\n"
           and (cproj / "assets" / "media" / "bg.png").read_bytes() == b"\x89PNG\r\n\x1a\nV1")
    # Turn sub/ into an independent subproject: restoring s_lower over sub/index.html must be refused
    (cproj / "sub" / "BRIEF.md").write_text("# Subproject\n", encoding="utf-8")
    (cproj / "sub" / "index.html").write_text("<p>subproject-owned</p>\n", encoding="utf-8")
    try:
        SN.restore(cproj, s_lower["id"])
        bad.append("restore must refuse overwriting file inside a newly created subproject (sub/BRIEF.md)")
    except SN.Refused as e:
        expect("subproject overwrite refused cleanly", "subproject" in str(e)
               and (cproj / "sub" / "index.html").read_text(encoding="utf-8") == "<p>subproject-owned</p>\n")

    # 11. Honesty boundaries: MP4-only legacy/found version, corrupted snapshot, API key file, large ref
    proj2 = SCRATCH / "editable-boundaries"
    proj2.mkdir(parents=True, exist_ok=True)
    (proj2 / "BRIEF.md").write_text("# BRIEF\n\n- Effort: quick\n", encoding="utf-8")
    write_film_page(proj2)
    (proj2 / "src").mkdir()
    (proj2 / "src" / "motion.js").write_text(motion_v1, encoding="utf-8")
    (proj2 / "out").mkdir()
    # Pre-existing video adopted as `found` (no snapshot!)
    shutil.copy2(proj / "out" / "film.mp4", proj2 / "out" / "film.mp4")
    if not run_render(proj2, "out/film.mp4"):
        return
    Lb = run_versions_json(str(proj2))
    byb = {v["id"]: v for v in (Lb or {}).get("versions") or []}
    expect("adopted found v1 has editable=False and clear editable_why; rendered v2 has editable=True",
           byb["v1"]["made_by"] == "found" and byb["v1"]["editable"] is False and byb["v1"]["snapshot"] is None
           and bool(byb["v1"]["editable_why"]) and byb["v2"]["editable"] is True)
    ref_proj = run_versions_json("use", str(proj2), "v1", "--project", code=1)
    expect("--project refuses MP4-only version without swapping video",
           ref_proj and ref_proj["error"]["code"] == "refused" and "not editable" in ref_proj["error"]["message"]
           and run_versions_json(str(proj2))["current"].get("out/film.mp4") == "v2")
    ok_vid = run_versions_json("use", str(proj2), "v1", "--video-only")
    expect("--video-only switches MP4-only version and reports project_restored=False",
           ok_vid and ok_vid["video_switched"] is True and ok_vid["project_restored"] is False and ok_vid["editable"] is False)
    # Switch back to v2, then corrupt v2's snapshot object and verify both default & --project refuse!
    run_versions_json("use", str(proj2), "v2", "--project")
    run_versions_json("use", str(proj2), "v1", "--video-only")
    snap2 = byb["v2"]["snapshot"]
    man2 = json.loads((proj2 / ".ovh" / "snapshots" / "manifests" / f"{snap2}.json").read_text(encoding="utf-8"))
    target_sha = man2["files"]["src/motion.js"]["sha256"]
    obj_path = proj2 / ".ovh" / "snapshots" / "objects" / target_sha
    orig_bytes = obj_path.read_bytes()
    obj_path.write_bytes(b"corrupted" + orig_bytes[9:])
    corrupt_res = run_versions_json("use", str(proj2), "v2", code=1)
    expect("corrupted snapshot object refused even on default use (never silently swaps video)",
           corrupt_res and corrupt_res["error"]["code"] == "refused" and "not editable" in corrupt_res["error"]["message"]
           and run_versions_json(str(proj2))["current"].get("out/film.mp4") == "v1")
    obj_path.write_bytes(orig_bytes)
    run_versions_json("use", str(proj2), "v2", "--project")

    # Key hygiene (including unlisted extensions like .ini!) + large ref boundary + idempotent repeat use with extra large ref
    (proj2 / "assets").mkdir()
    big_blob = b"X" * 2048
    (proj2 / "assets" / "raw.bin").write_bytes(big_blob)
    (proj2 / "src" / "motion.js").write_text(motion_v2, encoding="utf-8")
    (proj2 / "src" / "secret_note.txt").write_text("api_key = sk-1234567890abcdef1234567890\n", encoding="utf-8")
    (proj2 / "config.ini").write_text("secret_token = ghp_9876543210abcdef1234567890\n", encoding="utf-8")
    if not run_render(proj2, "out/film.mp4", env={"OVH_SNAPSHOT_MAX_FILE": "1024"}):
        return
    Lk = run_versions_json(str(proj2))
    v3 = next(v for v in Lk["versions"] if v["id"] == "v3")
    man3 = json.loads((proj2 / ".ovh" / "snapshots" / "manifests" / f"{v3['snapshot']}.json").read_text(encoding="utf-8"))
    expect("API-key files (including .ini) skipped; >MAX_FILE stored in refs",
           "src/secret_note.txt" not in man3["files"]
           and "config.ini" not in man3["files"]
           and any(x["path"] == "src/secret_note.txt" for x in man3["skipped"])
           and any(x["path"] == "config.ini" for x in man3["skipped"])
           and "assets/raw.bin" in man3["refs"] and "assets/raw.bin" not in man3["files"])
    # Restoring v2 over an existing keyed src/motion.js must refuse so the keyed file is not lost
    (proj2 / "src" / "motion.js").write_text("const token = 'ghp_1234567890abcdef1234567890';\n", encoding="utf-8")
    key_ref = run_versions_json("use", str(proj2), "v2", "--project", code=1)
    expect("refuses overwriting unsavable keyed workspace file",
           key_ref and key_ref["error"]["code"] == "refused" and "cannot be saved first" in key_ref["error"]["message"])
    (proj2 / "src" / "motion.js").write_text(motion_v2, encoding="utf-8")
    # Modifying large ref makes v3 non-editable and refuses restore; repeated use of v2 with extra large ref is idempotent
    max_env = {"OVH_SNAPSHOT_MAX_FILE": "1024"}
    run_versions_json("use", str(proj2), "v2", "--project", env=max_env)
    repeat_v2 = run_versions_json("use", str(proj2), "v2", "--project", env=max_env)
    expect("repeated versions use v2 with extra large ref is idempotent (already=True)",
           repeat_v2 and repeat_v2["already"] is True and repeat_v2["project_restored"] is False)
    expect("large ref file (>MAX_FILE) not deleted when switching to earlier version", (proj2 / "assets" / "raw.bin").is_file())
    (proj2 / "assets" / "raw.bin").write_bytes(b"Y" * 2048)
    ref_bad = run_versions_json("use", str(proj2), "v3", "--project", code=1, env=max_env)
    expect("changed large ref dependency refuses restore honestly",
           ref_bad and ref_bad["error"]["code"] == "refused" and "assets/raw.bin" in ref_bad["error"]["message"])
    (proj2 / "assets" / "raw.bin").write_bytes(big_blob)
    ref_ok = run_versions_json("use", str(proj2), "v3", "--project", env=max_env)
    expect("restored large ref allows v3 restore", ref_ok and ref_ok["project_restored"] is True)

    # 12. keeps.py wording fixes (missing kept version hints keep end & for_film doesn't mislabel unreadable record)
    import keeps as K, versions as V
    kproj = SCRATCH / "keeps-wording"
    kproj.mkdir(parents=True, exist_ok=True)
    (kproj / "BRIEF.md").write_text("# BRIEF\n", encoding="utf-8")
    (kproj / "out").mkdir()
    shutil.copy2(proj / "out" / "film.mp4", kproj / "out" / "film.mp4")
    tmp_new = kproj / "tmp.mp4"
    shutil.copy2(proj / "out" / "film.mp4", tmp_new)
    V.commit({"film": str(kproj / "out" / "film.mp4"), "new": str(tmp_new), "made_by": "render"})
    K.add(kproj, "v1", "picture", [0, 0.3], "film", "留住开头", "person")
    (kproj / "out" / "versions" / "v1" / "film.mp4").unlink()
    try:
        K.pinned(kproj)
        bad.append("keeps.pinned should raise when kept version file is missing")
    except ValueError as e:
        expect("keeps verify_links error hints bin/vh versions keep end",
               "bin/vh versions keep end" in str(e) and "versions.json" in str(e))
    _, why_ff = K.for_film(kproj, kproj / "out" / "film.mp4")
    expect("keeps for_film does not mislabel missing kept version as unreadable versions record",
           why_ff and "cannot be verified" in why_ff and "the versions record cannot be read" not in why_ff)


if __name__ == "__main__":
    main()
    if bad:
        print("\n".join(bad))
        sys.exit(1)
    print("ok")
