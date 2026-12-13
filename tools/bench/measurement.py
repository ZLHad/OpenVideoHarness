"""Read the artifacts a benchmark project already has and summarize their measurements."""
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

import checkrec   # record_path and film_changed: which check record is a film's, and whether the film changed since
import proxy   # film_of: the film bin/vh check <project> and bin/vh status take
from bench.bench_io import as_dict, as_list, number, optional_json

USAGE = ("wall_s", "tokens_in", "tokens_out", "cost_usd")
MOTION = ("moving", "still_share", "cuts")
OPENING = ("seconds", "events", "cuts", "starts", "first", "still_share", "least")
BRIEF_FIELDS = {"effort": "effort", "watch on": "watch_on", "pace": "pace", "output": "output"}
STRATEGY = {"strategy", "策略", "purpose", "目的", "audience", "观众"}
CONCEPT = re.compile(r"(?:concept|立意)(?:\s*[(（].*?[)）])?", re.I)
PLACEHOLDER = re.compile(r"(?:n/a|none|tbd|todo|pending|to be decided|placeholder|待定|未定|待填|待补充?|占位|无)[.。…]*", re.I)
FIELD = re.compile(r"\s*(?:[-*+]\s+)?([^:：]+?)\s*[:：]\s*(.*)$")
STALE = ("stale", "other_film")


class Unreadable(Exception):
    """A project file that is there but cannot be read as UTF-8 text."""


def read_text(path):
    """A text file without its UTF-8 byte order mark, or None when it is not there."""
    try:
        return path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return None
    except UnicodeDecodeError as exc:
        raise Unreadable(f"{path.as_posix()} is not UTF-8 text (byte {exc.start})") from None
    except OSError as exc:
        raise Unreadable(f"cannot read {path.as_posix()}: {exc.strerror or exc}") from None


def task_project(run_dir, task_id):
    """(meta, project folder or None, why there is none)."""
    folder = run_dir / "tasks" / task_id
    meta = as_dict(optional_json(folder / "meta.json"))
    specified = meta.get("project")
    if specified is not None:
        if not isinstance(specified, str) or not specified.strip():
            return meta, None, "meta.json project is empty: give the project folder, or null for tasks/<ID>/project"
        path = folder / Path(specified.strip()).expanduser()
        if not path.is_dir():
            return meta, None, f"meta.json project {specified!r} is not a folder ({path.as_posix()})"
    elif (folder / "project").is_dir():
        path = folder / "project"
    elif (folder / "BRIEF.md").is_file() or (folder / "out").is_dir():
        path = folder
    else:
        return meta, None, "no project: put it in tasks/<ID>/project or name it in meta.json"
    return meta, path.resolve(), None


def latest(paths):
    """Newest mtime, then lexicographically greatest filename."""
    return max((p for p in paths if p.is_file()), key=lambda p: (p.stat().st_mtime_ns, p.name), default=None)


def filled(value):
    """Written by someone: not empty, no template braces left ({…}), not a placeholder word (TBD, 待定 …)."""
    value = value.strip(" *`_#-\t")
    return bool(re.search(r"\w", value)) and not re.search(r"[{}]", value) and not PLACEHOLDER.fullmatch(value)


def brief_summary(text):
    if text is None:
        return None
    out = dict.fromkeys(BRIEF_FIELDS.values())
    out.update(has_strategy_block=False, has_concept=False)
    section = ""
    fence = None
    for line in re.sub(r"<!--.*?-->", "", text, flags=re.S).splitlines():
        fence_mark = re.match(r"\s*(`{3,}|~{3,})", line)
        if fence_mark:
            delimiter = fence_mark[1]
            if fence is None:
                fence = delimiter
            elif delimiter.startswith(fence):
                fence = None
            continue
        if fence:
            continue
        heading = re.match(r"\s*#{1,6}\s+(.+?)\s*#*\s*$", line)
        if heading:
            line = heading[1]   # a heading may carry a field too ("## Concept: …")
            section = line.strip(" *`").casefold()
        field = FIELD.match(line)
        content = line
        if field:
            key = field[1].strip(" *`").casefold()
            content = field[2].strip(" *`")
            if key in BRIEF_FIELDS and out[BRIEF_FIELDS[key]] is None and filled(content):
                out[BRIEF_FIELDS[key]] = content
            if CONCEPT.fullmatch(key):
                out["has_concept"] |= filled(content)
                continue
            if key in STRATEGY or key in BRIEF_FIELDS:
                out["has_strategy_block"] |= key in STRATEGY and filled(content)
                continue
        if heading:
            continue
        # A section counts once something is written under its heading, not for the heading alone.
        out["has_strategy_block"] |= section in STRATEGY and filled(content)
        out["has_concept"] |= bool(CONCEPT.fullmatch(section)) and filled(content)
    return out


def group_counts(rows, field):
    values = (as_dict(row).get(field) for row in rows)
    return dict(sorted(Counter(v for v in values if isinstance(v, str) and v).items()))


def check_metrics(record):
    """The typed part of a check record shared by private summaries and blind packets."""
    motion = record.get("motion")
    parsed_motion = None
    if isinstance(motion, dict):
        parsed_motion = {key: number(motion.get(key)) for key in MOTION}
        opening = motion.get("opening")
        if isinstance(opening, dict):
            parsed_motion["opening"] = {key: number(opening.get(key)) for key in OPENING}
            warn = opening.get("warn")
            parsed_motion["opening"]["warn"] = warn if isinstance(warn, bool) else None
    counts = as_dict(record.get("counts"))
    return {
        "verdict": "pass" if record.get("verdict") == "pass" else "fail",
        "exit": number(record.get("exit")),
        "counts": {key: number(counts.get(key)) for key in ("fail", "warn", "info")},
        "probe": {"duration": number(as_dict(record.get("probe")).get("duration"))},
        "motion": parsed_motion,
    }


def check_summary(record):
    checks = (as_dict(row).get("check") for row in as_list(record.get("skipped")))
    return {
        **check_metrics(record),
        "finding_kinds": group_counts(as_list(record.get("findings")), "kind"),
        "skipped": [check for check in checks if isinstance(check, str)],
    }


def av_summary(record):
    if not isinstance(record, dict):
        return None
    findings = as_list(record.get("findings"))
    return {
        "scores": {key: value for key, value in as_dict(record.get("scores")).items() if number(value) is not None},
        "findings": {"total": len(findings), "by_category": group_counts(findings, "category"),
                     "by_severity": group_counts(findings, "severity")},
    }


def record_name(film, project):
    """bin/vh check's name for a film's records: out/final.mp4 → final, out/review/sketch.mp4 → review-sketch."""
    try:
        return checkrec.record_path(film, project).name[:-len(".check.json")]
    except ValueError:   # on another drive (Windows): it has no record in this project
        return None


def freshness(record, record_stat, film, own):
    """current: the record checked the film as it is now · stale: the film changed since · other_film: the film has no
    record of its own and this one is another film's · unknown: no film in the project to compare with."""
    if film is None:
        return "unknown"
    if not own:
        return "other_film"
    film_stat = film.stat()
    changed = checkrec.film_changed(record, film_stat)
    if changed is None:   # a record from before size and mtime_ns were kept: by time, as bin/vh status reads it
        changed = record_stat.st_mtime_ns < film_stat.st_mtime_ns
    return "stale" if changed else "current"


def review_freshness(record, stat, project, film, own):
    """A review can share a flattened record name with another film. Check its project-relative video too."""
    if film is None:
        return "unknown"
    if not own:
        return "other_film"
    if number(as_dict(record).get("version")) != 1:
        return "unknown"
    # bin/vh av-review records always identify both the film and the revision they sampled.
    if "tool" in record or "mode" in record:
        if record.get("tool") != "bin/vh av-review" or record.get("mode") != "review":
            return "unknown"
        if not {"video", "size", "mtime_ns"} <= record.keys():
            return "unknown"
    if "video" in record:
        video = record["video"]
        if not isinstance(video, str) or not video:
            return "unknown"
        if project / video != film:
            return "other_film"
    # Only legacy records without either field can fall back to the date of the review.
    if "size" not in record and "mtime_ns" not in record:
        return freshness(record, stat, film, own)
    changed = checkrec.film_changed(record, film.stat())
    if changed is None:
        return "unknown"
    return "stale" if changed else "current"


def film_records(project):
    """The project's film (as bin/vh check <project> takes it: out/final* when there is one, else the newest), that film's
    check record and av-review, else the newest of each, with whether each is the film's own."""
    found = {"film": None, "sources": {}, "check": None, "av_review": None,
             "check_freshness": None, "av_review_freshness": None}
    if project is None:
        return found
    folder = project / "out" / "check"
    film = proxy.newest_film(project)
    name = record_name(film, project) if film is not None else None
    found["film"] = film
    for key, suffix, summarize in (("check", ".check.json", check_summary), ("av_review", ".av-review.json", av_summary)):
        own = folder / f"{name}{suffix}" if name else None
        path = own if own is not None and own.is_file() else latest(folder.glob(f"*{suffix}"))
        if path is None:
            continue
        stat = path.stat()
        found["sources"][key] = {"path": path.as_posix(), "mtime_ns": stat.st_mtime_ns, "size": stat.st_size,
                                 "of_film": (path == own) if film is not None else None}
        record = optional_json(path)
        if key == "check":
            # A present check without a readable pass verdict cannot count as a floor pass.
            if number(as_dict(record).get("version")) != 1:
                record = {}
            found["check_freshness"] = freshness(record, stat, film, path == own)
        else:
            state = review_freshness(record, stat, project, film, path == own)
            found["av_review_freshness"] = state
            if state == "other_film":
                found["sources"][key]["of_film"] = False
            if state != "current":
                continue
        found[key] = summarize(record)
    return found


def report_counts(report):
    """readcheck's record (bin/vh readcheck --json saved to a file): its counts, else its findings or texts by state."""
    doc = as_dict(report)
    summary = as_dict(doc.get("summary"))
    counts = {}
    for key, aliases in (("fail", ("fail", "fails", "failed")), ("warn", ("warn", "warns", "warnings"))):
        for source in (as_dict(doc.get("counts")), as_dict(summary.get("counts")), summary, doc):
            for alias in aliases:
                value = source.get(alias)
                if type(value) is int and value >= 0:
                    counts.setdefault(key, value)
                elif isinstance(value, list):
                    counts.setdefault(key, len(value))
    rows = next((doc[key] for key in ("findings", "texts", "results") if isinstance(doc.get(key), list)),
                report if isinstance(report, list) else None)
    if rows is not None:
        states = [as_dict(row) for row in rows]
        for key in ("fail", "warn"):
            counts.setdefault(key, sum((row.get("severity") or row.get("state") or row.get("status")) == key for row in states))
    return {key: counts.get(key) for key in ("fail", "warn")} if counts else None


def textcheck_counts(doc):
    """bin/vh textcheck's textcheck.json, counted as its --json record counts: a read whose status is fail, and the frame
    function's errors, fail; a read unmeasured, not drawn, with a bad window, missing part of its window or unstable, a
    flagged line outside the registry, a caption over a bright picture and the interface over the scene warn."""
    if not isinstance(doc, dict) or not isinstance(doc.get("reads"), list):
        return None
    reads = [as_dict(row) for row in doc["reads"]]
    status = [row.get("status") for row in reads]
    errors = {str(as_dict(error).get("msg", "")).split("\n")[0] for error in as_list(doc.get("errors"))}
    warn = sum(state in ("unmeasured", "not drawn", "bad window") for state in status)
    warn += sum(row.get("status") in ("ok", "fail") and bool(as_list(row.get("missingAt"))) for row in reads)
    warn += sum(row.get("unstable") is True for row in reads)
    warn += sum(as_dict(line).get("flagged") is True for line in as_list(doc.get("extra")))
    close = number(as_dict(doc.get("options")).get("captionClose"))
    if close is not None:
        warn += sum((number(as_dict(as_dict(c).get("worst")).get("close")) or 0) > close for c in as_list(doc.get("captions")))
    ui = as_dict(doc.get("ui"))
    warn += 1 if ui.get("ignored") else len(as_list(ui.get("spans")))
    return {"fail": status.count("fail") + len(errors), "warn": warn}


def supplemental_counts(folder):
    text = textcheck_counts(optional_json(folder / "textcheck" / "textcheck.json"))
    read_path = latest(folder.glob("readcheck*.json"))
    reads = report_counts(optional_json(read_path)) if read_path else None
    return text, reads


def clamp(value):
    return max(0.0, min(1.0, value))


def slide_deck_risk(motion):
    """Advisory linear score using still share and, when recorded, the shortfall in opening events."""
    opening = as_dict(as_dict(motion).get("opening"))
    still = number(as_dict(motion).get("still_share"))
    events = number(opening.get("events"))
    least = (number(opening.get("least")) or 2) if events is not None else None
    value = None
    if still is not None:
        value = clamp((still - 0.35) / 0.55)
        if events is not None:
            shortfall = clamp((least - events) / max(least, 1))
            value = 0.70 * value + 0.30 * shortfall
        value = round(value, 4)
    return {"value": value, "advisory": True, "formula": "still_share_and_opening_events_v1",
            "inputs": {"still_share": still, "opening_events": events, "opening_least": least}}


def measure_task(run_dir, task_id):
    meta, project, reason = task_project(run_dir, task_id)
    row = {"id": task_id, "project": project.as_posix() if project is not None else None, "status": "missing",
           "reason": reason, "film": None, "brief": None, "check": None, "check_freshness": None, "av_review": None,
           "av_review_freshness": None, "textcheck": None, "readcheck": None, "sources": {}}
    if project is not None:
        try:
            found = film_records(project)
            brief = brief_summary(read_text(project / "BRIEF.md"))
            text, reads = supplemental_counts(project / "out" / "check")
        except (Unreadable, OSError) as exc:
            # One unreadable project leaves the other tasks measured; this one counts as present but not checked.
            row.update(status="unreadable", reason=str(exc))
        else:
            film = found["film"]
            row.update(status=found["check"]["verdict"] if found["check"] else "unchecked", brief=brief,
                       film=film.as_posix() if film is not None else None, check=found["check"],
                       check_freshness=found["check_freshness"], av_review=found["av_review"],
                       av_review_freshness=found["av_review_freshness"], textcheck=text, readcheck=reads, sources=found["sources"])
    row["slide_deck_risk"] = slide_deck_risk(as_dict(row["check"]).get("motion"))
    row.update({key: number(meta.get(key)) for key in USAGE})
    row.update({key: meta[key] if isinstance(meta.get(key), str) else None for key in ("runner", "model")})
    return row


def task_metrics(row):
    check = as_dict(row.get("check"))
    motion = as_dict(check.get("motion"))
    status = row.get("status")
    return {
        "floor_pass_rate": int(status == "pass") if status in ("pass", "fail") else None,
        "still_share": motion.get("still_share"), "opening_events": as_dict(motion.get("opening")).get("events"),
        "slide_deck_risk": as_dict(row.get("slide_deck_risk")).get("value"),
        **{key: row.get(key) for key in USAGE},
    }


def mean_scores(scores):
    by_dim = defaultdict(list)
    for row in scores:
        for dimension, value in row.items():
            if number(value) is not None:
                by_dim[dimension].append(value)
    return {dimension: mean(values) for dimension, values in sorted(by_dim.items())}


def aggregate(rows):
    metrics = [task_metrics(row) for row in rows]
    checked = sum(row["floor_pass_rate"] is not None for row in metrics)
    passed = sum(row["floor_pass_rate"] == 1 for row in metrics)
    out = {"total_tasks": len(rows), "present_tasks": sum(row["status"] != "missing" for row in rows),
           "checked_tasks": checked, "floor_pass_count": passed, "floor_pass_rate": passed / checked if checked else None,
           "stale_checks": sum(row.get("check_freshness") in STALE for row in rows),
           "unreadable_tasks": sum(row["status"] == "unreadable" for row in rows)}
    for key in ("still_share", "opening_events", "slide_deck_risk", *USAGE):
        values = [row[key] for row in metrics if number(row[key]) is not None]
        out[f"mean_{key}"] = mean(values) if values else None
        if key in USAGE:
            out[f"total_{key}"] = sum(values) if values else None
    out["mean_av_review_scores"] = mean_scores(as_dict(as_dict(row.get("av_review")).get("scores")) for row in rows)
    return out
