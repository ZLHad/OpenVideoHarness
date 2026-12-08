"""Offline audio-visual review on a synthetic film through the portable CLI and the benchmark, and the paid path in-process
with fetch.post_json stood in for (no network, no key of anyone's)."""
from contextlib import contextmanager
import copy
from datetime import date
import io
import json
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
PRICES_SOURCE = "https://aistudio.google.com/docs/pricing"
FAKE_KEY = "test-only-av-review-key-0123456789"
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
    assert est["video_tokens"] == 2 * 300 and est["audio_tokens"] == 2 * 32 and est["output_tokens"] == 8192, est
    rates = est["priced"]
    assert rates["tier"] == "standard" and rates["period"] in ("2026-12-08", "2027-01-01"), est
    worst = ((600 + 64 + est["prompt_tokens"]) * rates["input"] + 8192 * rates["output"]) / 1e6
    assert abs(est["amount"] - worst) < 1e-6, est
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
    selected = av(env, project, "--dry-run", "--model", "gemini-3.1-pro-preview")
    assert selected["video"] == "out/final/评审 copy.mp4" and selected["record"] == "out/check/final-评审 copy.av-review.json", selected
    assert selected["model"] == "gemini-3.1-pro-preview" and selected["estimate"]["priced"]["output"] == 12.00, selected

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
    assert "raise --max-mb (at most 14.25) or review a shorter segment" in clipped["message"], clipped
    over = av(env, standalone, "--dry-run", "--max-mb", "15", rc=2)["error"]
    assert over["code"] == "usage" and "at most 14.25" in over["message"], over
    review["scores"]["opening_hook"] = 11
    parts[:] = [{"text": json.dumps(review)}]
    save(replay / "gemini.json", envelope)
    invalid = av(env, standalone, "--offline", replay, "--out", dest, rc=1)["error"]
    assert invalid["code"] == "invalid" and "opening_hook" in invalid["message"], invalid
    assert result == schemalite.load(dest) and not (directory / "assets").exists()


@contextmanager
def stand_in(av, env, reply=None, error=None, day=date(2026, 12, 31)):
    """av_review in this process with a key, the UTC day and fetch.post_json stood in for: the calls it would make."""
    from assets import fetch
    calls, saved_env, saved = [], dict(os.environ), (fetch.post_json, av.call_day)

    def post_json(url, body, opener=None, secret=None, timeout=180):
        calls.append({"url": url, "body": body, "headers": sorted(secret or {}), "live": not isinstance(opener, fetch.Replay)})
        if error is not None:
            raise error
        return copy.deepcopy(reply)
    os.environ.update(env, GEMINI_API_KEY=FAKE_KEY)
    fetch.post_json, av.call_day = post_json, lambda: day
    try:
        yield calls
    finally:
        fetch.post_json, av.call_day = saved
        os.environ.clear()
        os.environ.update(saved_env)


def paid(av, *argv):
    """A live review in this process: (the ReviewError or None, what it printed)."""
    out = io.StringIO()
    try:
        av.cmd_review(av.parse_args([str(x) for x in argv]), out)
    except av.ReviewError as e:
        return e, out.getvalue()
    return None, out.getvalue()


def last_call(project):
    """The last hold in the spend log and its settlement."""
    lines = [json.loads(line) for line in (project / "assets" / "spend.jsonl").read_text(encoding="utf-8").splitlines()]
    hold = [row for row in lines if row["kind"] == "hold"][-1]
    settle, = [row for row in lines if row["kind"] == "settle" and row["hold"] == hold["id"]]
    return hold, settle


def reply(answer, review=None, finish="STOP", usage=None):
    doc = copy.deepcopy(answer)
    if review is not None:
        doc["candidates"][0]["content"]["parts"] = [{"text": review if isinstance(review, str) else json.dumps(review)}]
    doc["candidates"][0]["finishReason"] = finish
    if usage is not None:
        doc["usageMetadata"] = usage
    return doc


def check_paid(projects, video, env):
    import av_review as av
    from assets import fetch
    project = projects / "2026-12-08-av-paid"
    film = project / "media" / "film.mp4"
    film.parent.mkdir(parents=True)
    shutil.copyfile(video, film)
    (project / "BRIEF.md").write_text("# BRIEF\n\n- Budget: $5\n", encoding="utf-8")
    record, raw = (project / "out" / "check" / f"media-film.av-review{x}.json" for x in ("", ".raw"))
    answer = schemalite.load(TOOLS / "fixtures" / "av-review" / "gemini.json")
    sample = schemalite.load(SCHEMAS / "fixtures" / "av-review.good-v1.json")
    review = {k: sample[k] for k in ("scores", "summary", "findings", "watch_points")}
    contract = schemalite.load(SCHEMAS / "av-review.schema.json")

    with stand_in(av, env, answer, day=date(2026, 12, 31)) as calls:   # hold the worst case, settle at the usage
        error, said = paid(av, film)
    assert error is None, error
    call, = calls
    assert call["live"] and call["url"].endswith("/gemini-3.8-flash:generateContent") and call["headers"] == ["x-goog-api-key"], call["url"]
    assert call["body"]["generationConfig"]["maxOutputTokens"] == 8192, call["body"]["generationConfig"]
    assert call["body"]["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "low"}, call["body"]["generationConfig"]
    rec = schemalite.load(record)
    assert not schemalite.problems(contract, rec) and not schemalite.undeclared(contract, rec), rec
    assert rec["video"] == "media/film.mp4" and rec["record"] == "out/check/media-film.av-review.json", rec
    hold, settle = last_call(project)
    cost = rec["cost"]
    assert cost["source"] == "usage" and cost["amount"] == settle["amount"] == round((900 * 0.75 + 610 * 3.75) / 1e6, 6), (cost, settle)
    assert cost["priced"] == {"date": "2026-12-31", "period": "2026-12-08", "tier": "standard", "input": 0.75, "output": 3.75}, cost
    assert cost["tokens"] == {"input": 900, "output": 480, "thoughts": 130} and cost["over_estimate"] is False, cost
    least = ((2 * 300 + 2 * 32) * 0.75 + 8192 * 3.75) / 1e6
    assert hold["amount"] == cost["estimate"] and least <= hold["amount"] < least + 0.01, (hold, least)

    with stand_in(av, env, answer, day=date(2027, 1, 1)):   # the new year's prices
        assert paid(av, film)[0] is None
    hold, settle = last_call(project)
    cost = schemalite.load(record)["cost"]
    assert cost["priced"] == {"date": "2027-01-01", "period": "2027-01-01", "tier": "standard", "input": 1.50, "output": 7.50}, cost
    assert settle["amount"] == cost["amount"] == round((900 * 1.50 + 610 * 7.50) / 1e6, 6), (cost, settle)

    usage = {"promptTokenCount": 250_000, "candidatesTokenCount": 480, "thoughtsTokenCount": 130}
    with stand_in(av, env, reply(answer, usage=usage)) as calls:   # pro over 200k prompt tokens: dearer, and above the hold
        error, said = paid(av, film, "--model", "gemini-3.1-pro-preview")
    assert error is None and calls[0]["url"].endswith("/gemini-3.1-pro-preview:generateContent"), error
    hold, settle = last_call(project)
    cost = schemalite.load(record)["cost"]
    assert cost["priced"]["tier"] == "long_context" and (cost["priced"]["input"], cost["priced"]["output"]) == (4.00, 18.00), cost
    assert cost["amount"] == settle["amount"] == round((250_000 * 4.00 + 610 * 18.00) / 1e6, 6) > hold["amount"] == cost["estimate"], cost
    assert cost["over_estimate"] is True and "cost more than the" in said, said
    pro = lambda n: av.priced("gemini-3.1-pro-preview", date(2026, 12, 9), n)   # noqa: E731
    assert pro(200_000)["tier"] == "standard" and (pro(200_000)["input"], pro(200_000)["output"]) == (2.00, 12.00)
    assert pro(200_001) == {"date": "2026-12-09", "period": "2026-12-08", "tier": "long_context", "input": 4.00, "output": 18.00}
    assert av.priced("gemini-3.8-flash", date(2026, 12, 1), 1)["period"] == "2026-12-08"   # an earlier day takes the first period

    for status, reason in ((400, "INVALID_ARGUMENT Request payload size exceeds the limit."), (503, "UNAVAILABLE The model is overloaded.")):
        e = fetch.FetchError(f"https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent: HTTP {status}: {reason}")
        e.status = status
        with stand_in(av, env, error=e):   # an error answer is not billed, and says why
            error, _ = paid(av, film)
        hold, settle = last_call(project)
        assert settle["amount"] == 0 < hold["amount"] and f"HTTP {status}" in str(error) and reason in str(error), (error, settle)
    with stand_in(av, env, error=fetch.FetchError("https://generativelanguage.googleapis.com/v1beta/models/…: timed out")):
        error, _ = paid(av, film)   # no answer: it may have been billed, so the estimate stays
    hold, settle = last_call(project)
    assert settle["amount"] == hold["amount"] > 0 and "stays as spent" in str(error) and "timed out" in str(error), (error, settle)
    refused = fetch.FetchError("https://generativelanguage.googleapis.com/v1beta/models/…: [Errno 61] Connection refused")
    refused.sent = False
    with stand_in(av, env, error=refused):
        error, _ = paid(av, film)
    assert last_call(project)[1]["amount"] == 0 and "nothing was sent" in str(error), error

    for usage in ({"candidatesTokenCount": 480, "thoughtsTokenCount": 130}, {"promptTokenCount": 900, "thoughtsTokenCount": 130}):
        with stand_in(av, env, reply(answer, usage=usage)):
            assert paid(av, film)[0] is None   # usage without the prompt's or the reply's count: the estimate, not a part
        hold, settle = last_call(project)
        good = schemalite.load(record)
        assert good["cost"]["source"] == "estimate" and good["cost"]["amount"] == settle["amount"] == hold["amount"], (good["cost"], settle)
    assert not raw.exists()

    wrong = dict(review, scores=dict(review["scores"], opening_hook=11), summary=f"Leaked {FAKE_KEY} here.")
    with stand_in(av, env, reply(answer, wrong)):   # a paid reply that is no valid review: kept, and its cost said
        error, _ = paid(av, film)
    hold, settle = last_call(project)
    assert error.code == "invalid" and "opening_hook" in str(error) and f"${settle['amount']:.6f}" in str(error), error
    assert settle["amount"] == round((900 * 0.75 + 610 * 3.75) / 1e6, 6) and "out/check/media-film.av-review.raw.json" in str(error), error
    assert "recorded in assets/spend.jsonl" in str(error), error
    kept = schemalite.load(raw)
    assert kept["mode"] == "raw" and kept["cost"]["amount"] == settle["amount"] and "opening_hook" in kept["error"], kept
    assert FAKE_KEY not in raw.read_text(encoding="utf-8") and schemalite.load(record) == good
    text = json.dumps(review)
    with stand_in(av, env, reply(answer, text[:len(text) // 2], finish="MAX_TOKENS")):
        error, _ = paid(av, film)
    assert error.code == "invalid" and "cut off at the 8192-token output cap" in str(error), error
    assert schemalite.load(raw)["answer"]["candidates"][0]["finishReason"] == "MAX_TOKENS"

    late = dict(review, findings=[dict(review["findings"][0], t=1.0, t1=30.0)], watch_points=[{"t": 45, "t1": None, "why": "After the end."}])
    with stand_in(av, env, reply(answer, late)):   # times past the film's end: moved to its end, marked, not a failure
        error, said = paid(av, film)
    assert error is None, error
    rec = schemalite.load(record)
    end = rec["duration"]
    assert rec["findings"][0]["t"] == 1.0 and rec["findings"][0]["t1"] == end and rec["findings"][0]["clamped"] is True, rec
    assert rec["watch_points"] == [{"t": end, "t1": None, "why": "After the end.", "clamped": True}], rec
    assert "2 rows name a time past the film's end" in said and not schemalite.problems(contract, rec), said
    for f in (project / "assets" / "spend.jsonl", record, raw):
        assert FAKE_KEY not in f.read_text(encoding="utf-8"), f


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
        assert prices["mode"] == "prices" and prices["checked"] == "2026-12-08" and prices["source"] == PRICES_SOURCE, prices
        assert prices["max_output_tokens"] == 8192 and prices["thinking_level"] == "low", prices
        assert prices["models"] == {
            "gemini-3.8-flash": {"video_tps": 300, "audio_tps": 32, "periods": [{"from": "2026-12-08", "input": 0.75, "output": 3.75},
                                                                                {"from": "2027-01-01", "input": 1.50, "output": 7.50}]},
            "gemini-3.1-pro-preview": {"video_tps": 300, "audio_tps": 32, "periods": [
                {"from": "2026-12-08", "input": 2.00, "output": 12.00, "long_context": {"above": 200_000, "input": 4.00, "output": 18.00}}]}}, prices
        shown = run(OVH, "av-review", "--prices", env=env).stdout
        assert "from 2027-01-01: $1.50 input · $7.50 output" in shown and PRICES_SOURCE in shown, shown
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
        check_paid(projects, video, env)
    print("offline prices, budget, review, staleness, clean, media conversion, benchmark redaction and the paid path "
          "(hold, settle, prices by date, errors, raw replies) passed")


if __name__ == "__main__":
    main()
