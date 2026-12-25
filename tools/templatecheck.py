"""Is the film still its engine's template? bin/vh check fails it while it is: a placeholder is never delivered.

usage: python3 tools/templatecheck.py <project> [--film <video>] [--json f]
exit status: 0 nothing of the template left (or nothing to look at), 1 something is (a line each), 2 not a project
--film: the video being checked. One that is not the film (a sketch or sample under out/review/ or out/check/, a proxy, a kept
        version, frames, cache, an animatic) is not held to this: those are made while the film is still the template
--json f: the result as JSON in a file, for bin/vh check's record: {"version": 1, "project", "film", "pages", "findings":
        [{"what", "file", "line", "message"}], "skipped"}; "skipped" is why nothing was looked at (null when it was)

Three things count, each a finding of its own:
  page    a file of the film is the engine's example, byte for byte (the frame size bin/vh new writes aside, and the marker
          line below): engines/page/template/film.html or film-three.html, canvas-film's src/50-shots.js, ClaudeAnimationBase's
          src/scenes/demo.js while the page loads it; for HyperFrames, the scaffold's composition, its one heading "Title"
  marker  a file of the film still carries OVH:PLACEHOLDER, the one marker every engine's example puts in the part to
          replace (bin/vh hf-init writes it into HyperFrames' scaffold): deleting that line is part of replacing the example
  brief   a line of the BRIEF that bin/vh check measures the film against is still a {…}: the Output line's frame size or
          frame rate, or the Resolution line (templates/BRIEF.md names these as the ones to fill; its other braces are notes
          for people, and an Output length still open is a target, not a blank here)
The film's files: with an edit list (edit.json), the pages its sources name; else the project's page, the first there of
film.html, index.html and studio.html (the one bin/vh frames and render draw: tools/film/host.mjs). For each page, the page
and the scripts and compositions it loads from the project (one level).
"""
import argparse, json, re, sys
from pathlib import Path

from speccheck import spec_line

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent

MARKER = "OVH:PLACEHOLDER"
# each engine's example of a film: what a project gets from bin/vh new until it is replaced
EXAMPLES = {
    "page": ROOT / "engines/page/template/film.html",
    "page, 3D": ROOT / "engines/page/template/film-three.html",
    "canvas-film": ROOT / "engines/canvas-film/template/src/50-shots.js",
    "ClaudeAnimationBase": ROOT / "engines/ClaudeAnimationBase/src/scenes/demo.js",
}
# HyperFrames' scaffold (hyperframes init, 0.8.x): its composition is one heading that reads "Title"
HF_TITLE = re.compile(r"<h1\b[^>]*\bid=[\"']title[\"'][^>]*>\s*Title\s*</h1>")
PAGES = ("film.html", "index.html", "studio.html")
NOT_THE_FILM = ("review", "check", "proxy", "versions", "frames", "cache")


def normal(text):
    """A film file as the comparison sees it: the marker's lines out, the frame size bin/vh new writes put back to one value,
    line ends and trailing space aside."""
    s = "\n".join(x.rstrip() for x in text.replace("\r\n", "\n").split("\n") if MARKER not in x)
    s = re.sub(r"width=\d+, height=\d+", "width=W, height=H", s)
    s = re.sub(r"const W = \d+, H = \d+,", "const W = W, H = H,", s)
    return s.strip()


_examples = None


def examples():
    global _examples
    if _examples is None:
        _examples = {}
        for engine, f in EXAMPLES.items():
            try:
                _examples[normal(f.read_text(encoding="utf-8"))] = (engine, f.relative_to(ROOT).as_posix())
            except OSError:
                pass
    return _examples


def read(f):
    try:
        return f.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def local(project, base, ref):
    """A file a page refers to, when it is in the project: None for one on the web, a data: URL or one outside."""
    ref = ref.split("#")[0].split("?")[0].strip()
    if not ref or re.match(r"^[a-z][a-z0-9+.-]*:|^//", ref, re.I):
        return None
    f = (Path(project) / ref.lstrip("/")) if ref.startswith("/") else (base / ref)
    try:
        f = f.resolve()
        f.relative_to(Path(project).resolve())
    except (OSError, ValueError):
        return None
    return f if f.is_file() else None


def loaded(project, page, text):
    """What a page loads from the project, one level: <script src>, a module's static import, a HyperFrames composition."""
    refs = re.findall(r"<script\b[^>]*\bsrc\s*=\s*[\"']([^\"']+)[\"']", text, re.I)
    refs += re.findall(r"\bdata-composition-src\s*=\s*[\"']([^\"']+)[\"']", text, re.I)
    refs += re.findall(r"\bimport\b[^;\"'()]*?\bfrom\s*[\"'](\.{1,2}/[^\"']+)[\"']", text)
    out = []
    for r in refs:
        f = local(project, page.parent, r)
        if f and f not in out:
            out.append(f)
    return out


def edit_pages(project):
    """The pages an edit list's sources name ({"page": "x.html", …}), in the project; None when there is no edit.json."""
    f = Path(project) / "edit.json"
    if not f.is_file():
        return None
    try:
        d = json.loads(f.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return []
    found = []

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "page" and isinstance(v, str):
                    found.append(v)
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(d)
    out = []
    for r in found:
        p = local(project, Path(project), r)
        if p and p not in out:
            out.append(p)
    return out


def brief_blanks(project):
    """The BRIEF lines bin/vh check needs that are still {…}: [(line number, message)]."""
    f = Path(project) / "BRIEF.md"
    text = read(f)
    if text is None:
        return []
    out = []
    lines = text.split("\n")
    for key in ("Output", "Resolution"):
        v = spec_line(text, key)
        if v is None:
            continue
        n = next((i + 1 for i, x in enumerate(lines) if re.match(rf"^\s*[-*]\s*{key}\s*[:：]", x)), None)
        if key == "Output":
            size = re.search(r"\{[^}]*\}\s*[x×]|[x×]\s*\{[^}]*\}", v)
            rate = re.search(r"\{[^}]*\}\s*fps", v, re.I)
            what = [w for w, hit in (("frame size", size), ("frame rate", rate)) if hit]
            if what:
                out.append((n, f"BRIEF.md line {n}: the Output line's {' and '.join(what)} {'are' if len(what) > 1 else 'is'} still a {{…}} "
                               f"(Output: {v}): bin/vh check measures the film against it"))
        elif re.search(r"\{[^}]*\}", v):
            out.append((n, f"BRIEF.md line {n}: the Resolution line is still {v}: write 1080p, 4k or 1080p, 4k"))
    return out


def is_film(project, film):
    """Is the checked video the film (not a sketch, a sample, a proxy, an animatic …)? True when no video is given."""
    if not film:
        return True
    try:
        parts = Path(film).resolve().relative_to(Path(project).resolve()).parts
    except ValueError:
        return True
    if parts and parts[-1].lower().startswith("animatic"):
        return False
    return not (len(parts) > 2 and parts[0] == "out" and parts[1] in NOT_THE_FILM)


def scan(project, film=None):
    """{"pages", "findings", "skipped"} for a project: what of the template is left in the film."""
    project = Path(project).resolve()
    rel = lambda f: f.relative_to(project).as_posix()   # noqa: E731
    if not is_film(project, film):
        return {"pages": [], "findings": [], "skipped": "not the film (a sketch, sample, proxy or animatic): made while the film is still the template"}
    pages = edit_pages(project)
    if pages is None:
        pages = [project / n for n in PAGES if (project / n).is_file()][:1]   # the one the host draws
    findings, seen = [], set()
    for page in pages:
        text = read(page)
        if text is None:
            continue
        for f in [page] + loaded(project, page, text):
            if f in seen:
                continue
            seen.add(f)
            t = text if f == page else read(f)
            if t is None:
                continue
            ex, hf = examples().get(normal(t)), f.suffix.lower() in (".html", ".htm") and HF_TITLE.search(t)
            if ex:   # the example whole: one finding for the file, its marker included
                findings.append({"what": "page", "file": rel(f), "line": None,
                                 "message": f"{rel(f)} is still the {ex[0]} example ({ex[1]}), unchanged: write the film in it"})
                continue
            if hf:
                findings.append({"what": "page", "file": rel(f), "line": t[:hf.start()].count("\n") + 1,
                                 "message": f"{rel(f)} is still HyperFrames' scaffold: its composition is the one heading \"Title\": write the film in it"})
                continue
            for i, line in enumerate(t.split("\n"), 1):
                if MARKER in line:
                    findings.append({"what": "marker", "file": rel(f), "line": i,
                                     "message": f"{rel(f)} line {i} still has the template's {MARKER} marker: the example there is a placeholder. "
                                                "Replace it with the film, then delete that line"})
                    break
    for n, msg in brief_blanks(project):
        findings.append({"what": "brief", "file": "BRIEF.md", "line": n, "message": msg})
    return {"pages": [rel(p) for p in pages], "findings": findings, "skipped": None}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="templatecheck.py", usage="python3 tools/templatecheck.py <project> [--film <video>] [--json f]")
    ap.add_argument("project"); ap.add_argument("--film"); ap.add_argument("--json")
    a = ap.parse_args(argv)
    project = Path(a.project)
    if not (project / "BRIEF.md").is_file():
        print(f"templatecheck: {a.project} is not a project (no BRIEF.md)", file=sys.stderr)
        return 2
    r = scan(project, a.film)
    if a.json:
        rec = {"version": 1, "project": str(project.resolve()), "film": a.film, **r}
        try:
            Path(a.json).write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        except OSError as e:
            print(f"templatecheck: could not write {a.json} ({e.strerror or e})", file=sys.stderr)
    for f in r["findings"]:
        print(f["message"])
    return 1 if r["findings"] else 0


if __name__ == "__main__":
    sys.exit(main())
