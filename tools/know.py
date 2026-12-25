"""bin/vh know: what the repo knows about a few words, from the cards and sections that are read when needed, not
before: a few recipes (and components), a style, a section of the playbook (or a type doc, an engine doc), a case.
It answers "what do we have for this" without reading the documents first; the must-read list is not changed by it.

usage: bin/vh know <words…> [--kind recipe,component,style,doc,case,lesson] [-n N] [--json]
       bin/vh know --lessons <project> [-n N] [--json]
       bin/vh know --index [--json]
       bin/vh know --show "<file.md>#<section>" [--json]  (packs: "@namespace/pack:taste/file.md#<section>" or
                                                               "@namespace/pack:domains/file.md#<section>")

  the index   built each time from the files (no cache to go stale): every recipe, skeleton and shot-grammar card in
              recipes/ (its frontmatter: name, one_liner, family, role, intent, needs, types, engines, pitfalls; a
              card's grammar and code), every style
              (styles/<slug>/STYLE.md's title and 一句话, tokens.json's family, transitions, camera, type_anim,
              texture), every component (components/<name>/slots.json: its name, summary and painters, its tags if
              it has some, and each slot's name and text; lib/ and LICENSES/ have none, so they are not components),
              and the ## and ### sections of playbook/*.md, video-types/*.md, engines/*.md
              and cases/*.md, plus taste and domains pack documents, cut where tools/readpath.py cuts them
              (readpath.outline). A section, a recipe or a card can carry tags of its own in a comment, for the words
              a seeker uses that its text lacks: <!-- know: 翻页,
              纸面 -->. And the person's own lessons: each top-level bullet of the LESSONS.md of their earlier films
              (tools/lessons.py), which stay on this machine
  matching    the words as they are written: Latin words in lower case, Chinese as pairs of characters (章节进度条:
              章节 节进 进度 度条), scored BM25 over each unit's title and tags (×3), its one-line summary (×2) and its
              text (×1), weighed by how many of the words it has, with a bonus for a word found whole in the title or
              tags. No vectors, no model
  answer      by kind, best first: up to 3 recipes, 2 components, 1 style, 1 doc section, 1 case, 2 lessons (-n N: N of each;
              --kind: only these kinds, 5 of each unless -n), each with half the words or more; a kind that has none
              shows its best one, marked partial (not lessons). Each: where (file:line), its title, its summary, the words that
              matched. --index: the index itself, the metadata of every unit, without its text
  strong      a hit that has three quarters of the words or more, and either half of them in its title, tags or summary,
              or a score of 10 or more. A Chinese word written without spaces counts here as pairs that do not overlap (婚礼回顾:
              婚礼 and 回顾, not the 礼回 across them). When no hit is strong the answer says so first: what follows is the nearest
              there is, and the repo may have nothing on this; for one word, it has no section of its own and that word comes up here
  --lessons   the few lessons (8, or -n N; at most 3 from one film) closest to a film: made in the same engine, of the same
              type, or sharing its BRIEF's words. Read them once your own direction is written down, before the scenes. They
              are what one film found, not rules: each says which film it comes from
  --show      one section of a markdown file, to read it without the whole file ("<file>#..<section>": from the file's start
              through that section): its text, a ## section with the ### under
              it. <section> is the heading, or the start of it, or a part of it (审阅页, 4., 长片); when more than one fits at the
              best of those, the one that holds the rest, else they are listed, not guessed (exit 1). With no #section: the
              file's sections

--json: {"version": 1, "query", "terms", "strong", "hits": [{"kind", "id", "title", "file", "line", "summary", "tags",
"pack", "tier", "score", "matched", "partial", "strong"}], "units": n, "by_kind": {kind: n}}; --index --json: {"version": 1, "units": [{"kind",
"id", "title", "file", "line", "summary", "tags", "pack", "tier", "chars"}], "by_kind"}; --show --json: {"version": 1, "file", "section", "level",
"line", "chars", "text"}, with no #section {"version": 1, "file", "sections": [{"section", "level", "line", "chars"}]}; --lessons --json: {"version": 1, "project", "films": n, "items": n, "lessons": [{"film", "type",
"engine", "kind": works | pitfall | note, "title", "text", "file", "line", "why": [engine | type | words]}]}. Exit: 0 ·
1 nothing matched, no such file or section · 2 usage.
"""
import argparse, json, math, re, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
import pack_roots, video_types   # noqa: E402,E401
import lessons, readpath   # noqa: E402,E401

KINDS = ("recipe", "component", "style", "doc", "case", "lesson")
QUOTA = {"recipe": 3, "component": 2, "style": 1, "doc": 1, "case": 1, "lesson": 2}
RECIPE_TAGS = ("family", "role", "intent", "needs", "types", "engines", "pitfalls", "grammar", "code")   # grammar, code: a shot-grammar card's
WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]*|[㐀-鿿豈-﫿]+")
OWN_TAGS = re.compile(r"<!--\s*know:\s*(.*?)-->", re.S)


def terms(text):
    """The words of a text as the index counts them: Latin in lower case (a hyphenated word also as its parts),
    Chinese as overlapping pairs of characters (one character alone stays one)."""
    out = []
    for m in WORD.finditer(text or ""):
        w = m.group(0)
        if w[0].isascii():
            w = w.lower().strip(".+-")
            out.append(w)
            parts = [x for x in re.split(r"[-_.+]", w) if x]
            if len(parts) > 1:
                out += parts
        else:
            out += [w[i:i + 2] for i in range(len(w) - 1)] or [w]
    return out


def wanted(query):
    """The words a hit is asked to have, once each: as terms() splits them, but a Chinese word as pairs that do not overlap
    (婚礼回顾: 婚礼 回顾; 章节进度条: 章节 进度 度条, the last pair taking the character left over)."""
    out = []
    for m in WORD.finditer(query or ""):
        w = m.group(0)
        out += terms(w) if w[0].isascii() else [w[i:i + 2] for i in range(0, len(w) - 1, 2)] + ([w[-2:]] if len(w) % 2 and len(w) > 1 else [w] if len(w) == 1 else [])
    return list(dict.fromkeys(out))


def first_sentence(text):
    """The first sentence of a section's prose: no heading, list marker, table, code or comment."""
    for line in text.splitlines():
        s = line.strip()
        if not s or s.startswith(("#", "|", "```", "<!--", ">")):
            continue
        s = re.sub(r"^[-*] +|^\d+\. +", "", s)
        s = re.sub(r"\*\*|`", "", s)
        m = re.match(r"(.+?[。！？.!?])(\s|$)", s)
        return (m.group(1) if m else s)[:160]
    return ""


def unit(kind, uid, title, file, line, summary, tags, body, item=None, below=()):
    origin = {"pack": item.pack, "tier": item.tier} if item else {"pack": pack_roots.BUILTIN, "tier": "verified"}
    if below:
        origin["overrides"] = below
    return {"kind": kind, "id": uid, "title": title, "file": file, "line": line, "summary": summary, **origin,
            "tags": sorted({t for t in tags if t}), "body": body}


def frontmatter(path):
    """A lenient read of a --- frontmatter block: key: value lines and [a, b] lists; {} when there is none."""
    lines = path.read_text(encoding="utf-8").split("\n")
    if not lines or lines[0].strip() != "---":
        return {}, "\n".join(lines)
    end = next((i for i in range(1, len(lines)) if lines[i].strip() == "---"), None)
    if end is None:
        return {}, "\n".join(lines)
    fm = {}
    for line in lines[1:end]:
        m = re.match(r"([A-Za-z_]+):\s*(.*)$", line)
        if m:
            v = m.group(2).strip()
            fm[m.group(1)] = [x.strip().strip("'\"") for x in v[1:-1].split(",") if x.strip()] if v.startswith("[") and v.endswith("]") else v.strip("'\"")
    return fm, "\n".join(lines[end + 1:])


def own_tags(body):
    """The tags a section gives itself: <!-- know: 翻页, 纸面 --> (commas, Chinese commas or 、 between them)."""
    return [t.strip() for m in OWN_TAGS.finditer(body) for t in re.split(r"[,，、]", m.group(1)) if t.strip()]


def flat(v):
    return [str(x) for x in v] if isinstance(v, list) else [str(v)] if v not in (None, "") else []


def doc_units(path, rel, kind, item=None, below=()):
    secs = readpath.outline(path)
    title = next((h for lv, h, _, _ in secs if lv == 1 and h), path.stem)
    for lv, h, line, body in secs:
        name = title if lv == 1 else f"{title} › {h}"
        yield unit(kind, f"{rel}#{line}", name, rel, line, first_sentence(body), own_tags(body), body, item, below)


def build():
    """Every unit of the index, in a fixed order."""
    units = []
    for item, below in pack_roots.visible(pack_roots.item_index("recipes")):
        f = item.path
        if f.name in ("README.md", "_TEMPLATE.md") or "LICENSES" in f.parts:
            continue
        try:
            fm, body = frontmatter(f)
        except (OSError, UnicodeDecodeError):
            continue
        if not fm:
            continue
        rel = item.reference
        tags = [t for k in RECIPE_TAGS for t in flat(fm.get(k))] + [fm.get("id", f.stem)] + own_tags(body)   # a card's other names too
        units.append(unit("recipe", fm.get("id", f.stem), fm.get("name") or f.stem, rel, 1, fm.get("one_liner", ""), tags, body, item, below))
    for item, below in pack_roots.visible(pack_roots.item_index("components")):
        f = item.path / "slots.json"
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict):
            continue
        name = str(d.get("name") or f.parent.name)
        slots = [x for x in d.get("slots") or [] if isinstance(x, dict)] if isinstance(d.get("slots"), list) else []
        tags = [name] + flat(d.get("painters")) + flat(d.get("tags")) + [str(x["name"]) for x in slots if x.get("name")]
        body = "\n".join(f"{x.get('name', '')}: {x.get('text', '')}" for x in slots)
        units.append(unit("component", name, name, f"{item.reference}/slots.json", 1, str(d.get("summary") or ""), tags, body, item, below))
    try:
        lib = json.loads((ROOT / "styles" / "families.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        lib = {}
    fam = {f.get("id"): [f.get("zh", ""), f.get("en", "")] for f in lib.get("families", []) if isinstance(f, dict)}
    words = {(dim, k): [v.get("zh", ""), v.get("en", "")] for dim, t in (lib.get("tags") or {}).items() if isinstance(t, dict)
             for k, v in (t.get("values") or {}).items() if isinstance(v, dict)}
    def style_words(tok):
        out = list(fam.get(tok.get("family"), [])) if isinstance(tok.get("family"), str) else []
        for dim, v in (tok.get("tags") or {}).items() if isinstance(tok.get("tags"), dict) else []:
            if isinstance(v, str):
                out += words.get((dim, v), [])
        return [w for w in out if w]
    for item, below in pack_roots.visible(pack_roots.item_index("styles")):
        d = item.path
        f = d / "STYLE.md"
        if not f.is_file():
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        head = re.search(r"^# (.+)$", text, re.M)
        one = re.search(r"^一句话：(.+)$", text, re.M)
        tags = [d.name]
        try:
            tok = json.loads((d / "tokens.json").read_text(encoding="utf-8"))
            tags += flat(tok.get("family")) + flat(tok.get("transitions")) + flat(tok.get("camera")) + flat(tok.get("type_anim"))
            tags += style_words(tok)   # the family's names and the tag words (styles/families.json)
            tags += flat((tok.get("texture") or {}).get("type")) + flat((tok.get("name") or {}).get("en"))
        except (OSError, ValueError, AttributeError):
            pass
        units.append(unit("style", d.name, head.group(1).strip() if head else d.name, f"{item.reference}/STYLE.md", 1,
                          one.group(1).strip() if one else first_sentence(text), tags, text, item, below))
    for folder, kind in (("playbook", "doc"), ("video-types", "doc"), ("engines", "doc"), ("cases", "case")):
        if folder == "video-types":
            for entry in video_types.core_types():
                units.extend(doc_units(Path(entry["path"]), entry["reference"], kind))
            for item, entry, below in video_types.visible_items():
                if item.pack != pack_roots.BUILTIN:
                    try:
                        units.extend(doc_units(item.path, entry["reference"], kind, item, below))
                    except (OSError, UnicodeError):
                        continue
            continue
        for f in sorted((ROOT / folder).glob("*.md")):
            if f.name == "README.md" and kind == "case":
                continue
            units.extend(doc_units(f, f.relative_to(ROOT).as_posix(), kind))
    for kind in ("taste", "domains"):
        for item, below in pack_roots.visible(pack_roots.item_index(kind)):
            try:
                units.extend(doc_units(item.path, item.reference, "doc", item, below))
            except (OSError, UnicodeDecodeError):
                continue
    for x in lessons.all_items():   # the person's own, on this machine: not a pack's, not the repo's
        units.append(dict(unit("lesson", f"{x['folder']}#{x['line']}", x["title"], x["file"], x["line"], x["text"], [], x["text"]),
                          pack=None, tier=None, film=x["film"]))
    return units


def is_strong(u, need, cover, score):
    """Most of the words, and not only somewhere in the body: half of them in the title, tags or summary, or a high score."""
    head = set(terms(u["title"])) | {x for tag in u["tags"] for x in terms(tag)} | set(terms(u["summary"]))
    return cover >= 0.75 and (len(head & set(need)) / len(need) >= 0.5 or score >= 10)


def search(units, query, kinds, n):
    q, need = terms(query), wanted(query)
    if not q:
        return [], []
    whole = [w.lower() for w in query.split() if w.strip()]
    docs = []
    for u in units:
        tf = Counter()
        for t in terms(u["title"]) + [x for tag in u["tags"] for x in terms(tag)]:
            tf[t] += 3
        for t in terms(u["summary"]):
            tf[t] += 2
        for t in terms(u["body"]):
            tf[t] += 1
        docs.append((u, tf, sum(tf.values())))
    N = len(docs)
    avg = sum(d[2] for d in docs) / max(1, N)
    df = Counter(t for _, tf, _ in docs for t in set(tf) if t in set(q))
    hits = []
    for u, tf, length in docs:
        if kinds and u["kind"] not in kinds:
            continue
        score, matched = 0.0, []
        for t in dict.fromkeys(q):
            f = tf.get(t, 0)
            if not f:
                continue
            idf = math.log(1 + (N - df[t] + 0.5) / (df[t] + 0.5))
            score += idf * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * length / max(1.0, avg)))
            matched.append(t)
        cover = sum(t in tf for t in need) / len(need)
        score *= 0.5 + cover   # a unit with more of the words outranks one that repeats one of them
        head = (u["title"] + " " + " ".join(u["tags"])).lower()
        for w in whole:
            if w in head:
                score += 2.0
                matched.append(w)
        if score > 0:
            hits.append(dict({k: v for k, v in u.items() if k != "body"}, score=round(score, 3), matched=sorted(set(matched)),
                             partial=len(need) > 1 and cover < 0.5, strong=is_strong(u, need, cover, score)))
    hits.sort(key=lambda h: (-h["score"], h["file"], h["line"]))
    out, seen = [], Counter()
    for h in hits:   # those with half the words or more; a kind with none of them shows its best one, marked partial
        cap = n if n else (QUOTA[h["kind"]] if not kinds else 5)
        if seen[h["kind"]] < cap and not h["partial"]:
            out.append(h)
            seen[h["kind"]] += 1
    for k in KINDS:
        if not seen[k] and k != "lesson":   # a film's lesson on something else is no answer
            best = next((h for h in hits if h["kind"] == k), None)
            if best is not None:
                out.append(best)
    order = {k: i for i, k in enumerate(KINDS)}
    return sorted(out, key=lambda h: (order[h["kind"]], -h["score"])), q


def for_film(project, n=8):
    """The lessons of the person's other films closest to this one, best first: (the picks, films, items). The engine a lesson
    was learnt in says most, then the type, then the words the two share."""
    info = lessons.about(project)
    try:
        brief = re.sub(r"<!--.*?-->|\{[^{}\n]*\}", " ", (Path(project) / "BRIEF.md").read_text(encoding="utf-8", errors="replace"), flags=re.S)
    except OSError:
        brief = ""
    lines = [m.group(1) for m in re.finditer(r"(?m)^- (?:Concept|Takeaway|Core question|Recurring motif|Motion|Refs|Style refs)[^:：]*[:：](.*)$", brief)]
    q = set(wanted(" ".join([info["film"], *lines])))
    pool = lessons.all_items(skip=project)
    bags = [set(terms(x["text"])) for x in pool]
    df = Counter(t for bag in bags for t in bag & q)
    engine, scored = set(info["engine"].split()), []
    for x, bag in zip(pool, bags):
        why = [w for w, same in (("engine", engine & set(x["engine"].split())), ("type", info["type"] and x["type"] == info["type"])) if same]
        words = sum(math.log(1 + len(pool) / df[t]) for t in bag & q) / math.sqrt(max(20, len(bag)))
        score = 1.5 * len(engine & set(x["engine"].split())) / max(1, len(engine)) + 1.0 * ("type" in why) + words + 0.2 * (x["kind"] != "note")
        if why or words > 1:
            scored.append((-score, x["file"], x["line"], dict(x, why=why + (["words"] if words > 1 else []))))
    out, of = [], Counter()
    for *_, x in sorted(scored, key=lambda s: s[:3]):
        if of[x["file"]] < 3 and len(out) < n:
            of[x["file"]] += 1
            out.append(x)
    return out, len({x["file"] for x in pool}), len(pool)


def main_lessons(arg, n, as_json):
    from projects import Usage, project_dir
    try:
        project = project_dir(arg)
    except Usage as e:
        print(f"bin/vh know: {e}", file=sys.stderr)
        return 2
    picks, films, total = for_film(project, n or 8)
    if as_json:
        keys = ("film", "type", "engine", "kind", "title", "text", "file", "line", "why")
        print(json.dumps({"version": 1, "project": Path(project).as_posix(), "films": films, "items": total,
                          "lessons": [{k: x[k] for k in keys} for x in picks]}, ensure_ascii=False, indent=1))
        return 0
    if not picks:
        print("lessons: nothing from earlier films yet (each film's LESSONS.md; bin/vh strategy add keeps a copy at delivery)" if not total
              else f"lessons: {total} from {films} earlier film(s), none close to this one; bin/vh know <words> --kind lesson looks among them")
        return 0
    print(f"lessons · {len(picks)} of {total} from {films} earlier film(s), the closest to this one · what one film found, not a rule")
    for x in picks:
        print(f"  {dict(works='+', pitfall='−').get(x['kind'], '·')} {readpath_cut(x['text'], 260)}")
        print(f"      《{x['film']}》 · {x['file']}:{x['line']}")
    return 0


def show(target):
    """--show "<file.md>#<section>": (the file, the section's dict or None, the file's sections, candidates when it was
    not one). None for the file when it is not a markdown file in the repo."""
    rel, _, want = target.partition("#")
    rel = rel.strip()
    if rel.startswith("@"):
        if rel.partition(":")[2].startswith("types/"):
            entry = video_types.resolve(rel)
            f = Path(entry["path"]) if entry else None
        else:
            f = pack_roots.documentation(rel)
        if f is None:
            return None, None, [], []
    else:
        f = (ROOT / rel).resolve()
        if not rel or f.suffix != ".md" or not f.is_file() or ROOT not in f.parents:
            return None, None, [], []
        rel = f.relative_to(ROOT).as_posix()
    secs = readpath.outline(f)
    listed = [{"section": h, "level": lv, "line": n,
               "chars": sum(len(x[3]) for x in secs[i:next((j for j in range(i + 1, len(secs)) if secs[j][0] <= lv), len(secs))])}
              for i, (lv, h, n, _) in enumerate(secs) if h]
    want = want.strip().lstrip("#").strip()
    through = want.startswith("..")   # from the file's start through this section
    want = want[2:].strip() if through else want
    if not want:
        return rel, None, listed, []
    low = want.lower()
    for pick in (lambda h: h.lower() == low, lambda h: h.lower().startswith(low), lambda h: low in h.lower()):
        found = [i for i, (_, h, _, _) in enumerate(secs) if h and pick(h)]
        if found:
            break
    def span(i):
        return next((j for j in range(i + 1, len(secs)) if secs[j][0] <= secs[i][0]), len(secs))
    if len(found) > 1 and span(found[0]) > found[-1]:   # 5. and the 5.1, 5.2 under it: the one that holds them
        found = found[:1]
    if len(found) != 1:
        return rel, None, listed, [secs[i][1] for i in found]
    i = found[0]
    lv, h, n, _ = secs[i]
    end = span(i)
    body = "\n".join(x[3] for x in secs[0 if through else i:end]).rstrip() + "\n"
    return rel, {"section": h, "level": lv, "line": 1 if through else n, "chars": len(body), "text": body}, listed, []


def main_show(target, as_json):
    rel, sec, listed, cands = show(target)
    if rel is None:
        path = target.partition("#")[0] or target
        if path.strip().startswith("@"):
            print(f"bin/vh know --show: no such markdown file in a pack: {path} (\"@namespace/pack:kind/file.md#<section>\")", file=sys.stderr)
        else:
            print(f"bin/vh know --show: no such markdown file in the repo: {path} (\"<file.md>#<section>\", the path from the repo's root)", file=sys.stderr)
        return 1
    want = target.partition("#")[2].strip()
    if sec:
        if as_json:
            print(json.dumps({"version": 1, "file": rel, **sec}, ensure_ascii=False, indent=1))
        else:
            print(f"{rel}:{sec['line']} · {sec['chars']:,} characters", file=sys.stderr)
            print(sec["text"], end="")
        return 0
    if not want:
        if as_json:
            print(json.dumps({"version": 1, "file": rel, "sections": listed}, ensure_ascii=False, indent=1))
        else:
            for x in listed:
                print(f"{'  ' * max(0, x['level'] - 1)}{x['section']}  ·  line {x['line']}, {x['chars']:,} characters")
        return 0
    print(f"bin/vh know --show: {rel} has " + (f"{len(cands)} sections for {want!r}: " + "; ".join(cands) if cands else f"no section {want!r}; its sections: "
          + "; ".join(x["section"] for x in listed if x["level"] <= 3)), file=sys.stderr)
    return 1


def main(argv):
    ap = argparse.ArgumentParser(prog="bin/vh know", description=__doc__.split("\n\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog="\n\n".join(__doc__.split("\n\n")[1:]))
    ap.add_argument("words", nargs="*")
    ap.add_argument("--kind", help=f"only these kinds, comma-separated ({', '.join(KINDS)})")
    ap.add_argument("-n", type=int, default=0, help="this many of each kind")
    ap.add_argument("--index", action="store_true", help="the index itself, without the texts")
    ap.add_argument("--lessons", metavar="PROJECT", help="the lessons of your earlier films closest to this one")
    ap.add_argument("--show", metavar="FILE#SECTION", help="one section of a markdown file (no #section: the file's sections)")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    kinds = [k.strip() for k in (a.kind or "").split(",") if k.strip()]
    if set(kinds) - set(KINDS) or a.n < 0:
        print(f"bin/vh know: --kind takes {', '.join(KINDS)}; -n is 0 or more", file=sys.stderr)
        return 2
    if a.show is not None:
        if a.words or a.index or a.kind or a.n or a.lessons is not None:
            print("bin/vh know: --show takes one \"<file.md>#<section>\" and nothing else but --json", file=sys.stderr)
            return 2
        return main_show(a.show, a.json)
    if a.lessons is not None:
        if a.words or a.index or a.kind:
            print("bin/vh know: --lessons takes one project and nothing else but -n and --json", file=sys.stderr)
            return 2
        return main_lessons(a.lessons, a.n, a.json)
    units = build()
    by_kind = dict(Counter(u["kind"] for u in units))
    if a.index:
        if a.words:
            print("bin/vh know: --index takes no words", file=sys.stderr)
            return 2
        meta = [dict({k: v for k, v in u.items() if k != "body"}, chars=len(u["body"])) for u in units]
        if a.json:
            print(json.dumps({"version": 1, "units": meta, "by_kind": by_kind}, ensure_ascii=False, indent=1))
        else:
            print(f"the index: {len(units)} units · " + " · ".join(f"{k} {by_kind.get(k, 0)}" for k in KINDS))
            for m in meta:
                print(f"  {m['kind']:<9} {m['file']}:{m['line']}  {readpath_cut(m['title'], 70)}")
        return 0
    query = " ".join(a.words).strip()
    if not query:
        print("bin/vh know: a few words to look for (bin/vh know 翻页 纸面 转场), or --index", file=sys.stderr)
        return 2
    hits, q = search(units, query, kinds, a.n)
    out = sys.stderr if a.json else sys.stdout
    print(f"know · {query} · {len(units)} units", file=out)
    strong = any(h["strong"] for h in hits)
    if hits and not strong:
        print("no section of its own on this; where it comes up:" if len(wanted(query)) == 1 else "nothing matched strongly: the repo may have nothing on this; the nearest it has:", file=out)
    kind = None
    for h in hits:
        if h["kind"] != kind:
            kind = h["kind"]
            print(f"{kind}", file=out)
        where = f"{h['file']}:{h['line']}" if h["kind"] in ("doc", "case", "lesson") else h["file"]
        print(f"  {readpath_cut(h['title'], 56)}  ·  {where}", file=out)
        if h["summary"]:
            print(f"      {readpath_cut(h['summary'], 100)}", file=out)
        print(f"      matched: {' '.join(h['matched'])}" + (" (partial: under half the words)" if h["partial"] else ""), file=out)
    if not hits:
        print("  nothing matched: other words, or bin/vh recipes list / bin/vh style list", file=out)
    if a.json:
        print(json.dumps({"version": 1, "query": query, "terms": q, "strong": strong, "hits": hits, "units": len(units), "by_kind": by_kind}, ensure_ascii=False, indent=1))
    return 0 if hits else 1


def readpath_cut(s, n):
    """One line, cut to n columns (a CJK character takes two)."""
    s, w, out = re.sub(r"\s+", " ", str(s or "")), 0, ""
    for ch in s:
        cw = 2 if ord(ch) > 0x2E7F else 1
        if w + cw > n:
            return out + "…"
        out, w = out + ch, w + cw
    return out


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except BrokenPipeError:
        sys.exit(0)
    except (OSError, UnicodeDecodeError) as e:
        print(f"bin/vh know: {e}", file=sys.stderr)
        sys.exit(1)
