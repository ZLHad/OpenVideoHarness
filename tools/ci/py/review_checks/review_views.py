"""bin/vh review --body, --stage and --words: what a client shows in a window of its own, the same as tools/review.py's functions
called the way a client calls them: page_for(…), past when the page is not this round, body(), the decisions as compact cards and
the marks; stage_for(…); T and gate_title. On copies of the review fixtures (demo: three pages, the last this round, and a page 2b
whose picture is gone and whose other has a space in its name; zh; en), with --live, --lang and --link-base. The showcase films
keep no review page and no film in git, so the fixtures are what there is to show. Nothing is written in the films, nothing logged;
a page that is not there or still holds placeholders, and a film not in the project, exit 2. Prints what was compared, or what differs."""
import json, os, shutil, subprocess, sys
from pathlib import Path
from urllib.parse import quote
sh, root, t = sys.argv[1:4]
sys.path.insert(0, f"{root}/tools")
import review   # noqa: E402

bad = []
for name in ("demo", "zh", "en"):
    shutil.copytree(f"{root}/tools/fixtures/review/{name}", f"{t}/{name}")
    os.makedirs(f"{t}/{name}/out", exist_ok=True)
    open(f"{t}/{name}/out/draft.mp4", "w").close()   # a film for the player: its markup takes the path, not the frames
shutil.copy(f"{t}/demo/out/review/card-A.svg", f"{t}/demo/out/review/a b.svg")
with open(f"{t}/demo/out/review/gate-2b.json", "w", encoding="utf-8") as f:
    json.dump({"summary": "分镜第二页", "decisions": [{"id": "pick", "question": "用哪一张？", "options": ["A", "B"], "recommend": "A", "reply": "A / B"}],
               "assets": [{"path": "out/review/gone.png", "caption": "挪走了"}, {"path": "out/review/a b.svg", "caption": "带空格", "for": "pick"}],
               "least_sure": [{"id": "0–5 s", "note": "开头"}], "listen": [{"t": 12.5, "note": "这里"}]}, f, ensure_ascii=False)


def files(d):
    return sorted((str(p.relative_to(d)), p.stat().st_size, p.stat().st_mtime_ns) for p in Path(d).rglob("*") if p.is_file())


before = {n: files(f"{t}/{n}") for n in ("demo", "zh", "en")}


def vh(*a):
    return subprocess.run([sh, f"{root}/bin/vh", *a], capture_output=True, text=True, stdin=subprocess.DEVNULL)


def linker(base):
    return (lambda rel: base + quote(rel, safe="/")) if base is not None else None


def gate_view(project, g, base, live, lang):
    """What the gate view shows, the client's way: (the markup, the record --json prints)."""
    pages = review.gate_pages(project)
    cur = pages[-1].stem[5:] if pages else None
    page = review.page_for(project, g or cur, link=linker(base), live=live, lang=lang)
    page.past = not pages or pages[-1].stem[5:] != page.gate
    body = page.body()
    cards = "".join(page.decision(i + 1, d) for i, d in enumerate(page.d["decisions"]))
    rec = {"version": 1, "tool": "bin/vh review", "gate": page.gate, "current": page.gate == cur, "this_round": cur, "title": page.title(),
           "lang": page.lang, "take_all": page.take_all(), "html": body, "errors": page.errors, "warnings": page.warnings,
           "summary": page.d["summary"], "cards": cards, "marks": page.marks(), "not_reviewed": page.d["not_reviewed"],
           "decisions": [{"id": d["id"], "question": d["question"], "recommend": d["recommend"], "options": [o["id"] for o in d["options"]]} for d in page.d["decisions"]]}
    return body, json.loads(json.dumps(rec, default=str))


n = 0
WAYS = ((None, False, None), ("/f/k%20y/", True, "en"), ("/f/k%20y/", False, "zh"), (None, True, None))   # link base, live, lang
for name, gates in (("demo", ["1", "2", "2b", "3", None]), ("zh", ["1", None])):
    project = Path(t, name).resolve()
    for g in gates:
        for i, (base, live, lang) in enumerate(WAYS):
            args = ["review", str(project)] + ([g] if g else []) + ["--body"] + (["--live"] if live else []) + (["--lang", lang] if lang else []) \
                + (["--link-base", base] if base is not None else [])
            body, rec = gate_view(project, g, base, live, lang)
            r = vh(*args, "--json")
            n += 1
            if r.returncode or json.loads(r.stdout or "{}") != rec:
                got = json.loads(r.stdout or "{}") if r.returncode == 0 else {}
                bad.append(f"{' '.join(args[2:])} --json (exit {r.returncode}): differs in {sorted(k for k in rec if got.get(k) != rec[k])[:6]} {r.stderr[-160:]}")
            if i < 2:
                r = vh(*args)
                n += 1
                if r.returncode or r.stdout != body:
                    bad.append(f"{' '.join(args[2:])} (exit {r.returncode}): not page_for(…).body() ({len(r.stdout)} / {len(body)} characters) {r.stderr[-160:]}")
quiet = json.loads(vh("review", f"{t}/demo", "2b", "--body", "--json").stdout or "{}")
if quiet.get("current") is not False or not quiet.get("errors") or 'class="g-gone"' not in quiet.get("html", ""):
    bad.append(f"a page that is not this round, a file of it gone: not said quietly ({quiet.get('current')}, {quiet.get('errors')})")
if "/f/k%20y/out/review/a%20b.svg" not in json.loads(vh("review", f"{t}/demo", "2b", "--body", "--link-base", "/f/k%20y/", "--json").stdout or "{}").get("html", ""):
    bad.append("--link-base: a file with a space in its name is not linked as the base and its quoted path")
for name in ("demo", "zh", "en"):
    project = Path(t, name).resolve()
    for base in (None, "/f/k%20y/"):
        html = review.stage_for(project, "out/draft.mp4", linker(base))
        args = ["review", str(project)] + (["--stage", "out/draft.mp4"] if base is None else ["--stage=out/draft.mp4", "--link-base", base])
        r, rj = vh(*args), vh(*args, "--json")
        n += 2
        if r.returncode or r.stdout != html or rj.returncode or json.loads(rj.stdout or "{}") != {"version": 1, "tool": "bin/vh review", "film": "out/draft.mp4", "html": html}:
            bad.append(f"{name} --stage{' --link-base' if base else ''}: not stage_for(…) (exit {r.returncode}, {rj.returncode}) {r.stderr[-160:]}")
w = json.loads(vh("review", "--words", "--json").stdout or "{}")
gates = {g: {"zh": review.gate_title(g, "zh"), "en": review.gate_title(g, "en")} for g in sorted(review.GATES, key=review.GATE_ORDER.get)}
want = {"version": 1, "tool": "bin/vh review", "words": json.loads(json.dumps(review.T)), "gates": gates,
        "page_n": {"zh": review.PAGE_N[0], "en": review.PAGE_N[1]}, "other_page": {"zh": review.OTHER_PAGE[0], "en": review.OTHER_PAGE[1]}}
if w != want or list(w.get("gates", {})) != ["1", "E0", "E1", "2", "E2", "E3", "E4", "3", "E5"]:
    bad.append(f"review --words --json is not T and each stop's name in review order: {sorted(w)}")


def title(g, lang):   # a page's name from the words alone, as review --words -h says
    if g in w["gates"]:
        return w["gates"][g][lang]
    if len(g) > 1 and g[-1].isalpha() and g[:-1] in w["gates"]:
        return w["gates"][g[:-1]][lang] + w["page_n"][lang].format(n=ord(g[-1].lower()) - ord("a") + 1)
    return w["other_page"][lang].format(g=g)


if w == want:
    odd = [(g, lang) for g in ("1", "2b", "E3c", "3", "3B", "final", "2bb", "E9") for lang in ("zh", "en") if title(g, lang) != review.gate_title(g, lang)]
    if odd:
        bad.append(f"a page's name from --words is not gate_title's: {odd}")
h = vh("review", "--words").stdout.splitlines()
if len(h) != len(gates) + len(review.T["zh"]) or not h[0].startswith("gate 1\t"):
    bad.append(f"review --words: not a line a stop and a word: {h[:2]}")
# what fails: no such page, a page with placeholders left, a film not in the project
with open(f"{t}/zh/out/review/gate-E1.json", "w", encoding="utf-8") as f:
    json.dump({"summary": "{填：一句话}", "decisions": []}, f, ensure_ascii=False)
for args, code in ((["zh", "9", "--body"], "not_found"), (["zh", "E1", "--body"], "invalid"), (["zh", "--stage", "out/none.mp4"], "not_found"),
                   (["zh", "--stage", "../zh/out/draft.mp4"], "not_found"), (["zh", "--stage", "BRIEF.md"], "usage")):
    r = vh("review", f"{t}/{args[0]}", *args[1:], "--json")
    if r.returncode != 2 or json.loads(r.stdout or "{}").get("error", {}).get("code") != code or not r.stderr.strip():
        bad.append(f"review {' '.join(args)}: exit {r.returncode}, {r.stdout[:160]!r} (want 2, {code})")
os.remove(f"{t}/zh/out/review/gate-E1.json")
for name, was in before.items():
    if files(f"{t}/{name}") != was:
        bad.append(f"{name}: --body, --stage or --words wrote in the film: {sorted(set(files(f'{t}/{name}')) ^ set(was))[:4]}")
print("\n".join(bad) if bad else f"{n} outputs the same as review.py's, the words, the failures, nothing written")
sys.exit(1 if bad else 0)
