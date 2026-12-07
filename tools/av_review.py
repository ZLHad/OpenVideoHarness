"""bin/vh av-review: review a rendered video's picture and sound together with Gemini."""
import argparse
import base64
from datetime import datetime
import http.client
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time

import activity
import jsonerr
import keys
import platform_env
import schemalite
from assets import assets as A, budget, fetch, ledger
from checkrec import film_changed

PROG = "bin/vh av-review"
API = "https://generativelanguage.googleapis.com/v1beta/models"
SCHEMA = Path(__file__).resolve().parent / "schemas" / "av-review.schema.json"
DEFAULT_MODEL = "gemini-2.5-flash"
PRICES_CHECKED = "2026-12-07"
PRICES = {
    DEFAULT_MODEL: {"input": 0.30, "output": 2.50, "video_tps": 258, "audio_tps": 32},
    "gemini-2.5-pro": {"input": 1.25, "output": 10.00, "video_tps": 258, "audio_tps": 32},
}
MIB = 1024 * 1024
AUDIO_SCORES = ("av_sync", "narration_mix")
SEVERITIES = ("fail", "warn", "info")
REVIEW_FIELDS = ("scores", "summary", "findings", "watch_points")
BUDGET_FIELDS = ("ok", "budget", "spent", "held", "after", "short", "message")
PROMPT = """Review the supplied film using the picture and sound. Assess the sound and picture alignment, the clarity and
balance of narration against music and effects, the opening hook, how the visuals develop the ideas, and whether the
ending resolves the film. Look for stretches that feel like static slides, and for pacing problems.

Return one JSON object with these fields:
- scores: av_sync, narration_mix, opening_hook, visual_progression, ending_closure, each a number from 1 to 10.
  Use null for av_sync and narration_mix if there is no audio. If there is audio without narration, assess the mix as heard.
- summary: a brief, non-empty description of what works and what most needs revision.
- findings: an array of objects with t, t1, category, severity, message, suggestion. Category must be one of av_sync,
  narration_mix, opening_hook, slide_deck_risk, pacing, ending, other. Severity must be fail, warn or info. Give a
  concrete observation and a practical revision for each finding, with the most important first.
- watch_points: an array of objects with t, t1, why. Name the moments worth watching or listening to by hand.
Use seconds from the start of the film. For findings about the whole film use null for t and t1. For a point without
an end time use null for t1. If an issue or a time cannot be inferred from the supplied media, say what is uncertain.
Use the film's language for the prose. Keep the JSON keys and enum values as specified."""


class ReviewError(Exception):
    def __init__(self, message, code="failed", rc=1):
        super().__init__(message)
        self.code, self.rc = code, rc


def target_of(word):
    try:
        path = Path(word).expanduser()
    except RuntimeError as e:
        raise ReviewError(str(e), "usage", 2) from None
    if path.is_file():
        video = path.resolve()
        return video, ledger.project_of(video.parent)
    try:
        project = A.find(word)
    except A.NoProject as e:
        if path.is_dir() or "several projects match" in str(e):
            raise
        raise ReviewError(f"no such video: {path.as_posix()}", "not_found", 2) from None
    for pattern in ("out/final/*.mp4", "out/final*.mp4", "out/draft*.mp4", "out/*.mp4"):
        films = [(p.stat().st_mtime_ns, p) for p in project.glob(pattern) if p.is_file()]
        if films:
            return max(films)[1].resolve(), project
    raise ReviewError(f"no MP4 in {project.as_posix()}/out: render a film or give its video path", "not_found", 2)


def record_path(video, project):
    if project is None:
        return video.with_suffix(".av-review.json")
    out = project / "out"
    stem = "-".join(video.relative_to(out).with_suffix("").parts) if video.is_relative_to(out) else video.stem
    return out / "check" / f"{stem}.av-review.json"


def media_command(name, args, timeout):
    exe = platform_env.resolve_exe(name, f"OVH_{name.upper()}", fallback_bare=False)
    if exe is None:
        raise ReviewError(f"needs {name} (bin/vh doctor)", "missing_tool", 2)
    try:
        result = subprocess.run([exe, *args], stdin=subprocess.DEVNULL, capture_output=True,
                                encoding="utf-8", errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ReviewError(f"{name} timed out after {timeout} seconds") from None
    if result.returncode:
        raise ReviewError(f"{name} could not read or convert the video: {result.stderr.strip()[-400:]}")
    return result.stdout


def probe(video):
    with video.open("rb") as f:
        st = os.fstat(f.fileno())
    data = media_command("ffprobe", ["-v", "error", "-protocol_whitelist", "file", "-of", "json", "-show_entries",
                                    "format=duration:stream=codec_type,width,height:stream_disposition=attached_pic", str(video)], 60)
    try:
        info = json.loads(data)
    except ValueError:
        raise ReviewError("ffprobe did not return valid media metadata") from None
    if not isinstance(info, dict):
        raise ReviewError("ffprobe did not return a media metadata object")
    streams = info.get("streams", [])
    picture = next((s for s in streams if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")), None)
    if picture is None:
        raise ReviewError(f"no video stream in {video.as_posix()}")
    try:
        duration = float(info["format"]["duration"])
    except (KeyError, TypeError, ValueError):
        duration = 0
    if not math.isfinite(duration) or duration <= 0:
        raise ReviewError(f"could not read a positive duration for {video.as_posix()}")
    return {"duration": duration, "width": picture.get("width"), "height": picture.get("height"),
            "has_audio": any(s.get("codec_type") == "audio" for s in streams), "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def estimate(model, duration, has_audio, prompt_chars):
    price = PRICES[model]
    video_tokens = math.ceil(duration * price["video_tps"])
    audio_tokens = math.ceil(duration * price["audio_tps"]) if has_audio else 0
    prompt_tokens = math.ceil(prompt_chars / 4) + 200
    output_tokens = 1500
    amount = token_cost(model, video_tokens + audio_tokens + prompt_tokens, output_tokens)
    return {"amount": amount, "currency": "USD", "video_tokens": video_tokens, "audio_tokens": audio_tokens,
            "prompt_tokens": prompt_tokens, "output_tokens": output_tokens}


def token_cost(model, input_tokens, output_tokens):
    price = PRICES[model]
    return round((input_tokens * price["input"] + output_tokens * price["output"]) / 1_000_000, 6)


def settled_cost(model, answer, fallback):
    usage = answer.get("usageMetadata") if isinstance(answer, dict) else None
    fields = ("promptTokenCount", "candidatesTokenCount", "thoughtsTokenCount")
    if isinstance(usage, dict) and any(field in usage for field in fields):
        counts = [usage.get(field, 0) for field in fields]
        if all(type(n) is int and n >= 0 for n in counts):
            try:
                amount = token_cost(model, counts[0], counts[1] + counts[2])
            except OverflowError:
                amount = math.inf
            if math.isfinite(amount):
                return {"amount": amount, "currency": "USD", "source": "usage"}
    return {"amount": fallback, "currency": "USD", "source": "estimate"}


def prompt_for(project, media, focus):
    audio = "has an audio track" if media["has_audio"] else "has no audio track"
    prompt = f"{PROMPT}\n\nThe film is {media['duration']:g} seconds long and {audio}."
    if project is not None:
        brief = (project / "BRIEF.md").read_text(encoding="utf-8", errors="replace")
        brief = re.sub(r"<!--.*?(?:-->|\Z)", "", brief, flags=re.S).strip()[:1500]
        if brief:
            prompt += f"\n\nProject brief for context:\n{brief}"
    if focus:
        prompt += f"\n\nPay particular attention to:\n{focus}"
    return prompt


def inline_video(video, media, max_mb):
    cap = int(max_mb * MIB)
    too_big = f"video exceeds the {max_mb:g} MiB inline limit after conversion: raise --max-mb or review a shorter segment"
    with tempfile.TemporaryDirectory(prefix="vh-av-review-") as folder:
        source = video
        if video.suffix.lower() != ".mp4" or media["size"] > cap:
            source = Path(folder) / "review.mp4"
            fps = 1 if media["duration"] >= 180 else 2
            scale = "scale='min(640,iw)':'min(640,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
            sound = ["-map", "0:a:0", "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-ar", "48000"] if media["has_audio"] else ["-an"]
            media_command("ffmpeg", ["-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file", "-i", str(video),
                                     "-map", "0:V:0", "-vf", f"fps='min({fps},source_fps)':round=up,{scale}",
                                     "-c:v", "libx264", "-crf", "32", "-pix_fmt", "yuv420p", *sound,
                                     "-movflags", "+faststart", str(source)], 600)
        with source.open("rb") as f:
            size = os.fstat(f.fileno()).st_size
            if size > cap:
                raise ReviewError(too_big)
            data = f.read(size + 1)
        if len(data) > cap:
            raise ReviewError(too_big)
        if film_changed(media, video.stat()):
            raise ReviewError(f"{video.as_posix()} changed during preparation: run av-review again on the new version")
        return base64.b64encode(data).decode("ascii")


def paid_review(root, stem, model, amount, url, body, opener, secret):
    with budget.hold(root, amount, "USD", f"av-review {stem} ({model})", tool=PROG) as h:
        try:
            answer = fetch.post_json(url, body, opener, secret=secret, timeout=300)
        except fetch.FetchError as e:
            if e.status is not None and 400 <= e.status < 600:
                h.settle(0)
                raise ReviewError(f"Gemini returned HTTP {e.status}") from None
            if not e.sent:
                h.settle(0)
                raise ReviewError("could not connect to the Gemini API") from None
            raise ReviewError(uncertain_cost(amount)) from None
        except (http.client.HTTPException, OSError):
            raise ReviewError(uncertain_cost(amount)) from None
        cost = settled_cost(model, answer, amount)
        h.settle(cost["amount"])
    return answer, cost


def uncertain_cost(amount):
    return f"Gemini's response was interrupted or unreadable. The estimate (${amount:.6f}) stays as spent. Check the provider's usage."


def review_of(answer, has_audio, secret):
    try:
        parts = answer["candidates"][0]["content"]["parts"]
        text = "".join(p["text"] for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str) and not p.get("thought")).strip()
        fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.S | re.I)
        review = json.loads(fence[1] if fence else text)
    except (KeyError, IndexError, TypeError, ValueError):
        raise ReviewError("Gemini returned no readable JSON review", "invalid") from None

    schema = schemalite.load(SCHEMA)
    fields = {k: schema["properties"][k] for k in REVIEW_FIELDS}
    problems = schemalite.problems({**schema, "required": REVIEW_FIELDS, "properties": fields}, review)
    if problems:
        raise ReviewError(f"invalid Gemini review: {fetch.scrub(problems[0], secret)}", "invalid")
    defs = schema["$defs"]
    scores = {k: review["scores"][k] for k in defs["scores"]["required"]}
    for name, value in scores.items():
        if value is None and name in AUDIO_SCORES and not has_audio:
            continue
        if value is None or not 1 <= value <= 10:
            raise ReviewError(f"invalid Gemini review: {name} must be between 1 and 10", "invalid")

    records = {}
    for field, name in (("findings", "finding"), ("watch_points", "watch_point")):
        records[field] = []
        for index, row in enumerate(review[field]):
            t, t1 = row["t"], row["t1"]
            if any(v is not None and not 0 <= v <= sys.float_info.max for v in (t, t1)) or (t is not None and t1 is not None and t1 < t):
                raise ReviewError(f"invalid Gemini review: {field}[{index}] has invalid timestamps", "invalid")
            records[field].append({k: fetch.scrub(row[k], secret) if k in ("message", "suggestion", "why") else row[k]
                                   for k in defs[name]["required"]})
    return {"scores": scores, "summary": fetch.scrub(review["summary"], secret), **records}


def save(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=path.parent,
                                         prefix=".av-review-", suffix=".tmp", delete=False) as f:
            temp = Path(f.name)
            json.dump(record, f, ensure_ascii=False, allow_nan=False, indent=1)
            f.write("\n")
        os.replace(temp, path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def span(row):
    if row["t"] is None:
        return "whole film"
    return f"{row['t']:.2f}s" + (f"–{row['t1']:.2f}s" if row["t1"] is not None else "")


def show_review(rec, out):
    cost = "offline replay, $0" if rec["replayed"] else f"${rec['cost']['amount']:.6f} ({rec['cost']['source']})"
    print(f"av-review: {rec['video']} · {rec['model']} · {rec['duration']:g} s · {cost}", file=out)
    print(f"  {rec['summary']}", file=out)
    print("  " + " · ".join(f"{k} {v:g}/10" if v is not None else f"{k} —" for k, v in rec["scores"].items()), file=out)
    print("  " + ", ".join(f"{n} {k}" for k, n in rec["counts"].items()), file=out)
    for finding in sorted(rec["findings"], key=lambda f: SEVERITIES.index(f["severity"]))[:5]:
        print(f"  {span(finding)} · {finding['severity']} · {finding['category']} · {finding['message']}", file=out)
        if finding["suggestion"]:
            print(f"    {finding['suggestion']}", file=out)
    if rec["watch_points"]:
        print("  建议重点听/看 (watch or listen):", file=out)
        for point in rec["watch_points"]:
            print(f"    {span(point)} · {point['why']}", file=out)
    print(f"  saved {rec['record']}", file=out)


def cmd_review(a, out):
    video, project = target_of(a.target)
    root = project or video.parent  # standalone reviews share the source directory's spend log and LOCAL.md default
    default = record_path(video, project)
    try:
        dest = a.out.expanduser().absolute() if a.out is not None else default
    except RuntimeError as e:
        raise ReviewError(str(e), "usage", 2) from None
    resolved = dest.resolve()
    if resolved == video or dest.is_dir():
        raise ReviewError("--out must name a record file distinct from the source video", "usage", 2)
    if resolved in {(root / budget.SPEND).resolve(), (root / budget.LOCK).resolve()}:
        raise ReviewError("choose a different --out path to keep the budget's spend log and lock intact", "usage", 2)
    media = probe(video)
    secret = None
    if not a.dry_run and a.offline is None:
        key = keys.get("GEMINI_API_KEY")
        if not key:
            print(keys.stopping("GEMINI_API_KEY", "av-review"), file=sys.stderr)
            return 2
        secret = {"x-goog-api-key": key}
    prompt = fetch.scrub(prompt_for(project, media, a.focus), secret)
    plan = estimate(a.model, media["duration"], media["has_audio"], len(prompt))
    verdict = budget.check(root, plan["amount"], "USD")
    if project is None and verdict["from"] is None:
        verdict["message"] = (f"paid call refused: no default budget for this video. Write - Default budget: "
                              f"${plan['amount']:.6f} (or more) in LOCAL.md")
    common = activity._text({"video": ledger.rel(root, video) if project is not None else video.as_posix(),
                             "project": project.as_posix() if project is not None else None,
                             "record": ledger.rel(root, dest) if project is not None else dest.as_posix(),
                             "model": a.model, "duration": media["duration"], "has_audio": media["has_audio"]})
    if a.dry_run:
        print(f"av-review --dry-run: {common['video']} · {a.model} · {media['duration']:g} s · about ${plan['amount']:.6f}", file=out)
        print(f"  {verdict['message']}", file=out)
        return emit(a, payload("dry-run", {**common, "max_mb": a.max_mb, "estimate": plan,
                                           "budget": {k: verdict[k] for k in BUDGET_FIELDS}}))
    replayed = a.offline is not None
    if not verdict["ok"] and (project is not None or not replayed):
        raise ReviewError(verdict["message"], "refused")
    opener = fetch.opener_from(a.offline)
    data = inline_video(video, media, a.max_mb)
    url = f"{API}/{a.model}:generateContent"
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}, {"inlineData": {"mimeType": "video/mp4", "data": data}}]}],
            "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}}
    if replayed:
        answer = fetch.post_json(url, body, opener)
        cost = {"amount": 0, "currency": "USD", "source": "offline"}
    else:
        answer, cost = paid_review(root, default.name.removesuffix(".av-review.json"), a.model, plan["amount"], url, body, opener, secret)
    review = review_of(answer, media["has_audio"], secret)
    now = time.time()
    counts = {k: sum(row["severity"] == k for row in review["findings"]) for k in SEVERITIES}
    rec = payload("review", {**common, "t": now, "at": datetime.fromtimestamp(now).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z"),
                             "size": media["size"], "mtime_ns": media["mtime_ns"], "replayed": replayed, "cost": cost,
                             "counts": counts, **review})
    save(dest, rec)
    if project is not None:
        activity.note(f"{rec['video']} · {counts['fail']} fail, {counts['warn']} warn", [dest])
    show_review(rec, out)
    return emit(a, rec)


def payload(mode, content):
    return activity._text({"version": 1, "tool": PROG, "mode": mode, **content})


def emit(a, content):
    if a.json:
        print(json.dumps(content, ensure_ascii=False, allow_nan=False, indent=1))
    return 0


def main(argv):
    ap = argparse.ArgumentParser(prog=PROG, description=__doc__, allow_abbrev=False,
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="A project name or folder selects the newest MP4 in the first group with a film:\n"
                                        "out/final/, out/final*.mp4, out/draft*.mp4, out/*.mp4. The live review sends\n"
                                        "the video and an excerpt of BRIEF.md to Gemini. The record goes into\n"
                                        "out/check/<name>.av-review.json in a project, or beside a standalone video.\n"
                                        "Standalone paid reviews use the LOCAL.md default and the video folder's spend log.\n"
                                        "--json prints one versioned object (mode: review, dry-run or prices). A review\n"
                                        "has scores, summary, counts, findings and watch_points. The human report goes\n"
                                        "to stderr with --json.")
    ap.add_argument("target", nargs="?", metavar="VIDEO|PROJECT")
    ap.add_argument("--model", choices=PRICES, default=DEFAULT_MODEL, help=f"review model (default: {DEFAULT_MODEL})")
    ap.add_argument("--focus", help="what to pay particular attention to")
    ap.add_argument("--out", type=Path, metavar="FILE", help="save the review record here")
    ap.add_argument("--max-mb", type=float, default=15, help="maximum inline video size in MiB (default: 15)")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="show the estimate and budget verdict without writing or calling Gemini")
    mode.add_argument("--prices", action="store_true", help="list the models and their token prices")
    ap.add_argument("--offline", type=Path, metavar="DIR", help="replay DIR/responses.json. The project budget still applies, with zero spend")
    ap.add_argument("--json", action="store_true", help="print the machine-readable result to stdout")
    a = ap.parse_args(argv)
    out = sys.stderr if a.json else sys.stdout
    if a.prices:
        print(f"av-review prices · USD per 1M tokens · checked {PRICES_CHECKED}", file=out)
        for model, price in PRICES.items():
            print(f"  {model:<18} ${price['input']:.2f} input · ${price['output']:.2f} output · "
                  f"{price['video_tps']} video and {price['audio_tps']} audio tokens/s (estimate)", file=out)
        return emit(a, payload("prices", {"checked": PRICES_CHECKED, "currency": "USD", "models": PRICES}))
    if not a.target:
        ap.error("give a video or project, or use --prices")
    if a.max_mb <= 0 or not math.isfinite(a.max_mb * MIB):
        ap.error("--max-mb must be a positive finite size")
    try:
        return cmd_review(a, out)
    except ReviewError as e:
        return jsonerr.fail(e.code, f"{PROG}: {e}", rc=e.rc)
    except A.Usage as e:
        return jsonerr.fail(e.code, f"{PROG}: {e}")
    except budget.Refused as e:
        return jsonerr.fail("refused", f"{PROG}: {e}", rc=1)
    except (OSError, fetch.FetchError) as e:
        return jsonerr.fail("failed", f"{PROG}: {activity._text(str(e))}", rc=1)


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        sys.exit(jsonerr.guard(lambda: main(sys.argv[1:])))
    except BrokenPipeError:
        sys.exit(0)
