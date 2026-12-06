import json, re, sys
pins = set(re.findall(r'^DEFAULT_VERSION = "([0-9][0-9.]*)"', open("tools/engine_cache.py", encoding="utf-8").read(), re.M))
swatch = json.load(open("styles/_swatch/package.json", encoding="utf-8"))["devDependencies"]["hyperframes"]
mods = json.load(open("tools/modules.json", encoding="utf-8"))["modules"]
table = next(m for m in mods if m["name"] == "hyperframes")["version"]["pin"]
if not pins == {swatch} == {table}:
    sys.exit(f"HyperFrames pins differ: tools/engine_cache.py {sorted(pins)}, styles/_swatch/package.json {swatch}, tools/modules.json {table}")
reg = next(m for m in mods if m["name"] == "hyperframes-registry")["probe"]["url"]
if f"/v{table}/registry/" not in reg:
    sys.exit(f"tools/modules.json: hyperframes-registry probes {reg}, not the registry of the pinned v{table}")
