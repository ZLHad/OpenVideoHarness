"""Record creative decisions and find similar strategies in a local ledger.

The ledger directory comes from --ledger DIR, then $OVH_STRATEGY, then ~/.ovh/strategy.
Each add appends one record to ledger.jsonl. The last record of an ID wins.

With --json, each result includes version, tool and the ledger directory.
Add returns record and lessons, how many of the film's lessons were kept beside the ledger (tools/lessons.py). Near returns query, against and matches.
List returns count, agreement and records.
"""
import argparse
import hashlib
import json
import os
import re
import sys
from functools import partial
from pathlib import Path
from textwrap import dedent

import gatecheck
import jsonerr
import know
import lessons
import ovh_filelock
import pack_roots
import review as review_mod
import schemalite
import video_types
from assets import ledger
from projects import Usage as NameUsage, project_dir

TOOL = "bin/vh strategy"
SCHEMA = Path(__file__).resolve().parent / "schemas" / "strategy.schema.json"
AXES = {
    "purpose": ("Purpose", "目的"),
    "audience": ("Audience & context", "Audience", "观众和情境"),
    "speaker": ("Speaker", "谁在说", "讲述者"),
    "boundaries": ("Domain & boundaries", "Domain", "领域红线", "领域与红线"),
    "material": ("Source material", "Specifics", "素材"),
    "time_source": ("Time source", "时间由谁定"),
}
WEIGHTS = dict(purpose=3.0, audience=2.5, speaker=2.0, boundaries=1.5, material=1.0,
               time_source=0.5, takeaway=1.0, core_question=1.0)
BULLET = re.compile(rf"^\s*{gatecheck.LIST}\s+(.+?)[：:](?:\*\*)?\s*(.*)$")
TITLE = re.compile(r"^#[ \t]+BRIEF[ \t]*[：:—–·-][ \t]*(.*)$", re.I | re.M)
NARRATION = re.compile(r"(?:\bnarration\b|旁白)\s*[：:]\s*(.*)", re.I)
CRITIC_LINE = re.compile(
    rf"^\s*(?:{gatecheck.LIST}\s+)?(?:\*\*)?(?:策略复核|策略\s*critic|strategy\s+(?:review|critic))(?:\*\*)?(?:\s*[（(][^）)]*[）)])?(?:\*\*)?\s*[：:·]\s*(?:\*\*)?(.*)$",
    re.I,
)
PICK = re.compile(r"^(?:倾向(?:于)?|偏向|推荐|pick(?:ed)?\b|favou?r(?:s|ed)?\b|prefer(?:s|red)?\b)\s*[：:=]?\s*", re.I)
CHANGED = re.compile(rf"(?:^\s*(?:{gatecheck.LIST}\s+)?|[\s　；;，,·]+)(?:\*\*)?(?:改了|changed)(?:\*\*)?\s*[：:]\s*(?:\*\*)?(.*)$", re.I)
FENCE = re.compile(r"^\s*(?:`{3,}|~{3,})")
QUOTES = {'"': '"', '“': '”', '「': '」', '『': '』', "'": "'", '‘': '’'}
OPTION_CODE = r"[A-Z](?:[A-Z]{0,2}[0-9]{1,2})?"
CARD_PREFIX = r"(?:立意卡|卡|方案|(?i:\bcard\b|\boption\b))\s*[：:#]?\s*`?"
CARD_MENTION = re.compile(rf"{CARD_PREFIX}({OPTION_CODE})(?![\w-])", re.ASCII)
CARD_ALTERNATIVES = re.compile(rf"\b({OPTION_CODE})\b\s*(?:/|、|或|(?i:\bor\b|\bvs\.?\s))\s*\b({OPTION_CODE})\b", re.ASCII)
SINGLE_CUE_BEFORE = r"(?:^|[\s　（(「『\"'：:=·，,；;]|选(?:择|定|了|用)?|用|挑(?:了)?|定(?:了|为)?|采纳|倾向(?:于)?|偏向|推荐|(?i:\b(?:pick(?:ed)?|choose|chose|chosen|favou?r(?:s|ed)?|prefer(?:s|red)?|go\s+with|keep|take|took|option|card)\b)\s*)"
SINGLE_CUE_AFTER = r"(?:$|[\s　）)」』\"'：:·，,；;。！？!?/.]|(?=[（(吧呢了的]))"
CJK_COMPOUND = "站股端面位级类版型套段"
TEMPLATE_ELLIPSIS = re.compile(r"\{(?:…|\.\.\.)\}")
GATE3, BEFORE3 = gatecheck.stop_titles("3")


def where(args):
    return Path(args.ledger or os.environ.get("OVH_STRATEGY") or "~/.ovh/strategy").expanduser().resolve()


def project(name):
    proj = project_dir(name)
    if not (proj / "BRIEF.md").is_file():
        raise NameUsage(f"{proj.as_posix()} is not a project (no BRIEF.md)")
    return proj


def project_id(proj):
    stem = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", proj.name).strip()
    ascii_slug = re.sub(r"[^a-z0-9._-]+", "-", stem.lower()).strip("._-")
    if ascii_slug and re.fullmatch(r"[\x00-\x7f]*", stem):
        return ascii_slug[:64]
    uni_slug = re.sub(r"[^\w.-]+", "-", stem, flags=re.UNICODE).strip("._-").lower()
    if uni_slug:
        return uni_slug[:64]
    return "project-" + hashlib.sha256(proj.name.encode("utf-8")).hexdigest()[:10]


def clean(value, *, strip_template=True):
    if isinstance(value, bool) or value is None:
        return ""
    if isinstance(value, (int, float)):
        value = str(value)
    elif not isinstance(value, str):
        return ""
    value = gatecheck.strip_comments(value).strip()
    if value.startswith("**") and not value.endswith("**"):
        value = value[2:].strip()
    if strip_template:
        if review_mod.FILL.search(value) or re.fullmatch(r"\{[^{}\n]*\}", value):
            return ""
        value = TEMPLATE_ELLIPSIS.sub("", value).strip()
    plain = value.strip(" \t\r\n*`\"'“”‘’「」『』….。")
    return value if plain.casefold() not in ("", "none", "无", "待定") else ""


def one_line(value):
    return " ".join(value.split())


def fields(sections, *headings):
    values = {}
    for title, lines in sections:
        if title.casefold() not in headings:
            continue
        for line, code in lines:
            if not code and (match := BULLET.match(line)):
                name = one_line(match[1].strip(" *_")).casefold()
                if value := clean(match[2]):
                    values[name] = value
    return values


def brief(proj):
    raw = (proj / "BRIEF.md").read_text(encoding="utf-8-sig")
    text = gatecheck.strip_comments(raw)
    title = TITLE.search(text)
    kind = video_types.from_brief(proj, raw, legacy_mention=True)
    kind_name = None
    if kind:
        kind_name = Path(kind["doc"]).stem if kind["pack"] == pack_roots.BUILTIN else kind["full_name"]
    sections = gatecheck.sections(text)
    content = fields(sections, "content", "内容")
    content.update(fields(sections, "strategy", "策略", "创作策略"))
    spec = fields(sections, "spec", "规格")

    def get(*names):
        return next((content[name.casefold()] for name in names if name.casefold() in content), "")

    axes = {axis: get(*labels) for axis, labels in AXES.items()}
    material = (get(label) for label in AXES["material"])
    axes["material"] = " · ".join(dict.fromkeys(value for value in material if value))
    axes["audience"] = axes["audience"] or spec.get("platform / audience", "")
    narration = NARRATION.search(spec.get("language", ""))
    if not axes["time_source"] and narration:
        axes["time_source"] = clean(narration[1])
    return {
        "project": proj.as_posix(), "title": (clean(title[1]) or None) if title else None, "type": kind_name,
        "axes": axes, "takeaway": get("Takeaway (one sentence)", "Takeaway", "一句话") or None,
        "core_question": get("Core question", "核心问题", "会问的问题") or None,
        "concept": get("Concept (one line)", "Concept", "立意"),
    }


def optional_text(path):
    try:
        return path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        return ""


def gate_page(proj):
    empty = [], {"pick": None, "summary": "", "agreed": None}
    try:
        page = json.loads(optional_text(proj / "out" / "review" / "gate-1.json"))
    except ValueError:
        return empty
    if not isinstance(page, dict):
        return empty
    try:
        page = review_mod.merge_includes(proj, page)
    except ValueError:
        return empty
    if not isinstance(page, dict) or review_mod.placeholders(page):
        return empty
    cards, critic = empty
    decisions = page.get("decisions")
    if isinstance(decisions, list):
        with_options = [d for d in decisions if isinstance(d, dict) and isinstance(d.get("options"), list) and d["options"]]
        chosen = next((d for d in with_options if d.get("id") == "concept"), with_options[0] if with_options else None)
        if chosen:
            for option in chosen["options"]:
                if isinstance(option, (str, int, float)) and not isinstance(option, bool):
                    option = {"id": option}
                if isinstance(option, dict) and (card_id := clean(option.get("id"), strip_template=False)):
                    cards.append({
                        "id": card_id,
                        "label": clean(option.get("label"), strip_template=False),
                        "summary": one_line(clean(option.get("pro"), strip_template=False)),
                    })
    if isinstance(data := page.get("critic"), dict):
        critic.update(
            pick=clean(data.get("pick"), strip_template=False) or None,
            summary=one_line(clean(data.get("summary"), strip_template=False)),
        )
    return cards, critic


def unquote(text):
    if len(text) >= 2 and QUOTES.get(text[0]) == text[-1]:
        return text[1:-1].strip()
    return text


def quote_below(lines):
    start = next((i for i, (line, _) in enumerate(lines) if line.strip()), len(lines))
    lines = lines[start:]
    if not lines:
        return ""
    first, code = lines[0]
    if code and FENCE.match(first):
        block = []
        for line, code in lines[1:]:
            if not code or FENCE.match(line):
                break
            block.append(line)
        return dedent("\n".join(block))
    block = []
    is_blockquote = first.lstrip().startswith(">")
    for line, code in lines:
        line = line.strip()
        if code:
            break
        if is_blockquote and line.startswith(">"):
            block.append(line[1:].removeprefix(" "))
        elif not is_blockquote and (quoted := unquote(line)) != line:
            block.append(quoted)
        else:
            break
    return "\n".join(block)


def card_ids(text, cards):
    text = text.strip(" \t`*")
    ids = set(CARD_MENTION.findall(text))
    if re.fullmatch(OPTION_CODE, text):
        ids.add(text)
    ids.update(card for pair in CARD_ALTERNATIVES.findall(text) for card in pair)
    for card in cards:
        if len(card) >= 2:
            if re.search(rf"(?<![\w-]){re.escape(card)}(?![\w-])", text, re.ASCII):
                ids.add(card)
        elif len(card) == 1:
            # Guard single-letter IDs (A, B, ...) against English articles ("A calmer...") and CJK compounds ("B站", "A股").
            pat = rf"{SINGLE_CUE_BEFORE}(?<![\w{CJK_COMPOUND}-]){re.escape(card)}(?![\w{CJK_COMPOUND}-])(?![ \t]+[a-z]){SINGLE_CUE_AFTER}"
            if re.search(pat, text, re.ASCII):
                ids.add(card)
    return ids


def only_card(ids):
    return next(iter(ids)) if len(ids) == 1 else None


def review_agreement(text):
    low = text.casefold()
    explicit = re.search(
        r"(?:是否一致|一致性?|(?:critic\s+)?\bagreed?\b|\bagreement\b)\s*[：:=]\s*(?:\*\*)?\s*"
        r"(否|不一致|不同|是|一致|同意|yes|no|true|false)(?=$|[\s·，,；;。.)）*])",
        low,
    )
    if explicit:
        return explicit[1] in ("是", "一致", "同意", "yes", "true")
    clauses = [clause.strip(" \t.!?。*") for clause in re.split(r"[·，,；;。！!（）()]", low) if clause.strip()]
    neg_seen = pos_seen = False
    for clause in clauses:
        if re.match(r"^(?:rewrite|重写|是否需重写)\s*[：:=]", clause):
            continue
        if re.search(r"(?:不|未|没|非|无|难)[^·，,；;。]*一致|不相同|(?:与人(?:的选择)?|跟人(?:的选择)?|与最终选择)不同|"
                     r"\b(?:disagreed?|no\s+agreement)\b|(?:(?:\bnot|n't)\s+(?:\w+\s+){0,2}|(?:\bnever\s+))agreed?\b", clause) \
                or clause in ("不同", "不一致", "disagreed", "disagree"):
            neg_seen = True
        elif not re.search(r"(?:目的|brief|风格|口径|语气|主题)[^·，,；;。]{0,6}一致", clause) and (
            re.search(r"(?:与人(?:的选择)?|跟人(?:的选择)?|与最终选择|选择|结果|结论)一致|\bagreed\b", clause)
            or clause in ("一致", "相同", "agreed", "agree")
        ):
            pos_seen = True
    if neg_seen:
        return False
    if pos_seen:
        return True
    return None


def review_pick(text, ids):
    first = re.split(r"[·，,；;（(]", text, maxsplit=1)[0].strip()
    if label := PICK.match(first):
        return first[label.end():].strip()
    return only_card(card_ids(first, ids))


def review_fields(lines):
    words, changes, critic = "", "", ""
    for i, (line, code) in enumerate(lines):
        if code:
            continue
        if said := gatecheck.SAID.match(line):
            said_raw = re.sub(r"^\*\*\s*", "", said[1])
            words = clean(unquote(clean(said_raw) or clean(quote_below(lines[i + 1:])))) or words
        elif found := CRITIC_LINE.match(line):
            critic = clean(found[1]) or critic
        else:
            decision = gatecheck.DECIDED.match(line)
            found = CHANGED.search(decision[1]) if decision else CHANGED.match(line)
            if found:
                changes = clean(found[1]) or changes
    return words, changes, critic


def decisions(proj, concept, cards, critic):
    review = gatecheck.strip_comments(optional_text(proj / "REVIEW.md"))
    decided = clean(gatecheck.gate1_words(review))
    if tail := CHANGED.search(decided):
        decided = clean(decided[:tail.start()])
    ids = {card["id"] for card in cards}
    words, draft_words, changes = "", "", ""
    for title, lines in gatecheck.sections(review):
        if gatecheck.GATE1.search(title) and not gatecheck.BEFORE.search(title):
            said, _, strategy_review = review_fields(lines)
            words = said or words
            if pick := review_pick(strategy_review, ids):
                critic["pick"] = pick
            if (agreed := review_agreement(strategy_review)) is not None:
                critic["agreed"] = agreed
        elif GATE3.search(title) and not BEFORE3.search(title):
            said, changed, _ = review_fields(lines)
            draft_words = said or draft_words
            changes = changed or changes
    card = only_card(card_ids(decided, ids) or card_ids(words, ids) or card_ids(concept, ids))
    return {"card": card, "concept": decided or concept, "words": words}, changes or draft_words or None


def notes_summary(proj):
    notes = gatecheck.strip_comments(optional_text(proj / "NOTES.md"))
    for title, lines in gatecheck.sections(notes):
        if re.search(r"策略复核|strategy\s+(?:review|critic)", title, re.I):
            _, _, summary = review_fields(lines)
            if summary:
                return one_line(summary)
    return ""


def records(path):
    if not path.exists():
        return []
    said = []
    schema = schemalite.load(SCHEMA)
    valid = ledger.read_jsonl(path, said, validate=partial(schemalite.problems, schema))
    for warning in said:
        print(warning, file=sys.stderr)
    return valid


def append(path, record):
    # Serialize appends on Windows too, and start a new line after an interrupted write.
    with ovh_filelock.hold(path.with_suffix(".lock")):
        with path.open("a+b") as file:
            if file.seek(0, os.SEEK_END):
                file.seek(-1, os.SEEK_END)
                if file.read(1) not in (b"\n", b"\r"):
                    file.write(b"\n")
        ledger.append_jsonl(path, record)


def emit(args, path, lines, **fields):
    print("\n".join(lines), file=sys.stderr if args.json else sys.stdout)
    if args.json:
        print(json.dumps(dict(version=1, tool=TOOL, ledger=path.parent.as_posix(), **fields), ensure_ascii=False, indent=1))
    return 0


def cmd_add(args, path):
    proj = project(args.project)
    rec = brief(proj)
    cards, critic = gate_page(proj)
    chosen, changes = decisions(proj, rec.pop("concept"), cards, critic)
    if not critic["summary"]:
        critic["summary"] = notes_summary(proj)
    if args.post_views is not None and args.post_views < 0:
        return jsonerr.fail("usage", f"{TOOL} add: --post-views must be at least 0")
    if args.chosen_card is not None:
        chosen["card"] = args.chosen_card.strip() or None
    if args.critic_pick is not None:
        critic["pick"] = args.critic_pick.strip() or None
    if args.critic_agreed is not None:
        critic["agreed"] = {"yes": True, "no": False, "unknown": None}[args.critic_agreed]
    else:
        if args.chosen_card is not None or args.critic_pick is not None:
            critic["agreed"] = None
        if critic["agreed"] is None and chosen["card"]:
            ids = {card["id"] for card in cards}
            pick = only_card(card_ids(critic["pick"] or "", ids))
            chosen_id = only_card(card_ids(chosen["card"], ids))
            if pick is not None and chosen_id == chosen["card"]:
                critic["agreed"] = pick == chosen_id
    try:   # the film's lessons beside the ledger, so they outlive its folder (bin/vh know --lessons), a strategy on record or not
        kept, lost = lessons.keep(proj, path.parent), None
    except OSError as exc:
        kept, lost = 0, exc
        print(f"{TOOL} add: the lessons were not kept: {exc}", file=sys.stderr)
    if not (any(rec["axes"].values()) or chosen["concept"] or chosen["card"] or cards):
        if kept:
            print(f"Kept its {kept} lessons in {lessons.store(path.parent).as_posix()}", file=sys.stderr)
        return jsonerr.fail("invalid", f"{TOOL} add: {proj.as_posix()} has no strategy axes, chosen concept or cards", rc=1)
    post = None
    if args.post_views is not None or args.post_notes is not None:
        post = {"views": args.post_views, "notes": args.post_notes or ""}
    rid = project_id(proj) if args.id is None else args.id.strip()
    rec.update(v=1, id=rid, added_at=ledger.iso(), request=args.request, cards=cards, chosen=chosen,
               rejected=args.rejected, critic=critic, gate3_changes=changes if args.gate3_changes is None else args.gate3_changes,
               post=post)
    if problems := schemalite.problems(schemalite.load(SCHEMA), rec):
        return jsonerr.fail("invalid", f"{TOOL} add: {', '.join(problems)}", rc=1)
    append(path, rec)
    lines = [f"Added strategy {rid} to {path.as_posix()}"]
    if not lost:
        lines += [f"Kept its {kept} lessons in {lessons.store(path.parent).as_posix()}"] if kept else \
            ["LESSONS.md has nothing written yet: what this film taught is what the next one starts from"]
    return emit(args, path, lines, record=rec, lessons=kept)


def query_of(args, proj):
    data = brief(proj) if proj else {"project": None, "type": None, "axes": {}, "takeaway": None, "core_question": None}
    query = {key: data[key] for key in ("project", "type", "axes", "takeaway", "core_question")}
    for name in AXES:
        value = getattr(args, name)
        query["axes"][name] = query["axes"].get(name, "") if value is None else value.strip()
    for name in ("takeaway", "core_question"):
        value = getattr(args, name)
        if value is not None:
            query[name] = value.strip() or None
    return query


def strategy_terms(data):
    values = {**data["axes"], "takeaway": data.get("takeaway"), "core_question": data.get("core_question")}
    return {name: set(know.terms(values.get(name))) for name in WEIGHTS}


def matches_for(query, tokens, candidates):
    matches = []
    for rec in candidates:
        found = strategy_terms(rec)
        overlaps = {name: len(terms & found[name]) / len(terms) for name, terms in tokens.items() if terms & found[name]}
        if not overlaps:
            continue
        score = sum(WEIGHTS[name] * ratio for name, ratio in overlaps.items())
        if query["type"] and query["type"] == rec.get("type"):
            score += 0.5
        match = {key: rec.get(key) for key in ("id", "added_at", "title", "type", "axes", "gate3_changes")}
        match.update(score=round(score, 3), matched_axes=list(overlaps), chosen=rec.get("chosen", {}),
                     rejected=rec.get("rejected", []), critic=rec.get("critic", {}))
        matches.append(match)
    matches.sort(key=lambda m: m["id"])
    matches.sort(key=lambda m: (m["score"], m["added_at"]), reverse=True)
    return matches


def cmd_near(args, path):
    if args.top < 1:
        return jsonerr.fail("usage", f"{TOOL} near: --top must be at least 1")
    proj = project(args.project) if args.project else None
    query = query_of(args, proj)
    tokens = strategy_terms(query)
    if not any(tokens.values()):
        return jsonerr.fail("usage", f"{TOOL} near: give a project with strategy text or at least one non-empty query field")
    candidates = records(path)
    if proj:
        rid = project_id(proj)
        candidates = [r for r in candidates if r["id"] != rid and r.get("project") != query["project"]]
    matches = matches_for(query, tokens, candidates)[:args.top]
    against = len(candidates)
    lines = [f"{len(matches)} strategy match(es) in {path.as_posix()}"]
    for match in matches:
        lines.append(f"  {match['score']:.3f}  {match['id']}  {', '.join(match['matched_axes'])}")
    return emit(args, path, lines, query=query, against=against, matches=matches)


def snippet(value):
    line = one_line(value or "")
    return (line[:55] + "…") if len(line) > 56 else line


def cmd_list(args, path):
    found = records(path)
    votes = [rec.get("critic", {}).get("agreed") for rec in found]
    compared = sum(isinstance(vote, bool) for vote in votes)
    agreed = votes.count(True)
    rate = round(agreed / compared, 3) if compared else None
    lines = [f"{path.as_posix()} · {len(found)} strategy record(s)"]
    if compared:
        lines.append(f"Critic agreement {agreed}/{compared} ({rate:.1%})")
    for rec, vote in zip(found, votes):
        chosen = rec.get("chosen", {})
        pick = chosen.get("card") or chosen.get("concept")
        mark = {True: "agreed", False: "disagreed", None: "unknown"}[vote]
        lines.append(f"  {rec['added_at'][:10]}  {rec['id']}  {snippet(rec['axes'].get('purpose')) or '–'}"
                     f"  {snippet(pick) or '–'}  {mark}")
    return emit(args, path, lines, count=len(found), agreement=dict(compared=compared, agreed=agreed, rate=rate), records=found)


def rejected(value):
    parts = re.split(r"[:：]", value, maxsplit=1)
    if len(parts) != 2 or not parts[0].strip():
        raise argparse.ArgumentTypeError("expected CARD:REASON")
    return {"card": parts[0].strip(), "reason": parts[1].strip()}


def parser():
    description, help_text = __doc__.split("\n\n", 1)
    ap = argparse.ArgumentParser(prog=TOOL, description=description, epilog=help_text,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    subs = ap.add_subparsers(dest="cmd", required=True)
    add = subs.add_parser("add", help="append a project's strategy and decisions")
    add.add_argument("project")
    add.add_argument("--id", help="record ID, defaulting to the project slug")
    add.add_argument("--request", help="the original request")
    add.add_argument("--chosen-card", metavar="ID")
    add.add_argument("--rejected", metavar="CARD:REASON", action="append", type=rejected, default=[])
    add.add_argument("--critic-pick")
    add.add_argument("--critic-agreed", choices=("yes", "no", "unknown"))
    add.add_argument("--gate3-changes")
    add.add_argument("--post-views", type=int)
    add.add_argument("--post-notes")
    near = subs.add_parser("near", help="find similar strategies by weighted text overlap")
    near.add_argument("project", nargs="?")
    for name in AXES:
        near.add_argument("--" + name.replace("_", "-"), metavar="TEXT")
    near.add_argument("--takeaway", metavar="TEXT")
    near.add_argument("--question", dest="core_question", metavar="TEXT")
    near.add_argument("--top", type=int, default=5, help="maximum matches (default: 5)")
    listing = subs.add_parser("list", help="list strategies and count critic agreements")
    for sub in (add, near, listing):
        sub.add_argument("--ledger", metavar="DIR", help="ledger directory")
        sub.add_argument("--json", action="store_true", help="write the result or error as JSON")
    return ap


def main(argv):
    args = parser().parse_args(argv)
    try:
        return {"add": cmd_add, "near": cmd_near, "list": cmd_list}[args.cmd](args, where(args) / "ledger.jsonl")
    except NameUsage as exc:
        return jsonerr.fail("no_project", f"{TOOL} {args.cmd}: {exc}")
    except ValueError as exc:
        return jsonerr.fail("invalid", f"{TOOL} {args.cmd}: {exc}", rc=1)
    except (ledger.LedgerError, OSError, RuntimeError) as exc:
        return jsonerr.fail("failed", f"{TOOL} {args.cmd}: {exc}", rc=1)


if __name__ == "__main__":
    try:
        sys.exit(jsonerr.guard(lambda: main(sys.argv[1:])))
    except BrokenPipeError:
        sys.exit(0)
