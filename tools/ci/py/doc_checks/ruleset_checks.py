import json, re, sys
wf = open(".github/workflows/ci.yml", encoding="utf-8").read()
jobs, cur = {}, None
for line in wf[wf.index("\njobs:\n") + 7:].splitlines():
    m = re.match(r"^  ([A-Za-z0-9_-]+):\s*(#.*)?$", line)
    if m:
        cur = jobs.setdefault(m.group(1), {}); continue
    m = re.match(r"^    (name|if):\s*(.*?)\s*(#.*)?$", line)
    if m and cur is not None:
        cur[m.group(1)] = re.sub(r"^\$\{\{\s*(.*?)\s*\}\}$", r"\1", m.group(2))
names = {j.get("name"): j for j in jobs.values()}
rules = json.load(open(".github/rulesets/main.json", encoding="utf-8"))["rules"]
ctx = [c["context"] for r in rules if r["type"] == "required_status_checks" for c in r["parameters"]["required_status_checks"]]
bad = [f"the ruleset requires {c!r}, and no job in ci.yml is named so" for c in ctx if c not in names]
mac = names.get("checks (macos-latest)")
if mac is not None and mac.get("if") != "always()":
    bad.append(f"checks (macos-latest) runs with if: {mac.get('if')!r}, not always()")
print("; ".join(bad) or f"the ruleset's {len(ctx)} required checks are jobs of ci.yml, and checks (macos-latest) runs always()")
sys.exit(1 if bad or not ctx else 0)
