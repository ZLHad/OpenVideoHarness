import json
from pathlib import Path
from jsonschema import Draft202012Validator
n = 0
for f in sorted(Path("tools/schemas/output").glob("*.schema.json")):
    Draft202012Validator.check_schema(json.loads(f.read_text(encoding="utf-8")))
    n += 1
print(n)
