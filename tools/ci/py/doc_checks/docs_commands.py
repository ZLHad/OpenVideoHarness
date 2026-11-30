import json, re, subprocess, sys
src = open("bin/vh", encoding="utf-8").read()
block = src[src.index('case "${1:-help}" in'):]
block = block[:block.index("\nesac")]
cmds = {c for pat in re.findall(r"(?:^|;;)\s*([a-z0-9|-]+)\)", block, re.M) for c in pat.split("|") if c and not c.startswith("-")}
cmds.discard("help")
table = {c.get("name") for c in json.load(open("tools/commands.json", encoding="utf-8")).get("commands", [])}
bad = []
if table != cmds:
    bad.append(f"tools/commands.json vs bin/vh dispatch: not in the table {sorted(cmds - table)}, not dispatched {sorted(table - cmds)}")
line = re.search(r"命令行：(.+)", open("CLAUDE.md", encoding="utf-8").read()).group(1)
want = subprocess.run([sys.executable, "tools/commands.py", "claude-line"], capture_output=True, text=True).stdout.strip()
if line != want:
    bad.append(f"CLAUDE.md's 命令行 line is not tools/commands.json's (bin/vh sync-agents writes it): {line!r} vs {want!r}")
docs = subprocess.run(["git", "ls-files", "*.md"], capture_output=True, text=True).stdout.split()
for d in docs:   # commands written as code: inside `backticks` or a fenced block (prose like "bin/vh · QA tools" is a label)
    if d.startswith(("references/", "changes/")) or d == "CHANGELOG.md":   # what changed, in the words of its day
        continue
    # The proposals describe the v0.10.0 desk interface.
    historical = {"desk"} if d in {"docs/proposals/01-client-and-workflow.md", "docs/proposals/02-studio-client.md", "docs/proposals/README.md"} else set()
    fence = False
    for n, line in enumerate(open(d, encoding="utf-8"), 1):
        if line.lstrip().startswith("```"):
            fence = not fence; continue
        for code in [line] if fence else re.findall(r"`([^`]*)`", line):
            for c in re.findall(r"bin/vh ([a-z][a-z0-9-]*)", code):
                if c not in cmds and c not in (historical | {"help"}):
                    bad.append(f"{d}:{n}: bin/vh {c} is not a command")
print("\n".join(bad))
sys.exit(1 if bad else 0)
