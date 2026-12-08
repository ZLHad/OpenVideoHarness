"""bin/vh av-review: review a rendered video's picture and sound together with Gemini."""
import argparse
import base64
from datetime import datetime, timezone
from fractions import Fraction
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
import checkrec
import jsonerr
import keys
import platform_env
import schemalite
from assets import assets as A, budget, fetch, ledger

PROG = "bin/vh av-review"
API = "https://generativelanguage.googleapis.com/v1beta/models"
SCHEMA = Path(__file__).resolve().parent / "schemas" / "av-review.schema.json"
DEFAULT_MODEL = "gemini-3.8-flash"
# USD per 1M tokens on the standard paid tier, one input rate for text, video and audio; output includes thinking.
# A model's periods start on their "from" day (UTC) and the first also prices any earlier day. A prompt over
# long_context.above tokens is priced at the long-context rates, its output too.
PRICES_CHECKED = "2026-12-08"
PRICES_SOURCE = "https://aistudio.google.com/docs/pricing"
VIDEO_TPS = 300   # tokens a second of video: about 100 at the default media resolution, about 300 at high; the higher is held
AUDIO_TPS = 32
PRICES = {
    DEFAULT_MODEL: {"video_tps": VIDEO_TPS, "audio_tps": AUDIO_TPS, "periods": [
        {"from": PRICES_CHECKED, "input": 0.75, "output": 3.75},
        {"from": "2027-01-01", "input": 1.50, "output": 7.50}]},
    "gemini-3.1-pro-preview": {"video_tps": VIDEO_TPS, "audio_tps": AUDIO_TPS, "periods": [
        {"from": PRICES_CHECKED, "input": 2.00, "output": 12.00, "long_context": {"above": 200_000, "input": 4.00, "output": 18.00}}]},
}
MAX_OUTPUT_TOKENS = 8192   # the reply's cap, thinking included: the estimate prices all of it
THINKING_LEVEL = "low"
MIB = 1024 * 1024
REQUEST_LIMIT = 20_000_000   # bytes in one inline request (larger media go through the Files API, not used here)
ENVELOPE = 64 * 1024   # room kept for the prompt and the JSON around the base64 video
MAX_MB_LIMIT = math.floor((REQUEST_LIMIT - ENVELOPE) * 3 / 4 / MIB * 100) / 100   # the largest video whose base64 fits
DEFAULT_MAX_MB = 14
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
  concrete observation and a practical revision for each finding, with the most important first. Give at most 12.
- watch_points: an array of objects with t, t1, why. Name the moments worth watching or listening to by hand, at most 8.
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
    """out/check/<name>.av-review.json, <name> as bin/vh check's record has it (checkrec.record_path); beside a standalone video."""
    if project is None:
        return video.with_suffix(".av-review.json")
    stem = checkrec.record_path(video, project.resolve()).name.removesuffix(".check.json")
    return project / "out" / "check" / f"{stem}.av-review.json"


def raw_path(record):
    """Where a paid reply that is no valid review is kept: <name>.av-review.raw.json beside the record."""
    return record.with_name(record.name.removesuffix(".av-review.json") + ".av-review.raw.json")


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


def frame_rate(text):
    """ffprobe's "30000/1001" as a Fraction, or None for 0/0 and anything unreadable."""
    num, _, den = str(text or "").partition("/")
    try:
        rate = Fraction(int(num), int(den or 1))
    except (ValueError, ZeroDivisionError):
        return None
    return rate if rate > 0 else None


def probe(video):
    with video.open("rb") as f:
        st = os.fstat(f.fileno())
    data = media_command("ffprobe", ["-v", "error", "-protocol_whitelist", "file", "-of", "json", "-show_entries",
                                    "format=duration:stream=codec_type,width,height,avg_frame_rate,r_frame_rate:"
                                    "stream_disposition=attached_pic", str(video)], 60)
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
            "frame_rate": frame_rate(picture.get("avg_frame_rate")) or frame_rate(picture.get("r_frame_rate")),
            "has_audio": any(s.get("codec_type") == "audio" for s in streams), "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def call_day():
    """The UTC day of the call: it picks the price period."""
    return datetime.now(timezone.utc).date()


def priced(model, day, prompt_tokens):
    """The rates of a call on this UTC day with a prompt of this many tokens: {"date", "period", "tier", "input", "output"}."""
    periods = PRICES[model]["periods"]
    date = day.isoformat()
    period = next((p for p in reversed(periods) if p["from"] <= date), periods[0])
    rates = period
    long = period.get("long_context")
    if long and prompt_tokens > long["above"]:
        rates = long
    return {"date": date, "period": period["from"], "tier": "long_context" if rates is long else "standard",
            "input": rates["input"], "output": rates["output"]}


def token_cost(rates, input_tokens, output_tokens):
    return round((input_tokens * rates["input"] + output_tokens * rates["output"]) / 1_000_000, 6)


def estimate(model, day, duration, has_audio, prompt):
    """The most the call can cost: video and audio at their token rates, no fewer tokens than the prompt has UTF-8 bytes
    (and some framing), and a reply that uses the whole output cap."""
    price = PRICES[model]
    video_tokens = math.ceil(duration * price["video_tps"])
    audio_tokens = math.ceil(duration * price["audio_tps"]) if has_audio else 0
    prompt_tokens = len(prompt.encode("utf-8")) + 300
    input_tokens = video_tokens + audio_tokens + prompt_tokens
    rates = priced(model, day, input_tokens)
    return {"amount": token_cost(rates, input_tokens, MAX_OUTPUT_TOKENS), "currency": "USD", "video_tokens": video_tokens,
            "audio_tokens": audio_tokens, "prompt_tokens": prompt_tokens, "output_tokens": MAX_OUTPUT_TOKENS, "priced": rates}


def settled_cost(model, day, answer, plan):
    """What the call cost by the answer's usageMetadata: the prompt's tokens at the input rate, the reply's and the
    thinking's at the output rate. Usage without the prompt's count, or without the reply's when there is a reply (a count
    of 0 is left out of the JSON, a reply's is not), would price a part of the call: the estimate stays."""
    held = {"amount": plan["amount"], "currency": "USD", "source": "estimate", "estimate": plan["amount"],
            "priced": plan["priced"], "over_estimate": False}
    usage = answer.get("usageMetadata") if isinstance(answer, dict) else None
    if not isinstance(usage, dict):
        return held
    counts = [usage.get("promptTokenCount"), usage.get("candidatesTokenCount", 0), usage.get("thoughtsTokenCount", 0)]
    if not all(type(n) is int and n >= 0 for n in counts) or counts[0] == 0:
        return held
    if "candidatesTokenCount" not in usage and replied(answer):
        return held
    rates = priced(model, day, counts[0])
    try:
        amount = token_cost(rates, counts[0], counts[1] + counts[2])
    except OverflowError:
        return held
    if not math.isfinite(amount):
        return held
    return {"amount": amount, "currency": "USD", "source": "usage", "estimate": plan["amount"], "priced": rates,
            "tokens": {"input": counts[0], "output": counts[1], "thoughts": counts[2]},
            "over_estimate": amount > plan["amount"] + budget.EPS}


def replied(answer):
    """Whether the answer carries any reply text."""
    try:
        return any(isinstance(p, dict) and p.get("text") for c in answer["candidates"] for p in c["content"]["parts"])
    except (KeyError, TypeError):
        return False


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


def too_big(size, max_mb):
    way = f"raise --max-mb (at most {MAX_MB_LIMIT:g}) or review a shorter segment" if max_mb < MAX_MB_LIMIT else "review a shorter segment"
    return f"the video is {size / MIB:.2f} MiB after conversion, over --max-mb {max_mb:g}: {way}"


def inline_video(video, media, max_mb):
    cap = int(max_mb * MIB)
    with tempfile.TemporaryDirectory(prefix="vh-av-review-") as folder:
        source = video
        if video.suffix.lower() != ".mp4" or media["size"] > cap:
            source = Path(folder) / "review.mp4"
            fps = Fraction(1 if media["duration"] >= 180 else 2)
            if media.get("frame_rate"):
                fps = min(fps, media["frame_rate"])
            scale = "scale='min(640,iw)':'min(640,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2"
            sound = ["-map", "0:a:0", "-c:a", "aac", "-b:a", "64k", "-ac", "1", "-ar", "48000"] if media["has_audio"] else ["-an"]
            media_command("ffmpeg", ["-nostdin", "-v", "error", "-y", "-protocol_whitelist", "file", "-i", str(video),
                                     "-map", "0:V:0", "-vf", f"fps={fps.numerator}/{fps.denominator}:round=up,{scale}",
                                     "-c:v", "libx264", "-crf", "32", "-pix_fmt", "yuv420p", *sound,
                                     "-movflags", "+faststart", str(source)], 600)
        with source.open("rb") as f:
            size = os.fstat(f.fileno()).st_size
            if size > cap:
                raise ReviewError(too_big(size, max_mb))
            data = f.read(size + 1)
        if len(data) > cap:
            raise ReviewError(too_big(len(data), max_mb))
        if checkrec.film_changed(media, video.stat()):
            raise ReviewError(f"{video.as_posix()} changed during preparation: run av-review again on the new version")
        return base64.b64encode(data).decode("ascii")


def request_body(prompt, data):
    """The generateContent request, and its size in bytes as it is sent (the base64 needs no escaping in JSON)."""
    config = {"responseMimeType": "application/json", "maxOutputTokens": MAX_OUTPUT_TOKENS,
              "thinkingConfig": {"thinkingLevel": THINKING_LEVEL}}
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}, {"inlineData": {"mimeType": "video/mp4", "data": ""}}]}],
            "generationConfig": config}
    size = len(json.dumps(body).encode("utf-8")) + len(data)
    body["contents"][0]["parts"][1]["inlineData"]["data"] = data
    return body, size


def paid_review(root, stem, model, plan, url, body, opener, secret, day):
    """The call under a hold of the estimate. An HTTP error answer and a request that never left settle at 0; a timeout or
    an unreadable answer keeps the estimate, as it may have been billed; an answer settles at its usage, even when that is
    more than was held, so the spend log says what it cost."""
    with budget.hold(root, plan["amount"], "USD", f"av-review {stem} ({model})", tool=PROG) as h:
        try:
            answer = fetch.post_json(url, body, opener, secret=secret, timeout=300)
        except fetch.FetchError as e:
            reason = activity._text(fetch.scrub(str(e), secret))
            if e.status is not None and 400 <= e.status < 600:
                h.settle(0)
                raise ReviewError(f"Gemini returned HTTP {e.status}, not billed (the hold is settled at $0): {reason}") from None
            if not e.sent:
                h.settle(0)
                raise ReviewError(f"could not reach the Gemini API, nothing was sent or billed: {reason}") from None
            raise ReviewError(uncertain_cost(plan["amount"], reason)) from None
        except (http.client.HTTPException, OSError) as e:
            raise ReviewError(uncertain_cost(plan["amount"], activity._text(fetch.scrub(str(e) or type(e).__name__, secret)))) from None
        cost = settled_cost(model, day, answer, plan)
        h.settle(cost["amount"])
    return answer, cost


def uncertain_cost(amount, reason):
    return (f"Gemini's response was interrupted or unreadable ({reason}). It may have been billed, so the estimate "
            f"(${amount:.6f}) stays as spent. Check the provider's usage.")


def review_of(answer, media, secret):
    """The review in Gemini's answer, checked against the record's schema. A time past the film's end is moved to the end
    and its row marked "clamped": a paid reply is not thrown away for it."""
    try:
        candidate = answer["candidates"][0]
        finish = candidate.get("finishReason")
    except (KeyError, IndexError, TypeError, AttributeError):
        feedback = answer.get("promptFeedback") if isinstance(answer, dict) else None
        blocked = feedback.get("blockReason") if isinstance(feedback, dict) else None
        raise ReviewError("Gemini returned no candidate" + (f": the prompt was blocked ({activity._text(str(blocked))[:60]})" if blocked else ""),
                          "invalid") from None
    if finish == "MAX_TOKENS":
        raise ReviewError(f"Gemini's reply was cut off at the {MAX_OUTPUT_TOKENS}-token output cap (finishReason MAX_TOKENS)", "invalid")
    try:
        parts = candidate["content"]["parts"]
        text = "".join(p["text"] for p in parts if isinstance(p, dict) and isinstance(p.get("text"), str) and not p.get("thought")).strip()
        fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.S | re.I)
        review = json.loads(fence[1] if fence else text)
    except (KeyError, IndexError, TypeError, ValueError):
        why = f" (finishReason {activity._text(str(finish))[:60]})" if finish not in (None, "STOP") else ""
        raise ReviewError(f"Gemini returned no readable JSON review{why}", "invalid") from None

    schema = schemalite.load(SCHEMA)
    fields = {k: schema["properties"][k] for k in REVIEW_FIELDS}
    problems = schemalite.problems({**schema, "required": REVIEW_FIELDS, "properties": fields}, review)
    if problems:
        raise ReviewError(f"invalid Gemini review: {fetch.scrub(problems[0], secret)}", "invalid")
    defs = schema["$defs"]
    scores = {k: review["scores"][k] for k in defs["scores"]["required"]}
    for name, value in scores.items():
        if value is None and name in AUDIO_SCORES and not media["has_audio"]:
            continue
        if value is None or not 1 <= value <= 10:
            raise ReviewError(f"invalid Gemini review: {name} must be between 1 and 10", "invalid")

    records, end = {}, media["duration"]
    for field, name in (("findings", "finding"), ("watch_points", "watch_point")):
        records[field] = []
        for index, row in enumerate(review[field]):
            t, t1 = row["t"], row["t1"]
            if any(v is not None and not 0 <= v <= sys.float_info.max for v in (t, t1)) or (t is not None and t1 is not None and t1 < t):
                raise ReviewError(f"invalid Gemini review: {field}[{index}] has invalid timestamps", "invalid")
            kept = {k: fetch.scrub(row[k], secret) if k in ("message", "suggestion", "why") else row[k] for k in defs[name]["required"]}
            past = [k for k in ("t", "t1") if kept[k] is not None and kept[k] > end]
            if past:
                kept.update({k: end for k in past}, clamped=True)
            records[field].append(kept)
    return {"scores": scores, "summary": fetch.scrub(review["summary"], secret), **records}


def scrubbed(value, secret):
    """A reply as it may be kept: the key taken out of every string, and a number JSON cannot hold as its text."""
    if isinstance(value, str):
        return activity._text(fetch.scrub(value, secret))
    if isinstance(value, list):
        return [scrubbed(v, secret) for v in value]
    if isinstance(value, dict):
        return {scrubbed(k, secret): scrubbed(v, secret) for k, v in value.items()}
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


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


def spent_words(cost):
    words = f"${cost['amount']:.6f} " + ("by its usage" if cost["source"] == "usage" else "(the estimate held)")
    if cost.get("over_estimate"):
        words += f", more than the ${cost['estimate']:.6f} held"
    return words


def kept_reply(error, cost, answer, path, shown, common, media, secret, root):
    """A paid reply that is no valid review, saved after the hold is settled; the error says what it cost and where it is."""
    now = time.time()
    raw = payload("raw", {**common, "t": now, "at": datetime.fromtimestamp(now).astimezone().strftime("%Y-%m-%dT%H:%M:%S%z"),
                          "size": media["size"], "mtime_ns": media["mtime_ns"], "error": str(error), "cost": cost,
                          "answer": scrubbed(answer, secret)})
    try:
        save(path, raw)
        where = f"Gemini's reply is saved in {shown(path)}"
    except (OSError, ValueError) as e:
        where = f"Gemini's reply could not be saved ({activity._text(str(e))})"
    return ReviewError(f"{error}. The call cost {spent_words(cost)}, recorded in {shown(root / budget.SPEND)}. {where}",
                       error.code, error.rc)


def span(row):
    if row["t"] is None:
        return "whole film"
    return f"{row['t']:.2f}s" + (f"–{row['t1']:.2f}s" if row["t1"] is not None else "")


def show_review(rec, out):
    cost = rec["cost"]
    if rec["replayed"]:
        said = "offline replay, $0"
    else:
        rates = cost["priced"]
        said = (f"${cost['amount']:.6f} ({cost['source']}, prices of {rates['date']}"
                + (", the long-context tier" if rates["tier"] == "long_context" else "") + ")")
    print(f"av-review: {rec['video']} · {rec['model']} · {rec['duration']:g} s · {said}", file=out)
    if cost.get("over_estimate"):
        print(f"  note: the call cost more than the ${cost['estimate']:.6f} held; the spend log has what it cost", file=out)
    clamped = sum(bool(row.get("clamped")) for row in rec["findings"] + rec["watch_points"])
    if clamped:
        print(f"  note: {clamped} {'row names' if clamped == 1 else 'rows name'} a time past the film's end; moved to "
              f"{rec['duration']:g} s and marked clamped", file=out)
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
    day = call_day()
    prompt = fetch.scrub(prompt_for(project, media, a.focus), secret)
    plan = estimate(a.model, day, media["duration"], media["has_audio"], prompt)
    verdict = budget.check(root, plan["amount"], "USD")
    if project is None and verdict["from"] is None:
        verdict["message"] = (f"paid call refused: no default budget for this video. Write - Default budget: "
                              f"${plan['amount']:.6f} (or more) in LOCAL.md")
    shown = (lambda p: ledger.rel(root, p)) if project is not None else (lambda p: p.as_posix())
    common = activity._text({"video": shown(video), "project": project.as_posix() if project is not None else None,
                             "record": shown(dest), "model": a.model, "duration": media["duration"], "has_audio": media["has_audio"]})
    if a.dry_run:
        print(f"av-review --dry-run: {common['video']} · {a.model} · {media['duration']:g} s · at most ${plan['amount']:.6f} "
              f"(prices of {plan['priced']['date']}, a whole {MAX_OUTPUT_TOKENS}-token reply)", file=out)
        print(f"  {verdict['message']}", file=out)
        return emit(a, payload("dry-run", {**common, "max_mb": a.max_mb, "estimate": plan,
                                           "budget": {k: verdict[k] for k in BUDGET_FIELDS}}))
    replayed = a.offline is not None
    if not verdict["ok"] and (project is not None or not replayed):
        raise ReviewError(verdict["message"], "refused")
    opener = fetch.opener_from(a.offline)
    body, size = request_body(prompt, inline_video(video, media, a.max_mb))
    if size > REQUEST_LIMIT:
        raise ReviewError(f"the request would be {size / 1e6:.1f} MB with the video in base64, over Gemini's "
                          f"{REQUEST_LIMIT / 1e6:g} MB inline limit: lower --max-mb, shorten --focus or review a shorter segment")
    url = f"{API}/{a.model}:generateContent"
    stem = default.name.removesuffix(".av-review.json")
    if replayed:
        answer = fetch.post_json(url, body, opener)
        cost = {"amount": 0, "currency": "USD", "source": "offline"}
    else:
        answer, cost = paid_review(root, stem, a.model, plan, url, body, opener, secret, day)
    try:
        review = review_of(answer, media, secret)
    except ReviewError as e:
        if replayed:
            raise
        raw = raw_path(default)
        raise kept_reply(e, cost, answer, raw, shown, common, media, secret, root) from None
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


def show_prices(out):
    print(f"av-review prices · USD per 1M tokens, standard paid tier, output with thinking · checked {PRICES_CHECKED} "
          f"against {PRICES_SOURCE}", file=out)
    for model, price in PRICES.items():
        for n, period in enumerate(price["periods"]):
            line = f"from {period['from']}: ${period['input']:.2f} input · ${period['output']:.2f} output"
            long = period.get("long_context")
            if long:
                line += f"; a prompt over {long['above']:,} tokens: ${long['input']:.2f} · ${long['output']:.2f}"
            print(f"  {model if n == 0 else '':<24} {line}", file=out)
    print(f"  A call is priced by its UTC date. Estimates count {VIDEO_TPS} video and {AUDIO_TPS} audio tokens a second, "
          f"the prompt's bytes\n  and the whole {MAX_OUTPUT_TOKENS}-token reply cap (thinking level {THINKING_LEVEL}); "
          "a call settles at the usage Gemini reports.", file=out)


def parse_args(argv):
    ap = argparse.ArgumentParser(prog=PROG, description=__doc__, allow_abbrev=False,
                                 formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="A project name or folder selects the newest MP4 in the first group with a film:\n"
                                        "out/final/, out/final*.mp4, out/draft*.mp4, out/*.mp4. The live review sends\n"
                                        "the video and an excerpt of BRIEF.md to Gemini. The record goes into\n"
                                        "out/check/<name>.av-review.json in a project (<name> as bin/vh check names its\n"
                                        "record: out/final/a.mp4 is final-a, media/a.mp4 is media-a), or beside a standalone\n"
                                        "video. Standalone paid reviews use the LOCAL.md default and the video folder's spend log.\n"
                                        "A paid call holds its estimate (the whole output cap included), then settles at the\n"
                                        "usage Gemini reports, even above the hold. A reply that is no valid review is kept in\n"
                                        "<name>.av-review.raw.json beside the record, and the error says what it cost.\n"
                                        "--json prints one versioned object (mode: review, dry-run or prices). A review\n"
                                        "has scores, summary, counts, findings and watch_points. The human report goes\n"
                                        "to stderr with --json.")
    ap.add_argument("target", nargs="?", metavar="VIDEO|PROJECT")
    ap.add_argument("--model", choices=PRICES, default=DEFAULT_MODEL,
                    help=f"review model (default: {DEFAULT_MODEL}; gemini-3.1-pro-preview looks deeper and costs more)")
    ap.add_argument("--focus", help="what to pay particular attention to")
    ap.add_argument("--out", type=Path, metavar="FILE", help="save the review record here")
    ap.add_argument("--max-mb", type=float, default=DEFAULT_MAX_MB,
                    help=f"largest video to send, in MiB before base64 (default: {DEFAULT_MAX_MB}, at most {MAX_MB_LIMIT:g}): "
                         f"the raw size whose base64 and request fit Gemini's {REQUEST_LIMIT / 1e6:g} MB inline cap. "
                         "A larger film is made smaller first")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="show the estimate and budget verdict without writing or calling Gemini")
    mode.add_argument("--prices", action="store_true", help="list the models, their token prices by date, and where they were checked")
    ap.add_argument("--offline", type=Path, metavar="DIR", help="replay DIR/responses.json. The project budget still applies, with zero spend")
    ap.add_argument("--json", action="store_true", help="print the machine-readable result to stdout")
    a = ap.parse_args(argv)
    if not a.prices and not a.target:
        ap.error("give a video or project, or use --prices")
    if not 0 < a.max_mb <= MAX_MB_LIMIT:
        ap.error(f"--max-mb must be above 0 and at most {MAX_MB_LIMIT:g}: the base64 of a larger video does not fit "
                 f"Gemini's {REQUEST_LIMIT / 1e6:g} MB inline request")
    return a


def main(argv):
    a = parse_args(argv)
    out = sys.stderr if a.json else sys.stdout
    if a.prices:
        show_prices(out)
        return emit(a, payload("prices", {"checked": PRICES_CHECKED, "source": PRICES_SOURCE, "currency": "USD",
                                          "max_output_tokens": MAX_OUTPUT_TOKENS, "thinking_level": THINKING_LEVEL, "models": PRICES}))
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
