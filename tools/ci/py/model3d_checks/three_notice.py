import hashlib, pathlib, re, sys
d = pathlib.Path("engines/canvas-film/three")
rows = re.findall(r"^\| `([^`]+)` \| `[^`]+` \| `([0-9a-f]{64})` \|$", (d / "NOTICE.md").read_text(encoding="utf-8"), re.M)
have = sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file() and p.parts[len(d.parts)] in ("build", "addons"))
bad = [f for f, h in rows if hashlib.sha256((d / f).read_bytes()).hexdigest() != h] if rows else ["no rows"]
bad += [f"{f}: not in NOTICE.md" for f in have if f not in dict(rows)]
sys.exit(" ".join(bad) if bad else 0)
