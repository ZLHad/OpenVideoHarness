import json, sys
from pathlib import Path
from jsonschema import Draft202012Validator
S = json.loads(Path("tools/assets/asset.schema.json").read_text(encoding="utf-8"))
Draft202012Validator.check_schema(S)
v, F = Draft202012Validator(S), Path("tools/assets/fixtures/records")
load = lambda p: json.loads(p.read_text(encoding="utf-8"))   # noqa: E731
bad = [f"{p.name}: {[e.message for e in v.iter_errors(load(p))]}" for p in sorted((F / "valid").glob("*.json")) if not v.is_valid(load(p))]
bad += [f"invalid/{p.name} is valid to JSON Schema" for p in sorted((F / "invalid").glob("*.json")) if v.is_valid(load(p))]
L = v.evolve(schema=S["$defs"]["ledger"])
d = load(Path("tools/assets/fixtures/project/assets/ledger.json"))
bad += [f"the fixture ledger: {e.message}" for e in L.iter_errors(d)]
bad += [] if not L.is_valid(dict(d, assets=d["assets"] + [{"v": 1}])) else ["a ledger with a bad record is valid"]
print("\n".join(bad)); sys.exit(1 if bad else 0)
