import json, re, sys
d, root, line = json.loads(sys.argv[1]), sys.argv[2], sys.argv[3]
cff = re.search(r'^version:\s*"?([^"\s]+)', open(f"{root}/CITATION.cff", encoding="utf-8").read(), re.M).group(1)
table = json.load(open(f"{root}/tools/commands.json"))
sys.exit(0 if d["core"] == cff and d["format"] == json.load(open(f"{root}/tools/artifacts.json"))["version"]
         and d["commands"] == table["version"] and d["interface"] == table["interface"] and isinstance(d["interface"], int)
         and line.endswith(f" · commands {table['version']} · interface {table['interface']}") else 1)
