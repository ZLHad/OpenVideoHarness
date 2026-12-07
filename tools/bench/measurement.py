"""Read the artifacts a benchmark project already has and summarize their measurements."""
import re
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

from bench.bench_io import as_dict, as_list, number, optional_json

USAGE = ("wall_s", "tokens_in", "tokens_out", "cost_usd")
MOTION = ("moving", "still_share", "cuts")
OPENING = ("seconds", "events", "cuts", "starts", "first", "still_share", "least")
BRIEF_FIELDS = {"effort": "effort", "watch on": "watch_on", "pace": "pace", "output": "output"}
STRATEGY = {"strategy", "策略", "purpose", "目的", "audience", "观众"}
CONCEPT = re.compile(r"(?:concept|立意)(?:\s*[(（].*?[)）])?", re.I)
PLACEHOLDER = re.compile(r"(?:n/a|none|tbd|todo|pending|to be decided|placeholder|待定|未定|待填|待补充?|占位|无)[.。…]*", re.I)


def task_project(run_dir, task_id):
    folder = run_dir / "tasks" / task_id
    meta = as_dict(optional_json(folder / "meta.json"))
    specified = meta.get("project")
    if specified is not None:
        path = folder / Path(specified) if isinstance(specified, str) and specified else None
    elif (folder / "project").is_dir():
        path = folder / "project"
    else:
        path = folder if (folder / "BRIEF.md").is_file() or (folder / "out").is_dir() else None
    return meta, path.resolve() if path is not None and path.is_dir() else None


def latest(paths):
    """Newest mtime, then lexicographically greatest filename."""
    return max((p for p in paths if p.is_file()), key=lambda p: (p.stat().st_mtime_ns, p.name), default=None)


def brief_text(project):
    try:
        return (project / "BRIEF.md").read_text(encoding="utf-8")
    except FileNotFoundError:
        return None


def concept_text(value):
    value = re.sub(r"\{[^}]*\}", "", value).strip(" *`_#-\t")
    return bool(re.search(r"\w", value) and not PLACEHOLDER.fullmatch(value))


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
            line = heading[1]
            section = line.strip(" *`").casefold()
            out["has_strategy_block"] |= section in STRATEGY
        field = re.match(r"\s*(?:[-*+]\s+)?([^:：]+?)\s*[:：]\s*(.*)$", line)
        if field:
            key = field[1].strip(" *`").casefold()
            value = field[2].strip(" *`")
            if key in BRIEF_FIELDS and out[BRIEF_FIELDS[key]] is None:
                out[BRIEF_FIELDS[key]] = value or None
            out["has_strategy_block"] |= key in STRATEGY
            if CONCEPT.fullmatch(key):
                out["has_concept"] |= concept_text(value)
                continue
            if key in STRATEGY or key in BRIEF_FIELDS:
                continue
        if not heading and CONCEPT.fullmatch(section):
            out["has_concept"] |= concept_text(line)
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


def film_records(project, previous=None):
    """Use a saved measurement for the same project and file revision, if available."""
    sources, summaries = {}, {}
    previous = as_dict(previous)
    if project is not None:
        folder = project / "out" / "check"
        if previous.get("project") != project.as_posix():
            previous = {}
        for key, pattern, summarize in (("check", "*.check.json", check_summary),
                                        ("av_review", "*.av-review.json", av_summary)):
            path = latest(folder.glob(pattern))
            if path is None:
                continue
            stat = path.stat()
            source = {"path": path.as_posix(), "mtime_ns": stat.st_mtime_ns, "size": stat.st_size}
            sources[key] = source
            cached = previous.get(key)
            if source == as_dict(previous.get("sources")).get(key) and isinstance(cached, dict):
                summaries[key] = cached
            else:
                # A present check without a readable pass verdict cannot count as a floor pass.
                record = optional_json(path)
                if key == "check" and number(as_dict(record).get("version")) != 1:
                    record = {}
                summaries[key] = summarize(record)
    return sources, summaries.get("check"), summaries.get("av_review")


def report_counts(report):
    """Take explicit counts first, then count the findings or text rows of older reports."""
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
    rows = next((doc[key] for key in ("findings", "texts", "reads", "results") if isinstance(doc.get(key), list)),
                report if isinstance(report, list) else None)
    if rows is not None:
        states = [as_dict(row) for row in rows]
        for key in ("fail", "warn"):
            counts.setdefault(key, sum((row.get("severity") or row.get("state") or row.get("status")) == key for row in states))
    return {key: counts.get(key) for key in ("fail", "warn")} if counts else None


def supplemental_counts(folder):
    text_dir = folder / "textcheck"
    text_path = text_dir / "report.json"
    text = report_counts(optional_json(text_path))
    if text is None:
        alternative = latest(p for p in text_dir.glob("*.json") if p != text_path)
        if alternative is not None:
            text = report_counts(optional_json(alternative))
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
    meta, project = task_project(run_dir, task_id)
    sources, check, av = film_records(project)
    status = "missing"
    brief, text, reads = None, None, None
    if project is not None:
        brief = brief_summary(brief_text(project))
        text, reads = supplemental_counts(project / "out" / "check")
        status = check["verdict"] if check else "unchecked"
    return {
        "id": task_id, "project": project.as_posix() if project is not None else None, "status": status,
        "brief": brief, "check": check, "av_review": av, "textcheck": text, "readcheck": reads, "sources": sources,
        "slide_deck_risk": slide_deck_risk(as_dict(check).get("motion")),
        **{key: number(meta.get(key)) for key in USAGE},
        **{key: meta[key] if isinstance(meta.get(key), str) else None for key in ("runner", "model")},
    }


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
           "checked_tasks": checked, "floor_pass_count": passed, "floor_pass_rate": passed / checked if checked else None}
    for key in ("still_share", "opening_events", "slide_deck_risk", *USAGE):
        values = [row[key] for row in metrics if number(row[key]) is not None]
        out[f"mean_{key}"] = mean(values) if values else None
        if key in USAGE:
            out[f"total_{key}"] = sum(values) if values else None
    out["mean_av_review_scores"] = mean_scores(as_dict(as_dict(row.get("av_review")).get("scores")) for row in rows)
    return out
