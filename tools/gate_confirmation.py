"""Record an explicit reply to a specific published gate 1 from chat, under Studio's submit lock."""
import hashlib
import json
import re
from pathlib import Path

import gatecheck
import plan_review as P
import review


def _hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def confirmed(project, rid, version, record, review_text):
    """The receipt and the exact words/choices in the same REVIEW section must both survive."""
    if review_text is None:
        review_text = gatecheck.strip_comments(gatecheck.read(Path(project) / "REVIEW.md"))
    for title, lines in gatecheck.stop_sections(review_text, "1"):
        if title not in (f"Gate {rid} · {version}", f"关卡 {rid} · {version}"):
            continue
        block = "\n".join([f"## {title}", *(s for s, _ in lines)]).strip()
        if record.get("terminal") == _hash(block) and all(gatecheck.record(lines)):
            return True
    return False


def confirm(project, rid, version, words, choices):
    """The caller quotes the person's approval, never a suggestion or default. No implicit 'latest'."""
    if not P.ROUND.fullmatch(rid or "") or not re.fullmatch("[0-9a-f]{64}", version):
        raise ValueError("name the exact gate and the full version shown when it was sent")
    if not words or not words.strip() or "<!--" in words or "\0" in words:
        raise ValueError("quote the person's approval with --said")
    with P.lock(project):
        book = P.read(project)
        if not book or book["round"] != rid:
            raise ValueError("that round is not current")
        current = P.state(project)
        if current["version"] != version or current["state"] != "waiting":
            raise ValueError("that publication is no longer awaiting confirmation; check bin/vh status")
        path = project / "REVIEW.md"
        if path.is_symlink():
            raise ValueError("REVIEW.md must be a regular file in this project")
        prior = path.read_text(encoding="utf-8") if path.exists() else "# REVIEW\n"
        import project_reader
        if project_reader._history(gatecheck.strip_comments(prior))[1]:
            raise ValueError("this project is paused")
        src = project / P.FILE.parent / f"gate-{rid}.json"
        data = review.merge_includes(project, json.loads(src.read_text(encoding="utf-8-sig")))
        options = P.choices(data)
        selected = {}
        for pair in choices:
            key, sep, option = pair.partition("=")
            if not sep or key in selected or option not in options.get(key, []):
                raise ValueError("each --choice must name a different published decision and one of its options")
            selected[key] = option
        if selected.keys() != options.keys():
            raise ValueError("give the person's explicit --choice id=option for every decision")
        zh = review.review_lang(project) != "en"
        fence = chr(96) * (1 + max([2, *(len(m) for m in re.findall(chr(96) + "+", words))]))
        heading, said, decision = ("关卡", "原话", "定了：确认这版") if zh else ("Gate", "Verbatim", "Decided: Approved this version")
        block = "\n".join([f"## {heading} {rid} · {version}", f"- {said}:", fence + "text", words.strip(), fence,
                           f"- {decision} " + json.dumps(selected, ensure_ascii=False)]).strip()
        record = book["pages"][rid]
        record["terminal"] = _hash(block)
        after = prior.rstrip("\n") + "\n\n" + block + "\n"
        if not confirmed(project, rid, version, record, gatecheck.strip_comments(after)):
            raise ValueError("cannot record the reply; check REVIEW.md for an unfinished comment or code block")
        # An interrupted append cannot truncate earlier decisions or grant approval without the receipt.
        with path.open("a", encoding="utf-8") as f:
            f.write("\n\n" + block + "\n")
        P.write(project, book)
