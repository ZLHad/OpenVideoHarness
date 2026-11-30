import json, os, re, subprocess, sys
sh, t = sys.argv[1:3]
vh = lambda *a, bin="bin/vh": subprocess.run([sh, bin, *a], capture_output=True, text=True)
names = [c["name"] for c in json.load(open("tools/commands.json", encoding="utf-8"))["commands"]]
bad = []
h = vh("-h")
miss = [n for n in names if not re.search(rf"^  {re.escape(n)}( |$)", h.stdout, re.M)]
if h.returncode or miss:
    bad.append(f"bin/vh -h (exit {h.returncode}) has no usage for {miss}")
listed = re.findall(r"^  ([a-z][a-z0-9-]*) ", vh("commands").stdout, re.M)
if sorted(listed) != sorted(names):
    bad.append(f"bin/vh commands lists {len(listed)} of the {len(names)} commands, or one twice")
j = json.loads(vh("commands", "--json").stdout)
if j.get("version") != 1 or [c["name"] for c in j["commands"]] != listed:
    bad.append("bin/vh commands --json is not the list's commands in its order")
keys = {"name", "summary", "when", "stages", "reads", "writes", "usage"}
if any(not keys <= set(c) for c in j["commands"]) or any(set(s) - {"id", "name", "note"} for s in j["stages"]):
    bad.append("bin/vh commands --json lacks a field or has an unknown one")
a, b = vh("commands", "--stage", "4", "--json").stdout, vh("commands", "--stage=时间", "--json").stdout
if a != b or json.loads(a).get("stage") != "4":
    bad.append("bin/vh commands: --stage 4 and --stage=时间 differ")
s3 = [c["name"] for c in json.loads(vh("commands", "--stage", "3", "--json").stdout)["commands"]]
if s3[:3] != ["recipes", "storyboard", "rhythm"] or "gate" not in s3:
    bad.append(f"bin/vh commands --stage 3: {s3}")
for args in (["--stage", "nope"], ["--stage"], ["--stage", "e"], ["--bogus"]):   # "e": Brief and Review, two stages
    r = vh("commands", *args)
    if r.returncode != 2 or r.stdout or not r.stderr:
        bad.append(f"bin/vh commands {' '.join(args)}: exit {r.returncode}, stdout {r.stdout[:40]!r}")
r = vh("comands")
if r.returncode != 2 or r.stdout or "did you mean commands" not in r.stderr:
    bad.append(f"bin/vh comands: exit {r.returncode}, {r.stderr[:80]!r}")
c = open("CLAUDE.md", encoding="utf-8").read()
open(f"{t}/CLAUDE.md", "w", encoding="utf-8").write(re.sub(r"命令行：.*", "命令行：doctor · setup", c, count=1))
want = subprocess.run([sys.executable, "tools/commands.py", "claude-line"], capture_output=True, text=True).stdout.strip()
stale = open(f"{t}/CLAUDE.md", encoding="utf-8").read()
k1 = vh("sync-agents", "--check", bin=f"{t}/bin/vh")   # out of date, said, nothing written
if k1.returncode != 1 or "CLAUDE.md's 命令行 line" not in k1.stdout or "AGENTS.md" not in k1.stdout \
        or open(f"{t}/CLAUDE.md", encoding="utf-8").read() != stale or os.path.exists(f"{t}/AGENTS.md"):
    bad.append(f"sync-agents --check on what is out of date (exit {k1.returncode}): {k1.stdout[-160:]!r}, or it wrote")
r = vh("sync-agents", bin=f"{t}/bin/vh")
got = open(f"{t}/CLAUDE.md", encoding="utf-8").read()
agents = open(f"{t}/AGENTS.md", encoding="utf-8").read() if r.returncode == 0 else "\n\n\n"
if r.returncode or got != c.replace(re.search(r"命令行：.*", c).group(0), "命令行：" + want) or agents.split("\n", 3)[3] != got:
    bad.append(f"sync-agents (exit {r.returncode}) did not write the 命令行 line from the table, or AGENTS.md from CLAUDE.md")
k2, k3 = vh("sync-agents", "--check", bin=f"{t}/bin/vh"), vh("sync-agents", "--bogus", bin=f"{t}/bin/vh")
if k2.returncode != 0 or k3.returncode != 2:
    bad.append(f"sync-agents --check once written: exit {k2.returncode} (0); an unknown option: exit {k3.returncode} (2)")
print("\n".join(bad))
sys.exit(1 if bad else 0)
