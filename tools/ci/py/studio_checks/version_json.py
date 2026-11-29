import json, re, sys
d, root = json.loads(sys.argv[1]), sys.argv[2]
cff = re.search(r'^version:\s*"?([^"\s]+)', open(f"{root}/CITATION.cff", encoding="utf-8").read(), re.M).group(1)
sys.exit(0 if d["core"] == cff and d["format"] == json.load(open(f"{root}/tools/artifacts.json"))["version"]
         and d["commands"] == json.load(open(f"{root}/tools/commands.json"))["version"] else 1)
