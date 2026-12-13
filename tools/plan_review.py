"""Versioned gate ①. A publication binds the displayed plan to its human reply.

The small receipt lives beside .current. A published round retains its own outline even
as the BRIEF is edited for the next round. Legacy gates without a receipt keep their original semantics.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import tempfile

import ovh_filelock
import review as R
import review_feedback as F

FILE = Path("out/review/.plan.json")
ROUND = re.compile(r"1[A-Za-z]{0,23}")
INVALID = (OSError, ValueError, TypeError, KeyError, AttributeError, RuntimeError)


def lock(project):
    """The same lock the local client takes while validating and saving a reply."""
    return ovh_filelock.hold(project / FILE.parent / "feedback/.submit.lock", timeout=15)


def read(project):
    try:
        book = json.loads((project / FILE).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    if not (isinstance(book, dict) and book.get("version") == 1 and isinstance(book.get("pages"), dict)
            and isinstance(book.get("round"), str) and ROUND.fullmatch(book["round"])):
        raise ValueError("invalid plan receipt")
    return book


def write(project, book):
    path = project / FILE
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(book, f, ensure_ascii=False, indent=1)
            f.write("\n")
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def start(project, rid):
    with lock(project):
        if read(project) is None:
            write(project, {"version": 1, "round": rid, "pages": {}})


def choices(data):
    """A decision on a plan must be answerable explicitly, without a default."""
    options = {}
    for d in data.get("decisions", []):
        key = d.get("id")
        if not isinstance(key, str) or "=" in key or not isinstance(d.get("options"), list):
            raise ValueError("each decision needs an id without '=' and a list of options; use decisions: [] for a single proposal")
        ids = [o.get("id") if isinstance(o, dict) else o for o in d["options"]]
        if (not ids or key in options or not all(isinstance(k, str) and k.strip() == k and k
                                                 and k not in ("__proto__", "constructor", "prototype") for k in [key, *ids])
                or len(set(ids)) != len(ids)):
            raise ValueError("give each plan decision and its options distinct, nonempty string ids")
        options[key] = [k for k, opt in zip(ids, d["options"]) if not (isinstance(opt, dict) and opt.get("needs_note") is True)]
        if not options[key]:
            raise ValueError("a plan needs an option that can be approved without changes")
    return options


def brief(project):
    import project_reader as reader
    text = reader.strip_comments((project / "BRIEF.md").read_text(encoding="utf-8-sig"))
    outline = reader._outline(text, None, [])
    spec = {k.lower(): reader.plain(v) for k, v, _ in reader.bullets(reader.section(text, r"^Spec", r"^规格"))
            if k.lower() in ("output", "watch on", "aspect", "输出", "画幅", "在哪看")}
    title = (re.search(r"^#\s+BRIEF\s*[：:—–·|-]+\s*(.+)$", text, re.M) or [None, ""])[1].strip()
    return {"outline": outline, "spec": spec, "title": title, "concept": reader._concept(text)["line"]}


def brief_change(prior, current):
    # Keep the title and selected concept in the original display snapshot. Writing decisions
    # or changing a budget in BRIEF later is not a new outline. Older receipts included budget.
    if prior["outline"] != current["outline"]:
        return "outline"
    spec = {k: v for k, v in prior["spec"].items() if k not in ("budget", "预算")}
    if spec != current["spec"]:
        return "spec"


def media(project, data):
    """Bind the bytes of the local files the page refers to, including paths from includes.
    HTTP(S) URLs are part of the page JSON only. Never fetch them to publish or read status."""
    names = [data.get("film"), data.get("animatic")]
    for d in data.get("decisions", []):
        names.extend(o.get("frame") for o in d["options"] if isinstance(o, dict))
    for seg in data.get("segments") or []:
        names.extend(s.get("frame") for s in seg.get("shots") or [])
    for a in data.get("assets") or []:
        names.extend((a.get("path"), a.get("poster")))
    # A generated gate includes a link to BRIEF.md. Its outline and delivery spec are
    # already bound semantically. Hashing the whole working document here would turn
    # bookkeeping (a budget, title, or director checkpoint) into a new approval.
    names.extend(a.get("path") for a in data.get("appendix") or []
                 if Path(R.txt(a.get("path")).strip()) != Path("BRIEF.md"))
    assets = {}
    root = project.resolve()
    for name in {R.txt(x).strip() for x in names}:
        if not name or re.match(r"(?i)https?://", name):
            continue
        if Path(name).is_absolute() or re.match(r"[A-Za-z][A-Za-z0-9+.-]*:", name):
            raise ValueError("plan media must use files inside the film or HTTP(S) links")
        path = F.project_path(root, name)
        if not path.is_file():
            raise ValueError(f"missing plan media: {name}")
        h = hashlib.sha256()
        with path.open("rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                h.update(chunk)
        assets[name] = h.hexdigest()
    return assets


def digest(project, rid, data, published, *, assets=None):
    if assets is None:
        assets = media(project, data)
    parts = [rid, published["nonce"], published["brief"], data, assets]
    return hashlib.sha256(json.dumps(parts, sort_keys=True, ensure_ascii=False, allow_nan=False).encode()).hexdigest()


def prepare(project, rid, data, *, ordinary=False):
    """Run before Page.normalize mutates the JSON. Commit this receipt only after successful publication."""
    if not ROUND.fullmatch(rid) or (not ordinary and data.get("plan_review") is not True):
        raise ValueError("plan_review: true belongs to gate 1, 1b, …")
    if not isinstance(data.get("references", []), list) or not all(
            isinstance(x, str) for x in [*data.get("references", []), data.get("cost_note", ""), data.get("revision_note", "")]):
        raise ValueError("references must be a list of strings, cost_note and revision_note must be text")
    choices(data)
    book = read(project) or {"version": 1, "pages": {}}
    if rid in book["pages"] and rid != book["round"]:
        raise ValueError("this plan round was superseded; use a fresh round, e.g. 1c")
    # Publishing the identical page again (e.g. after reconnecting) must not erase an answer.
    assets = media(project, data)
    record = {"nonce": secrets.token_hex(16), "brief": brief(project), "media": assets}
    if ordinary:
        record["ordinary"] = True
    prior = book["pages"].get(rid)
    if (prior and not brief_change(prior["brief"], record["brief"])
            and prior["version"] == digest(project, rid, data, prior, assets=assets)):
        return book
    record["version"] = digest(project, rid, data, record, assets=assets)
    book["pages"][rid] = record
    book["round"] = rid
    return book


def stale_reason(project, rid, data, record, *, current):
    if not isinstance(record, dict):
        return "receipt"
    if data.get("plan_review") is not True and record.get("ordinary") is not True:
        return "page"
    if current:
        changed = brief_change(record["brief"], brief(project))
        if changed:
            return changed
    if R.refusal(project, rid) is not None or not (project / FILE.parent / f"gate-{rid}.html").is_file():
        return "page"
    try:
        assets = media(project, data)
    except INVALID:
        return "media"
    if assets != record.get("media", assets):
        return "media"
    if record["version"] != digest(project, rid, data, record, assets=assets):
        return "page"


def matches(project, rid, data, record, *, current):
    return stale_reason(project, rid, data, record, current=current) is None


def stale_note(plan, zh=False):
    reason = plan.get("reason")
    if reason == "reply":
        return ("确认已保存，但 REVIEW.md 缺少对应的原话或决定。请按反馈原件恢复这一条记录。" if zh else
                "confirmation is saved but REVIEW.md lacks its words or decision; restore that entry from the original feedback")
    if reason == "receipt":
        return ("无法核对方案的发布记录。请先检查 out/review/.plan.json。" if zh else
                "cannot verify the publication record; check out/review/.plan.json")
    what = {"outline": ("BRIEF 大纲", "the BRIEF outline"), "spec": ("输出或观看规格", "the output or viewing spec"),
            "media": ("方案素材", "the plan media")}.get(reason, ("方案页", "the plan page"))
    return (what[0] + "有变动或缺失，请核对并重新发布方案。" if zh else
            what[1] + " changed or went missing; check it and publish a fresh version for confirmation")


def marked(path):
    """A lost receipt must not turn a versioned publication into a legacy gate."""
    try:
        if path.is_file() and not path.is_symlink():
            with path.open("rb") as f:
                return f.readline(64).strip() == b"<!-- ovh:versioned-gate -->"
    except OSError:
        return True   # a publication exists but its format cannot be verified
    return False


def attach(project, rounds):
    """Check the very data artifacts read will send. Never label a draft with the last release's version."""
    try:
        book = read(project)
    except INVALID:
        book = None
    for r in rounds:
        try:
            rid, source = r["id"], r["data"]
            if not ROUND.fullmatch(rid):
                continue
            record = book["pages"].get(rid) if book else None
            # A stale gate is still versioned. Check the original JSON, never the view
            # with plan_review added for the client.
            if record or marked(project / FILE.parent / f"gate-{rid}.html"):
                r["data"] = dict(source, plan_review=True)
            if record and matches(project, rid, source, record, current=rid == book["round"]):
                b = record["brief"]
                r.update(plan_version=record["version"], plan_outline=b["outline"], plan_title=b["title"],
                         plan_output=b["spec"].get("output") or b["spec"].get("输出", ""), plan_concept=b["concept"])
        except INVALID:
            continue   # e.g. an old frame went away. Only that version is unavailable.


def state(project, records=None, review=None):
    """The effective plan, independent of later storyboard/draft pages and earlier free-form decisions."""
    rid = "1"
    result = {"round": rid, "version": None, "state": "stale"}
    try:
        book = read(project)
        if not book:
            # A filled-in plan has not necessarily been published. A missing receipt is not a waiver.
            for p in (project / FILE.parent).glob("gate-1*.json"):
                if ROUND.fullmatch(p.stem[5:]) and p.is_file():
                    try:
                        raw = json.loads(p.read_text(encoding="utf-8-sig"))
                        if isinstance(raw, dict) and (raw.get("plan_review") is True
                                                      or R.merge_includes(project, raw).get("plan_review") is True):
                            return dict(result, round=p.stem[5:], state="draft")
                    except INVALID:
                        continue
            for page in (project / FILE.parent).glob("gate-1*.html"):
                if ROUND.fullmatch(page.stem[5:]) and marked(page):
                    return dict(result, round=page.stem[5:], reason="receipt")
            return None
        rid = result["round"] = book["round"]
        record = book["pages"].get(rid)
        if record is None:
            return dict(result, state="draft")
        src = project / FILE.parent / f"gate-{rid}.json"
        data = R.merge_includes(project, json.loads(src.read_text(encoding="utf-8-sig")))
        reason = stale_reason(project, rid, data, record, current=True)
        if reason:
            return dict(result, reason=reason)
        version = result["version"] = record["version"]
        options = choices(data)
        replies = records if records is not None else F._records(project)
        actions = set()
        for f, item in replies:
            p = item.get("plan")
            if not (isinstance(p, dict) and p.get("version") == version and item.get("round") == rid
                    and isinstance(item.get("submitted_at"), str) and not item.get("defaulted")):
                continue
            if p.get("action") == "revise":
                actions.add("revise")
            elif (p.get("action") == "approve" and not item.get("items") and not item.get("general")
                  and isinstance(item.get("decisions"), dict) and item["decisions"].keys() == options.keys()
                  and all(item["decisions"][k] in opts for k, opts in options.items())):
                # The client saves both records before signalling the watcher. An orphan JSON
                # must not reinstate approval when its decision or the person's words are lost.
                if f.name not in F.answered(project, review, require_words=True, approval=item):
                    return dict(result, reason="reply")
                actions.add("approved")
        if "revise" in actions:
            return dict(result, state="revise")
        if "approved" in actions:
            return dict(result, state="approved")
        if record.get("terminal"):
            import gate_confirmation
            if gate_confirmation.confirmed(project, rid, version, record, review):
                return dict(result, state="approved")
            return dict(result, reason="reply")
        if R.current_page(project) == rid:
            return dict(result, state="waiting")
    except INVALID:
        return dict(result, reason="receipt")
    return dict(result, reason="page")
