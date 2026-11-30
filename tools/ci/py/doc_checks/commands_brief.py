import json, subprocess, sys
def run(*a):
    return subprocess.run([sys.executable, "tools/commands.py", "list", *a], capture_output=True, text=True).stdout
t = json.load(open("tools/commands.json", encoding="utf-8"))
names = sorted(c["name"] for c in t["commands"])
brief, one = run("--brief"), run("--stage", "1", "--brief")
rows = [l.split()[0] for l in brief.splitlines() if l.startswith("  ")]
bad = []
if sorted(rows) != names:
    bad.append("--brief does not list each command once")
if max(len(l) for l in brief.splitlines()) > 110:
    bad.append("a --brief line is longer than 110 columns")
want = sorted(c["name"] for c in t["commands"] if "1" in c["stages"])
if sorted(l.split()[0] for l in one.splitlines() if l.startswith("  ")) != want:
    bad.append("--stage 1 --brief is not stage 1's commands")
if run("--json") != run("--json", "--brief") or run("--stage", "1", "--json") != run("--stage", "1", "--brief", "--json"):
    bad.append("--brief changes --json")
if len(brief) * 3 > len(run()):
    bad.append("--brief is not much shorter than the list")
print("; ".join(bad) or f"{len(rows)} commands, each on one line, a third or less of the full list; --stage 1 --brief is that stage's; --json is the same with --brief")
sys.exit(1 if bad else 0)
