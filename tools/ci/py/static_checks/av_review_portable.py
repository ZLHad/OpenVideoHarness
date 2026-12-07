"""Offline audio-visual review on a synthetic film through the portable CLI and the benchmark."""
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
TOOLS = ROOT / "tools"
sys.path.insert(0, str(ROOT / "tools"))
import platform_env  # noqa: E402
import schemalite  # noqa: E402

OVH = [sys.executable, TOOLS / "cli.py"] if sys.platform == "win32" else [ROOT / "bin" / "ovh"]
BENCH = [sys.executable, TOOLS / "bench" / "bench.py"]
SCHEMAS = TOOLS / "schemas"
RECORD = "out/check/final.av-review.json"
SCORES = {"av_sync": 8, "narration_mix": 7.5, "opening_hook": 7, "visual_progression": 8, "ending_closure": 6}
FINDINGS = {"total": 2, "by_category": {"ending": 1, "av_sync": 1}, "by_severity": {"warn": 1, "info": 1}}
PNG = bytes.fromhex("89504e470d0a1a0a0000000d4948445200000001000000010804000000b51c0c020000000b4944415478da6364f80f00010501012718e3660000000049454e44ae426082")


def run(command, *args, env, rc=0):
    result = subprocess.run([*map(str, command), *map(str, args)], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, encoding="utf-8", errors="replace", timeout=60)
    assert result.returncode == rc, f"{args}: exit {result.returncode}, expected {rc}\n{result.stdout}\n{result.stderr}"
    return result


def av(env, *args, rc=0):
    result = run(OVH, "av-review", *args, "--json", env=env, rc=rc)
    schema = "error" if rc else "av-review"
    doc = json.loads(result.stdout)
    contract = schemalite.load(SCHEMAS / "output" / f"{schema}.schema.json")
    assert not schemalite.problems(contract, doc), doc
    assert not schemalite.undeclared(contract, doc), doc
    assert result.stderr.strip(), result
    return doc


def save(path, doc):
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")


def make_film(ffmpeg, video, env):
    video.parent.mkdir(parents=True)
    run([ffmpeg], "-nostdin", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=960x540:r=12:d=2",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=2", "-ac", "2",
        "-c:a", "aac", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-shortest", video, env=env)


def av_artifact(project, env):
    items = json.loads(run(OVH, "artifacts", "list", project, "--json", env=env).stdout)["artifacts"]
    item = next(item for item in items if item["id"] == "av-review-record")
    return next(f for f in item["files"] if f["path"] == RECORD)


def check_bench(project, env, directory):
    arm_a, arm_b, out = (directory / f"av-test-{name}" for name in ("alpha", "beta", "blind"))
    for arm in (arm_a, arm_b):
        run(BENCH, "init", arm, "--tasks", "H", env=env)
    meta = arm_a / "tasks" / "H" / "meta.json"
    save(meta, dict(schemalite.load(meta), project=project.as_posix()))
    measured = json.loads(run(BENCH, "measure", arm_a, "--json", env=env).stdout)
    assert measured == schemalite.load(arm_a / "summary.json")
    expected = {"scores": SCORES, "findings": FINDINGS}
    row, = measured["tasks"]
    assert row["sources"]["av_review"]["path"] == (project / RECORD).as_posix()
    assert row["av_review"] == expected, row
    manifest = json.loads(run(BENCH, "blind-pack", arm_a, arm_b, "--out", out, "--seed", "42", "--json", env=env).stdout)
    item = next(name for name, arm in manifest["mapping"]["H"].items() if arm == "A")
    packet = out / "packet"
    assert schemalite.load(packet / "items" / item / "av-review.summary.json") == expected
    forbidden = (directory.as_posix(), str(directory), project.name, arm_a.name, arm_b.name, RECORD)
    for path in packet.rglob("*"):
        if path.is_file() and path.suffix in (".md", ".json", ".txt"):
            text = path.read_text(encoding="utf-8").casefold()
            assert all(word.casefold() not in text for word in forbidden), path


def check_review(project, video, replay, env, directory):
    brief = project / "BRIEF.md"
    rec_path = project / RECORD
    spend = project / "assets" / "spend.jsonl"
    log = project / ".ovh" / "activity.jsonl"
    brief.write_text("# BRIEF\n<!-- Sample project for an offline review. -->\n", encoding="utf-8")
    dry = av(env, "--dry-run", video, "--offline", directory / "unused-replay")
    assert dry["mode"] == "dry-run" and dry["has_audio"] is True and dry["budget"]["ok"] is False, dry
    assert not rec_path.parent.exists() and not log.exists() and not spend.exists()

    error = av(env, project, "--offline", replay, rc=1)["error"]
    assert error["code"] == "refused" and "paid call refused" in error["message"] and "no budget" in error["message"], error
    assert not rec_path.parent.exists() and not spend.exists() and not (spend.parent / ".spend.lock").exists()
    old_log = log.read_bytes()
    with brief.open("a", encoding="utf-8") as f:
        f.write("\n- Budget: $5\n")
    plan = av(env, "av-test-film", "--dry-run", "--focus", "listen to the ending")
    assert plan["video"] == "out/final.mp4" and plan["record"] == RECORD and plan["duration"] == 2, plan
    assert plan["budget"]["ok"] is True and plan["budget"]["budget"] == 5 and plan["estimate"]["amount"] > 0, plan
    est = plan["estimate"]
    assert est["video_tokens"] == math.ceil(2 * 258) and est["audio_tokens"] == math.ceil(2 * 32) and est["output_tokens"] == 1500, est
    assert not rec_path.parent.exists() and log.read_bytes() == old_log and not spend.exists()

    original = video.stat()
    rec = av(env, "av-test-film", "--offline", replay)
    assert rec == schemalite.load(rec_path) and list(rec_path.parent.iterdir()) == [rec_path]
    assert not schemalite.problems(schemalite.load(SCHEMAS / "av-review.schema.json"), rec), rec
    assert rec["mode"] == "review" and rec["replayed"] is True and rec["cost"]["amount"] == 0, rec
    assert rec["project"] == project.as_posix() and (rec["size"], rec["mtime_ns"]) == (original.st_size, original.st_mtime_ns)
    assert rec["counts"] == {"fail": 0, "warn": 1, "info": 1} and rec["scores"] == SCORES, rec
    assert rec["watch_points"][0]["t"] == 1.5 and project.as_posix() in rec["summary"], rec
    assert not spend.exists() and not (spend.parent / ".spend.lock").exists()
    notes = (json.loads(line) for line in log.read_text(encoding="utf-8").splitlines())
    assert any(row["event"] == "note" and RECORD in [name.replace("\\", "/") for name in row.get("outputs", [])] for row in notes)
    protected = av(env, video, "--out", spend, "--offline", replay, rc=2)["error"]
    assert protected["code"] == "usage" and not spend.exists(), protected

    (rec_path.parent / "sheet.png").write_bytes(PNG)
    clean = run([sys.executable, TOOLS / "clean.py"], project, "--dry-run", env=env).stdout.replace("\\", "/")
    stays, rebuilt = clean.split("\n  rebuilt ", 1)
    assert RECORD in stays and RECORD not in rebuilt and "out/check/sheet.png" in rebuilt, clean
    found = av_artifact(project, env)
    assert found["schema"]["ok"] and found["stale"]["state"] == "fresh", found
    check_bench(project, env, directory)
    os.utime(video, ns=(original.st_atime_ns, original.st_mtime_ns + 2_000_000_000))
    found = av_artifact(project, env)
    assert found["stale"]["state"] == "stale", found

    missing = av(env, video, rc=2)["error"]
    assert missing["code"] == "no_key" and "GEMINI_API_KEY" in missing["message"], missing
    assert rec == schemalite.load(rec_path) and not spend.exists()


def check_media(ffmpeg, project, video, replay, env, directory):
    nested = project / "out" / "final" / "评审 copy.mp4"
    nested.parent.mkdir()
    shutil.copyfile(video, nested)
    older = nested.with_name("older.mp4")
    shutil.copyfile(video, older)
    stamp = nested.stat().st_mtime_ns
    os.utime(older, ns=(stamp - 2_000_000_000, stamp - 2_000_000_000))
    os.utime(video, ns=(stamp + 2_000_000_000, stamp + 2_000_000_000))
    selected = av(env, project, "--dry-run", "--model", "gemini-2.5-pro")
    assert selected["video"] == "out/final/评审 copy.mp4" and selected["record"] == "out/check/final-评审 copy.av-review.json", selected
    assert selected["model"] == "gemini-2.5-pro", selected

    standalone = directory / "silent clip.mkv"
    run([ffmpeg], "-nostdin", "-v", "error", "-i", video, "-c:v", "copy", "-an", standalone, env=env)
    dry = av(env, standalone, "--dry-run")
    assert dry["project"] is None and dry["estimate"]["audio_tokens"] == 0 and dry["budget"]["ok"] is False, dry
    Path(env["OVH_LOCAL_MD"]).write_text("- Default budget: $5\n", encoding="utf-8")
    assert av(env, standalone, "--dry-run")["budget"]["ok"] is True
    Path(env["OVH_LOCAL_MD"]).unlink()

    envelope = schemalite.load(replay / "gemini.json")
    parts = envelope["candidates"][0]["content"]["parts"]
    sample = schemalite.load(SCHEMAS / "fixtures" / "av-review.good-v1.json")
    review = {k: sample[k] for k in ("scores", "summary", "findings", "watch_points")}
    review["scores"]["av_sync"] = review["scores"]["narration_mix"] = None
    review["unexpected"] = "an extra provider field"
    parts[:] = [{"text": json.dumps(review)}]
    save(replay / "gemini.json", envelope)
    dest = directory / "custom review.json"
    result = av(env, standalone, "--offline", replay, "--out", dest)
    assert result == schemalite.load(dest) and result["record"] == dest.as_posix() and result["has_audio"] is False, result
    assert result["scores"]["av_sync"] is None and result["scores"]["narration_mix"] is None, result
    assert not standalone.with_suffix(".av-review.json").exists()
    clipped = av(env, standalone, "--offline", replay, "--out", dest, "--max-mb", "0.0001", rc=1)["error"]
    assert "raise --max-mb or review a shorter segment" in clipped["message"], clipped
    review["scores"]["opening_hook"] = 11
    parts[:] = [{"text": json.dumps(review)}]
    save(replay / "gemini.json", envelope)
    invalid = av(env, standalone, "--offline", replay, "--out", dest, rc=1)["error"]
    assert invalid["code"] == "invalid" and "opening_hook" in invalid["message"], invalid
    assert result == schemalite.load(dest) and not (directory / "assets").exists()


def main():
    ffmpeg = platform_env.resolve_exe("ffmpeg", "OVH_FFMPEG", fallback_bare=False)
    ffprobe = platform_env.resolve_exe("ffprobe", "OVH_FFPROBE", fallback_bare=False)
    assert ffmpeg and ffprobe, "av-review portable test needs ffmpeg and ffprobe"
    with tempfile.TemporaryDirectory(prefix="ovh-av-review-") as td:
        directory = Path(td).resolve()
        projects = directory / "projects"
        project = projects / "2026-12-07-av-test-film"
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", OVH_KEYSTORE="none", GEMINI_API_KEY="",
                   OVH_RECORD="", OVH_ACTIVITY_LOG="", OVH_ACTIVITY_RUN="", OVH_LOCAL_MD=str(directory / "LOCAL.md"),
                   OVH_PROJECTS=str(projects), XDG_CONFIG_HOME=str(directory / "config"), OVH_PACKS_DIR=str(directory / "packs"),
                   OVH_FFMPEG=ffmpeg, OVH_FFPROBE=ffprobe)
        prices = av(env, "--prices")
        assert prices["mode"] == "prices" and prices["checked"] == "2026-12-07", prices
        assert prices["models"] == {"gemini-2.5-flash": {"input": 0.30, "output": 2.50, "video_tps": 258, "audio_tps": 32},
                                    "gemini-2.5-pro": {"input": 1.25, "output": 10.00, "video_tps": 258, "audio_tps": 32}}, prices
        video = project / "out" / "final.mp4"
        make_film(ffmpeg, video, env)
        replay = directory / "replay"
        shutil.copytree(TOOLS / "fixtures" / "av-review", replay)
        response = replay / "gemini.json"
        answer = schemalite.load(response)
        part = answer["candidates"][0]["content"]["parts"][1]
        marker = json.dumps(f"Synthetic path marker {project.as_posix()}.", ensure_ascii=False)[1:-1]
        part["text"] = part["text"].replace("The opening moves quickly.", marker)
        save(response, answer)
        check_review(project, video, replay, env, directory)
        check_media(ffmpeg, project, video, replay, env, directory)
    print("offline prices, budget, review, staleness, clean, media conversion and benchmark redaction passed")


if __name__ == "__main__":
    main()
