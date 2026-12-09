import itertools, json, sys
from pathlib import Path
sys.path.insert(0, "tools")
import schemalite
from jsonschema import Draft202012Validator
SC = Path("tools/schemas")
load = lambda p: json.loads(p.read_text(encoding="utf-8"))   # noqa: E731
bad, n = [], 0
for f in sorted(SC.glob("*.schema.json")):
    s = load(f)
    Draft202012Validator.check_schema(s)
    for p in sorted((SC / "fixtures").glob(f"{f.name[:-len('.schema.json')]}.*.json")):
        n += 1
        real, lite = Draft202012Validator(s).is_valid(load(p)), not schemalite.problems(s, load(p))
        if real != lite:
            bad.append(f"{p.name}: jsonschema says {real}, tools/schemalite.py {lite}")
# each keyword it reads, on values of every kind: where a small validator and the real one part ways (1.0 as an integer, a
# true as a number, a required on what is no object)
VALUES = [None, True, False, 0, 1, 1.0, 1.5, "", "a", [], [1], [True], ["a"], {}, {"a": 1}, {"a": "x"}, {"b": [1.0]}, {"b": {"b": {}}}]
SCHEMAS = [{"type": t} for t in ("null", "boolean", "integer", "number", "string", "array", "object")] + [
    {"type": ["string", "null"]}, {"minLength": 1}, {"required": ["a"]}, {"properties": {"a": {"type": "string"}}}, {"items": {"type": "integer"}}, {"enum": [1]}, {"enum": [True]},
    {"enum": [None, "a", [1], {"a": 1}]}, {"anyOf": [{"type": "string"}, {"required": ["a"]}]}, {"anyOf": [{"type": "integer"}, {"enum": ["a"]}], "type": ["integer", "string"]},
    {"$ref": "#/$defs/s", "$defs": {"s": {"type": "array", "items": {"$ref": "#/$defs/t"}}, "t": {"type": "number"}}},
    {"type": "object", "properties": {"b": {"$ref": "#"}}}, {"$ref": "#/$defs/s", "required": ["a"], "$defs": {"s": {"type": "object"}}}, True, False]
for s, x in itertools.product(SCHEMAS, VALUES):
    n += 1
    real, lite = Draft202012Validator(s).is_valid(x), not schemalite.problems(s, x)
    if real != lite:
        bad.append(f"{json.dumps(s)} on {json.dumps(x)}: jsonschema says {real}, tools/schemalite.py {lite}")
print("\n".join(bad[:12]) or n); sys.exit(1 if bad else 0)
