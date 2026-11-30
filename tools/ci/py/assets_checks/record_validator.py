import json, sys
from pathlib import Path
sys.path.insert(0, "tools")
from assets import ledger
F = Path("tools/assets/fixtures/records")
load = lambda p: json.loads(p.read_text(encoding="utf-8"))   # noqa: E731
bad = [f"{p.name}: {ledger.validate(load(p))}" for p in sorted((F / "valid").glob("*.json")) if ledger.validate(load(p))]
bad += [f"invalid/{p.name} passes" for p in sorted((F / "invalid").glob("*.json")) if not ledger.validate(load(p))]
d = load(Path("tools/assets/fixtures/project/assets/ledger.json"))
bad += [f"the fixture ledger's {r.get('id')}: {ledger.validate(r)}" for r in d["assets"] if ledger.validate(r)]
bad += [] if len(list((F / "invalid").glob("*.json"))) >= 15 else ["fewer than 15 invalid records"]
print("\n".join(bad)); sys.exit(1 if bad else 0)
