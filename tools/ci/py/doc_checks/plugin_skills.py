import json, filecmp, os, glob
bad = []
skills = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob("skills/*/SKILL.md"))
plug = sorted(os.path.basename(os.path.dirname(p)) for p in glob.glob("plugins/open-video-harness/skills/*/SKILL.md"))
if skills != plug: bad.append(f"the plugin's skills {plug} are not skills/'s {skills}: bin/vh sync-agents")
def tree(d): return sorted(os.path.relpath(os.path.join(r, f), d) for r, _, fs in os.walk(d) for f in fs)
for n in set(skills) & set(plug):   # whole folders: a skill with files beside its SKILL.md ships whole
    a_, b_ = f"skills/{n}", f"plugins/open-video-harness/skills/{n}"
    if tree(a_) != tree(b_) or any(not filecmp.cmp(os.path.join(a_, f), os.path.join(b_, f), shallow=False) for f in tree(a_)):
        bad.append(f"plugins/open-video-harness/skills/{n}/ differs from skills/{n}/: bin/vh sync-agents")
cm, xm = json.load(open(".claude-plugin/marketplace.json")), json.load(open(".agents/plugins/marketplace.json"))
cp, xp = json.load(open("plugins/open-video-harness/.claude-plugin/plugin.json")), json.load(open("plugins/open-video-harness/.codex-plugin/plugin.json"))
names = {cm["plugins"][0]["name"], xm["plugins"][0]["name"], cp["name"], xp["name"]}
if names != {"open-video-harness"}: bad.append(f"plugin names: {names}")
if cm["plugins"][0]["source"] != "./plugins/open-video-harness" or xm["plugins"][0]["source"] != {"source": "local", "path": "./plugins/open-video-harness"}:
    bad.append("a marketplace does not point at ./plugins/open-video-harness")
import subprocess   # the version moves with the skills and only with them (tools/plugin_version.py, written by bin/vh sync-agents)
r = subprocess.run(["python3", "tools/plugin_version.py", "--check"], capture_output=True, text=True)
if r.returncode: bad.append(r.stdout.strip() or r.stderr.strip())
if "version" in cm["plugins"][0]: bad.append("the marketplace entry names a version: the manifests hold it")
if xp.get("skills") != "./skills/": bad.append("Codex's plugin.json does not name ./skills/")
print("\n".join(bad))
