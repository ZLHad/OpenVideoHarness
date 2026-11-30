import json, sys
from pathlib import Path
sys.path.insert(0, "tools")
import schemalite
SC = Path("tools/schemas")
load = lambda p: json.loads(p.read_text(encoding="utf-8"))   # noqa: E731
names = sorted(p.name[:-len(".schema.json")] for p in SC.glob("*.schema.json"))
bad, n = [], 0
for name in names:
    s = load(SC / f"{name}.schema.json")
    bad += [f"{name}: keywords tools/schemalite.py does not read: {sorted(schemalite.keywords(s))}"] if schemalite.keywords(s) else []
    fx = sorted((SC / "fixtures").glob(f"{name}.*.json"))
    if {p.name.split(".")[1].split("-")[0] for p in fx} != {"good", "bad"}:
        bad.append(f"{name}: it needs good and bad fixtures")
    for p in fx:
        n += 1
        if bool(schemalite.problems(s, load(p))) == p.name.split(".")[1].startswith("good"):
            bad.append(f"{p.name}: {schemalite.problems(s, load(p)) or 'it fits'}")
left = sorted({p.name.split(".")[0] for p in (SC / "fixtures").glob("*.json")} - set(names))
bad += [f"fixtures for no schema: {left}"] if left else []
print("\n".join(bad) or f"{len(names)} schemas, {n} fixtures"); sys.exit(1 if bad else 0)
