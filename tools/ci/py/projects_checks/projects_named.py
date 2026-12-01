"""bin/vh projects <project>… --json: a row each, the one tools/projects.py's row(path, its folder's name, status, False) makes, on
the showcase films and the review fixtures, in the record's own shape (roots [], nothing looked in); the order given, the same
folder once, a file inside a project names it; --assign writes the id of a film named; a name that is no project fails (no_project),
and so does naming projects with --root (usage). The now line counts minutes: a pair that differs is read once more. Prints how
many films, or what differs."""
import json, os, shutil, subprocess, sys
from pathlib import Path
sh, root, t = sys.argv[1:4]
sys.path.insert(0, f"{root}/tools")
import projects, status   # noqa: E402

bad = []
films = [p.resolve() for d in ("showcase", "tools/fixtures/review") for p in sorted(Path(root, d).iterdir()) if (p / "BRIEF.md").is_file()]
KEYS = {"version", "tool", "roots", "count", "truncated", "seconds", "assigned", "projects"}   # the listing's record


def vh(*a):
    return subprocess.run([sh, f"{root}/bin/vh", *a], capture_output=True, text=True, stdin=subprocess.DEVNULL)


for p in films:
    for _ in range(2):
        r = vh("projects", str(p), "--json")
        d = json.loads(r.stdout) if r.returncode == 0 else {}
        want = json.loads(json.dumps(projects.row(p, p.name, status, False), default=str))
        if d.get("projects") == [want]:
            break
    else:
        got = (d.get("projects") or [{}])[0]
        bad.append(f"{p.name}: exit {r.returncode}, the row is not row()'s: differs in {sorted(k for k in set(want) | set(got) if got.get(k) != want.get(k))[:8]}")
        continue
    if set(d) != KEYS or d["roots"] != [] or d["count"] != 1 or d["truncated"] is not False or d["assigned"] != [] or d["tool"] != "bin/vh projects":
        bad.append(f"{p.name}: not the listing's record: {sorted(d)}, roots {d.get('roots')}, count {d.get('count')}")
a, b = films[0], films[-1]
d = json.loads(vh("projects", str(b), str(a / "BRIEF.md"), str(b), "--json").stdout or "{}")
if [x["path"] for x in d.get("projects", [])] != [str(b), str(a)] or d.get("count") != 2:
    bad.append(f"two films, one named twice and one by a file in it: {[x['name'] for x in d.get('projects', [])]}")
h = vh("projects", str(a))
if h.returncode or a.name not in h.stdout or "1 project · named" not in h.stdout:
    bad.append(f"the view without --json (exit {h.returncode}): {h.stdout[:200]!r}")
c = Path(t) / "copy"
shutil.copytree(Path(root, "tools/fixtures/review/en"), c)
d = json.loads(vh("projects", str(c), "--assign", "--json").stdout or "{}")
try:
    kept = json.load(open(c / ".ovh" / "project.json", encoding="utf-8"))["id"]
except (OSError, ValueError, KeyError):
    kept = None
row = (d.get("projects") or [{}])[0]
if not kept or row.get("id") != kept or d.get("assigned") != [os.path.realpath(c)]:
    bad.append(f"--assign on a film named: id {row.get('id')!r}, kept {kept!r}, assigned {d.get('assigned')}")
os.makedirs(f"{t}/plain")
for args, code in (([f"{t}/none"], "no_project"), ([f"{t}/plain"], "no_project"), ([str(a), "--root", str(t)], "usage")):
    r = vh("projects", *args, "--json")
    if r.returncode != 2 or json.loads(r.stdout or "{}").get("error", {}).get("code") != code:
        bad.append(f"projects {' '.join(args)}: exit {r.returncode}, {r.stdout[:160]!r} (want 2, {code})")
print("\n".join(bad) if bad else f"{len(films)} films")
sys.exit(1 if bad else 0)
