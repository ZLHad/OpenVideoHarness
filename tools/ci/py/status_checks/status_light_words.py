"""bin/vh status <project> --light --json is tools/status.py's collect(project, light=True), on the showcase films and the review
fixtures (assets, cast and research null); status --words --json is tools/standing.py's WORDS, and without --json a line a key.
The now line counts minutes from the clock: a pair that differs is read once more, for a minute that turned between the two reads.
Prints how many films, or what differs."""
import json, subprocess, sys
from pathlib import Path
sh, root = sys.argv[1:3]
sys.path.insert(0, f"{root}/tools")
import standing, status   # noqa: E402

bad = []
films = [p.resolve() for d in ("showcase", "tools/fixtures/review") for p in sorted(Path(root, d).iterdir()) if (p / "BRIEF.md").is_file()]


def vh(*a):
    return subprocess.run([sh, f"{root}/bin/vh", *a], capture_output=True, text=True, stdin=subprocess.DEVNULL)


for p in films:
    for _ in range(2):
        r = vh("status", str(p), "--light", "--json")
        want = json.loads(json.dumps(status.collect(p, light=True), default=str))
        got = json.loads(r.stdout) if r.returncode == 0 else None
        if got == want:
            break
    else:
        keys = sorted(k for k in set(want) | set(got or {}) if (got or {}).get(k) != want.get(k))
        bad.append(f"{p.name}: status --light --json (exit {r.returncode}) is not collect(light=True): differs in {keys[:8]}")
        continue
    if not (got["assets"] is None and got["cast"] is None and got["research"] is None):
        bad.append(f"{p.name}: --light keeps assets, cast or research")
    h = vh("status", str(p), "--light")
    if h.returncode or not h.stdout.startswith(want["project"]["title"]):
        bad.append(f"{p.name}: status --light without --json (exit {h.returncode}): {h.stdout[:160]!r}")
r = vh("status", "--words", "--json")
want = {"version": 1, "tool": "bin/vh status", "words": json.loads(json.dumps(standing.WORDS, default=str))}
if r.returncode or json.loads(r.stdout or "{}") != want:
    bad.append(f"status --words --json (exit {r.returncode}) is not standing.WORDS: {r.stdout[:200]!r}")
h = vh("status", "--words").stdout.splitlines()
if [x.split("\t")[0] for x in h] != list(standing.WORDS) or any(x.split("\t")[1:] != list(v) for x, v in zip(h, standing.WORDS.values())):
    bad.append(f"status --words: not a line a key with its words: {h[:2]}")
print("\n".join(bad) if bad else f"{len(films)} films, {len(standing.WORDS)} words")
sys.exit(1 if bad else 0)
