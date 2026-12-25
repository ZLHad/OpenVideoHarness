"""What the person's earlier films taught, item by item: each top-level bullet of a film's LESSONS.md. Stdlib only.

Read from the film folders ($OVH_PROJECTS or <harness>/projects) and from the store, where bin/vh strategy add keeps a copy
of each delivered film's list, so a film moved off this machine still teaches the next one. The store is lessons/ beside the
strategy ledger ($OVH_STRATEGY, else ~/.ovh/strategy): one <film folder>.md a film (a number after
it when another film has that name), its first line a comment with the film's title, type, engine, folder and id. It stays on this machine; nothing here goes into the harness's own files. bin/vh know finds the items (kind lesson) and
bin/vh know --lessons <project> picks the few closest to a film.
"""
import json, os, re, sys
from pathlib import Path

import identity, projects, video_types
from speccheck import spec_line

HEAD = re.compile(r"\A<!-- ovh-lessons (\{.*?\}) -->\n")
MARK = re.compile(r"(?<![A-Za-z])M([+−–-])")   # the template's own marks decide first (not the M- of LLM-written)
NOT_GOOD = re.compile(r"\b(?:did|do|does|was|is|wo|ca)n['’]?t\b|\b(?:did|do|does|was|is|will|can) ?not\b|\bnot work|不(?:太|是很|怎么|大)?(?:好用|管用|有效)|没(?:有)?效|无效", re.I)
GOOD = re.compile(r"好用|有效|works?\b|what worked", re.I)
BAD = re.compile(r"坑|教训|pitfall|went wrong", re.I)
ENGINES = (("hyperframes", r"hyperframes"), ("canvas-film", r"canvas-film"), ("manim", r"manim"), ("three", r"three\.?js|\b3D\b"),
           ("p5", r"p5|ClaudeAnimationBase"), ("blender", r"blender"), ("page", r"\bpage\b|页面合约|window\.film"))
COMMANDS = re.compile(r"可用命令|commands", re.I)


def store(ledger=None):
    """Where the copies are kept: beside the strategy ledger, wherever that one is (--ledger, $OVH_STRATEGY, ~/.ovh/strategy)."""
    return Path(ledger or os.environ.get("OVH_STRATEGY") or "~/.ovh/strategy").expanduser() / "lessons"


def items(text):
    """[{"line", "kind": works | pitfall | note, "title", "text"}] of a LESSONS.md: its top-level bullets with what is indented
    under them, comments, code and the template's {placeholders} left out."""
    text = re.sub(r"<!--.*?-->", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.S)
    out, kind, fence, skip = [], "note", False, False
    for n, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith("```"):
            fence = not fence
            continue
        if fence:
            continue
        if m := re.match(r"#{1,4} +(.+)", line):
            h = m.group(1)
            mark, skip = MARK.search(h), bool(COMMANDS.search(h))
            kind = ("works" if mark.group(1) == "+" else "pitfall") if mark else "pitfall" if NOT_GOOD.search(h) else "works" if GOOD.search(h) else "pitfall" if BAD.search(h) else "note"
            continue
        if m := re.match(r"(?:[-*]|\d+\.) +(.+)", line):
            if not skip and not m.group(1).lstrip().startswith("{"):
                out.append({"line": n, "kind": kind, "text": m.group(1).strip()})
        elif out and re.match(r"\s+\S", line):
            out[-1]["text"] += " " + re.sub(r"^(?:[-*]|\d+\.) +", "", line.strip())
    for x in out:
        lead = re.match(r"\*\*(.+?)\*\*", x["text"]) or re.match(r"(.+?(?:[。！？；]|[.!?;](?=\s|$)))", x["text"])
        x["title"] = re.sub(r"\*\*|`", "", lead.group(1) if lead else x["text"]).strip()[:120]
    return out


def about(project):
    """{"film", "type", "engine"} as a project's BRIEF says; missing ones are "". engine: the words of ENGINES its Engine line has
    ("hyperframes three"), and three when the project has a three.js of its own."""
    project = Path(project)
    try:
        brief = (project / "BRIEF.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        brief = ""
    kind = video_types.from_brief(project, brief, legacy_mention=True) if brief else None
    title = re.search(r"^#\s+BRIEF\s*[：:—–·|-]+\s*(.+)$", re.sub(r"<!--.*?-->", "", brief, flags=re.S), re.M)
    said = spec_line(brief, "Engine") or ""
    engine = [] if said.startswith("{") else [k for k, pat in ENGINES if re.search(pat, said, re.I)]
    if (project / "three" / "build" / "three.module.js").is_file() and "three" not in engine:
        engine.append("three")
    return {"film": title.group(1).strip() if title else project.name, "type": kind["id"] if kind else "",
            "engine": " ".join(engine)}


def header(f):
    """What a kept copy's first line says of its film, {} when it says nothing readable."""
    try:
        m = HEAD.match(Path(f).read_text(encoding="utf-8", errors="replace"))
        info = json.loads(m.group(1)) if m else {}
    except (OSError, ValueError):
        return {}
    return info if isinstance(info, dict) else {}


def mine(project):
    """What tells a film from another: {"id", "folder", "film"}."""
    project = Path(project)
    return {"id": identity.id_of(project) or "", "folder": project.name, "film": about(project)["film"]}


def same(info, f, film):
    """Whether the kept copy f, whose first line says info, is of film (mine()). Both have an id: the same one, and the folder's name or
    the title too (a film started as a copy of another's folder has its id; one renamed or retitled is still itself). Else the
    folder's name and the title."""
    folder = (info.get("folder") or Path(f).stem) == film["folder"]
    title = info.get("film") in (None, "", film["film"].replace("--", "—"))
    if info.get("id") and film["id"]:
        return info["id"] == film["id"] and (folder or title)
    return folder and title


def films(skip=None):
    """[(folder name, {"film", "type", "engine"}, the file)], a film's own folder before its kept copy."""
    skip, out, seen = Path(skip).resolve() if skip else None, [], []   # seen: the films with a folder here
    try:
        folders = sorted(p for p in projects.projects_base().iterdir() if (p / "LESSONS.md").is_file())
    except OSError:
        folders = []
    for p in folders:
        seen.append(mine(p))
        if skip is None or p.resolve() != skip:
            out.append((p.name, about(p), p / "LESSONS.md"))
    try:
        kept = sorted(store().glob("*.md"))
    except OSError:
        kept = []
    if skip:
        seen.append(mine(skip))
    for f in kept:
        info = header(f)
        if any(same(info, f, x) for x in seen):
            continue
        out.append((f.stem, {k: str(info.get(k) or "") for k in ("type", "engine")} | {"film": str(info.get("film") or f.stem)}, f))
    return out


def all_items(skip=None):
    """Every item of every film: {"folder", "film", "type", "engine", "file", "line", "kind", "title", "text"}."""
    out = []
    for folder, info, f in films(skip):
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        out += [dict(x, folder=folder, file=f.as_posix(), **info) for x in items(text)]
    return out


def any_from_others(project):
    """Whether some other film on this machine has a written LESSONS.md: a look at the first one that has, no more."""
    for _, _, f in films(project):
        try:
            if items(f.read_text(encoding="utf-8", errors="replace")):
                return True
        except OSError:
            continue
    return False


def keep(project, ledger=None):
    """Copy a film's LESSONS.md into the store. → how many items it has (0: nothing written, and none kept)."""
    project = Path(project).resolve()
    try:
        text = (project / "LESSONS.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return 0
    n = len(items(text))
    if n:
        folder = store(ledger)
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / f".{project.name}.{os.getpid()}.tmp"
        who = mine(project)
        info = {k: v.replace("--", "—") for k, v in dict(about(project), **who).items()}   # "--" would end the comment
        dest = next((f for f in sorted(folder.glob("*.md")) if same(header(f), f, who)), None)   # this film's own copy, under an earlier name too
        n_try = 1
        while dest is None:
            f = folder / (f"{project.name}.md" if n_try == 1 else f"{project.name}-{n_try}.md")   # that name is another film's: a number after it
            dest, n_try = None if f.exists() else f, n_try + 1
        tmp.write_text(f"<!-- ovh-lessons {json.dumps(info, ensure_ascii=False)} -->\n{text}", encoding="utf-8")
        tmp.replace(dest)
    return n


if __name__ == "__main__":
    print(__doc__.strip())
    sys.exit(0)
