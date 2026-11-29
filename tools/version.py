"""bin/vh version: which OpenVideoHarness this clone is, and which version of the project format and of the command table
it speaks. Stdlib only; reads, never writes.

usage: bin/vh version [--json]

  core      the release, from CITATION.cff's version line (each release sets it)
  commit    this clone's commit (git rev-parse --short HEAD), or null outside git
  format    the project format: tools/artifacts.json's version (docs/project-format.md says when it goes up)
  commands  tools/commands.json's version: the shape of bin/vh commands --json

A client such as Studio reads this once when it starts, and says plainly what to update when the Core it finds is older
than the one it needs. --json: {"version": 1, "tool": "version", "core", "commit", "format", "commands"}.
Exit: 0 · 2 usage.
"""
import json, re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import jsonerr   # noqa: E402


def _table_version(name):
    try:
        v = json.loads((ROOT / "tools" / name).read_text(encoding="utf-8")).get("version")
        return v if isinstance(v, int) else None
    except (OSError, ValueError, AttributeError):
        return None


def info():
    try:
        m = re.search(r'^version:\s*"?([^"\s]+)"?\s*$', (ROOT / "CITATION.cff").read_text(encoding="utf-8"), re.M)
    except OSError:
        m = None
    try:
        r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True, timeout=10)
        commit = r.stdout.strip() if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        commit = None
    return {"core": m.group(1) if m else None, "commit": commit or None,
            "format": _table_version("artifacts.json"), "commands": _table_version("commands.json")}


def main(argv):
    if "--json" in argv:
        jsonerr.force()
    if any(a not in ("--json",) for a in argv):
        return jsonerr.fail("usage", "usage: bin/vh version [--json]")
    d = info()
    if "--json" in argv:
        print(json.dumps(dict({"version": 1, "tool": "version"}, **d)))
    else:
        print(f"OpenVideoHarness {d['core'] or '?'}" + (f" ({d['commit']})" if d["commit"] else "")
              + f" · project format {d['format']} · commands {d['commands']}")
    return 0


if __name__ == "__main__":
    sys.exit(jsonerr.guard(lambda: main(sys.argv[1:])))
