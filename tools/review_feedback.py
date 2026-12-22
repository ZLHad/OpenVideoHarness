"""Read the review submissions and revision records a client such as Studio writes into a project (docs/project-format.md,
客户端写什么): out/review/feedback/, its .consumed record, out/review/revisions/. bin/vh only reads them."""
import json
import math
import re
from pathlib import Path


ROUND = re.compile(r"^[A-Za-z0-9_-]{1,24}$")
DIRECTORY = Path("out/review/revisions")
VIDEO = {".mp4", ".m4v", ".mov", ".webm"}
ID = re.compile(r"[0-9a-f]{24}")
SHA = re.compile(r"[0-9a-f]{64}")


def clock(x):
    """12.4 → 0:12.4, 75 → 1:15.0 (as the desk shows times; 59.96 → 1:00.0, not 0:60.0)"""
    x = round(x, 1)
    m = int(x // 60)
    return f"{m}:{x - 60 * m:04.1f}"


NAMES = {"zh": {"range": "片段 {x}", "chapter": "章节 {x}", "asset": "素材 {x}", "card": "立意卡 {x}", "time": "小样 {x}", "atime": "声音 {x}", "event": "事件 {x}", "occurrence": "出场 {x}"},
         "en": {"range": "Span {x}", "chapter": "Chapter {x}", "asset": "Asset {x}", "card": "Concept card {x}", "time": "Film {x}", "atime": "Sound {x}", "event": "Event {x}", "occurrence": "Occurrence {x}"}}


def readable(it, lang):
    """An item's label as REVIEW.md shows it: the one the page sent, else one made from the target; a span always says
    its times (片段 0:12.4–0:15.0)."""
    kind, _, rest = it["target"].partition(":")
    span = f"{clock(it['t'])}–{clock(it['t1'])}" if kind == "range" and "t1" in it else None
    names = NAMES.get(lang, NAMES["zh"])
    if it["label"] == it["target"] and kind in names:
        x = span or (clock(it["t"]) if kind in ("time", "atime") and "t" in it else rest)
        return names[kind].format(x=x)
    return it["label"] + (f"（{span}）" if lang == "zh" else f" ({span})") if span and span not in it["label"] else it["label"]


def _order(f, j):
    """Sort key of a submission: its time, then the -2, -10 … suffix added within one second, numerically."""
    m = re.search(r"-(\d+)\.json$", f.name) if re.search(r"-\d{8}-\d{6}-\d+\.json$", f.name) else None
    return (str(j.get("submitted_at", "")), int(m.group(1)) if m else 1, f.name)


def _records(project):
    fdir = Path(project) / "out" / "review" / "feedback"
    for f in fdir.glob("*.json") if fdir.is_dir() else []:
        try:
            j = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(j, dict):
            yield f, j


def _consumed_record(project):
    try:
        d = json.loads((Path(project) / "out" / "review" / "feedback" / ".consumed").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def consumed(project, record=None):
    """Names of the submissions an agent has already been handed (feedback/.consumed)."""
    names = (_consumed_record(project) if record is None else record).get("files", [])
    return {n for n in names if isinstance(n, str)} if isinstance(names, list) else set()


def taken(project):
    """{name: {t, run, program, by}}: when each handed-over submission was taken, by which bin/vh run (its activity run id,
    when it ran under bin/vh), the agent program it ran under (claude, codex …, when one was found) and how (wait |
    feedback). Older .consumed files have the names only: those are taken with nothing more known."""
    d = _consumed_record(project)
    info = d.get("taken") if isinstance(d.get("taken"), dict) else {}
    return {n: (info.get(n) if isinstance(info.get(n), dict) else {}) for n in consumed(project, d)}


def per_submission(item):
    """Older clients let the assistant write a single decision in the gate's own section."""
    return item.get("decision_scope") == "submission" or isinstance(item.get("plan"), dict)


def _intact_approval(item, lines):
    """Check the exact words in this section against the submitted choices, without parsing UI translations."""
    import hashlib
    if not item or "approval_sha256" not in item:
        return True   # older clients
    quoted = [line for line, code in lines if code]
    if len(quoted) < 3:
        return False
    body = "\n".join(quoted[1:-1]).strip()
    payload = [item["plan"]["version"], item["decisions"], body]
    sha = hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()
    return sha == item["approval_sha256"]


def answered(project, review_text=None, *, require_words=False, approval=None):
    """Names of the submissions whose REVIEW.md section (the one naming the .json) has a 定了: an agent read it
    and wrote what was decided, however it read it."""
    import gatecheck as G
    if review_text is None:
        try:
            review_text = G.strip_comments(G.read(Path(project) / "REVIEW.md"))
        except OSError:
            return set()
    out, handled, legacy = set(), set(), set()
    for _title, lines in G.sections(review_text)[1:]:
        # A decision can mention a different submission. Only the page/original line identifies the one it settles.
        refs, mentions = set(), set()
        for line, code in lines:
            if code or "out/review/feedback/" not in line:
                continue
            names = re.findall(r"out/review/feedback/([^`\s)]+\.json)", line)
            if re.match(r"^\s*(?:[-*+]\s*)?(?:页面|Page|反馈原件|the original)(?:[：:]|\s)", line, re.I):
                refs.update(names)
            else:
                mentions.update(names)
        if not (refs or mentions):
            continue
        decided, said = G.record(lines)
        if decided and (said or not require_words):
            # A plan approval needs the explicit original-file field, not a passing
            # mention of its name. Older ordinary clients did not always emit it.
            if len(refs) == 1 and _intact_approval(approval, lines):
                out.update(refs)
            if not require_words:
                legacy.update((mentions | refs) - out)
        elif not require_words and refs and any(not code and (m := re.match(r"^\s*[-*+]\s+(?:已处理|Handled)\s*[：:]\s*(.+)", line, re.I))
                          and G.says(m.group(1)) for line, code in lines):
            # A response to a change closes just this note. It never decides gate ①.
            handled.update(refs)
    if handled or legacy:
        for f, item in _records(project):
            if f.name in handled and isinstance(item.get("plan"), dict) and item["plan"].get("action") == "revise":
                out.add(f.name)
            if f.name in legacy and not per_submission(item):
                out.add(f.name)
    return out


def pending(records, took, decisions):
    """Oldest first. Keep unread submissions separate from rounds handed over but still missing a decision.
    An earlier hand-over with a time on record marks later submissions of that round as late, even after a decision."""
    unread, unrecorded, handed = [], [], set()
    for f, j in records:
        rid = j.get("round")
        if not isinstance(rid, str) or not ROUND.fullmatch(rid) or not isinstance(j.get("submitted_at"), str):
            continue
        if f.name in took:
            if took[f.name].get("t"):
                handed.add(rid)
            if f.name not in decisions and per_submission(j):
                unrecorded.append(rid)
        elif f.name not in decisions or (isinstance(j.get("plan"), dict) and j["plan"].get("action") == "approve"):
            # A version approval is recorded with the person's reply. A listening assistant still needs it once.
            unread.append((f, j, rid in handed))
    return unread, list(dict.fromkeys(unrecorded))


def unread(project):
    """Submissions not yet taken or answered, as (path, record, late) in order of submission."""
    records = sorted(_records(project), key=lambda pair: _order(*pair))
    return pending(records, taken(project), answered(project))[0]


def project_path(project, path):
    p = (project / path).resolve()
    if not p.is_relative_to(project):
        raise ValueError(f"{path}: needs to be inside the project")
    return p


def read(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path.name}: expected a JSON object")
    return data


def clip_span(start, end):
    if not all(isinstance(n, (int, float)) and not isinstance(n, bool) and math.isfinite(n) for n in (start, end)):
        return None
    return [start, end] if 0 <= start < end else None


def available(project, info):
    if not isinstance(info, dict) or not isinstance(info.get("file"), str):
        return False
    path = Path(info["file"])
    if path.parent != DIRECTORY / "media" or path.suffix not in VIDEO or not SHA.fullmatch(path.stem) or path.stem != info.get("sha256"):
        return False
    try:
        stat = project_path(project, path).stat()
        return stat.st_size == info.get("size") and str(stat.st_mtime_ns) == info.get("mtime_ns")
    except (OSError, ValueError):
        return False


def listing(project):
    project = Path(project).resolve()
    try:
        files = sorted(project_path(project, DIRECTORY).glob("*.json"), key=lambda p: p.stat().st_mtime_ns, reverse=True)
    except (OSError, ValueError):
        return []
    if not files:
        return []
    replies = {}
    for _, data in sorted(_records(project), key=lambda entry: _order(*entry)):
        items = data.get("items")
        for it in items if isinstance(items, list) else []:
            if not isinstance(it, dict) or not isinstance(it.get("target"), str):
                continue
            if it["target"].startswith("revision:") and it.get("status") in ("ok", "change"):
                replies[it["target"].split(":", 1)[1]] = it
    out = []
    for file in files:
        if not ID.fullmatch(file.stem):
            continue
        try:
            row = read(project_path(project, file))
        except (OSError, ValueError):
            continue
        span = row.get("span")
        if row.get("version") != 1 or row.get("id") != file.stem or not isinstance(span, list) or len(span) != 2 or not clip_span(*span):
            continue
        reply = replies.get(file.stem)
        state = {"ok": "approved", "change": "changes_requested"}[reply["status"]] if reply else "pending"
        out.append(dict(row, state=state, reply=reply,
                        available=all(available(project, row.get(k)) for k in ("before", "after"))))
    return out
