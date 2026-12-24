"""bin/vh artifacts read <project> --json is tools/project_reader.py's read_project, on the showcase films and the review fixtures;
the view without --json names the film; a folder with no BRIEF.md is no project; a record of the wrong shape (a gate JSON whose
decisions is a number, in a copy of a fixture under <tmp>) is invalid, exit 2, no traceback. Prints how many films, or what differs."""
import json, shutil, subprocess, sys
from pathlib import Path
sh, root, t = sys.argv[1:4]
sys.path.insert(0, f"{root}/tools")
import project_reader   # noqa: E402

bad = []
films = [p for d in ("showcase", "tools/fixtures/review") for p in sorted(Path(root, d).iterdir()) if (p / "BRIEF.md").is_file()]


def vh(*a):
    return subprocess.run([sh, f"{root}/bin/vh", *a], capture_output=True, text=True, stdin=subprocess.DEVNULL)


for p in films:
    want = json.loads(json.dumps(project_reader.read_project(p), default=str))
    r = vh("artifacts", "read", str(p), "--json")
    try:
        got = json.loads(r.stdout)
    except ValueError:
        got = None
    if r.returncode or got != want:
        keys = sorted(k for k in set(want) | set(got or {}) if (got or {}).get(k) != want.get(k))
        bad.append(f"{p.name}: exit {r.returncode}, not read_project's record (differs in {keys[:8]}): {r.stderr[-200:]}")
    h = vh("artifacts", "read", str(p))
    if h.returncode or want["project"]["title"] not in h.stdout.split("\n")[0]:
        bad.append(f"{p.name}: the view without --json (exit {h.returncode}): {h.stdout[:200]!r}")
r = vh("artifacts", "read", f"{root}/tools", "--json")
if r.returncode != 2 or json.loads(r.stdout or "{}").get("error", {}).get("code") != "no_project":
    bad.append(f"a folder with no BRIEF.md: exit {r.returncode}, {r.stdout[:200]!r}")
odd = Path(t) / "odd"
shutil.copytree(Path(root, "tools/fixtures/review/demo"), odd)
(odd / "out/review/gate-7.json").write_text('{"summary": "x", "decisions": 5}', encoding="utf-8")
r = vh("artifacts", "read", str(odd), "--json")
if r.returncode != 2 or json.loads(r.stdout or "{}").get("error", {}).get("code") != "invalid" or "Traceback" in r.stderr:
    bad.append(f"a gate JSON whose decisions is a number: exit {r.returncode}, {r.stdout[:200]!r}, {r.stderr[-200:]!r}")
# the templates as they come: their examples are nobody's decisions and nobody's words; a line written in is read
new = Path(t) / "just-made"
new.mkdir()
for n in ("BRIEF.md", "DECISIONS.md", "REVIEW.md"):
    shutil.copy(Path(root, "templates", n), new / n)
d = project_reader.read_project(new)
if not all(x["blank"] for x in d["docs"]):
    bad.append(f"a template as it came is not blank: {[x['file'] for x in d['docs'] if not x['blank']]}")
if d["agent_decided"] or d["history"]:
    bad.append(f"the templates' examples read as decisions or words: {d['agent_decided'][:2]} {d['history'][:1]}")
for n, a, b in (("DECISIONS.md", "- {YYYY-MM-DD} engine · {HyperFrames} — 理由：{…}", "- {YYYY-MM-DD} engine · canvas-film — 理由：长片"), ("REVIEW.md", '- 原话："……"', '- 原话："就用 A……"')):
    f = new / n
    f.write_text(f.read_text(encoding="utf-8").replace(a, b, 1), encoding="utf-8")
d = project_reader.read_project(new)
if [x["file"] for x in d["docs"] if x["blank"]] != ["BRIEF.md"]:
    bad.append(f"a document written in still reads as blank: {[(x['file'], x['blank']) for x in d['docs']]}")
if [("canvas-film" in x["what"], x["why"]) for x in d["agent_decided"]] != [(True, "长片")] or [q["text"] for h in d["history"] for q in h["quotes"]] != ["就用 A……"]:
    bad.append(f"what was written into the templates is not read: {d['agent_decided']} {d['history']}")
print("\n".join(bad) if bad else f"{len(films)} films")
sys.exit(1 if bad else 0)
