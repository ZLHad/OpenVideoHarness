import json, os, re, shutil, subprocess, sys
t, sh = sys.argv[1], sys.argv[2]
home = os.path.join(t, "home"); os.makedirs(home)
env = dict(os.environ, HOME=home)
for k in ("UV_CACHE_DIR", "NPM_CONFIG_CACHE", "npm_config_cache", "HF_HOME", "XDG_CACHE_HOME", "HYPERFRAMES_FONT_CACHE_DIR"):
    env.pop(k, None)
def check(name, **more):
    r = subprocess.run([sys.executable, "tools/doctor.py", "--json"], capture_output=True, text=True, encoding="utf-8", env=dict(env, **more))
    return next(c for c in json.loads(r.stdout)["checks"] if c["name"] == name)
def install(which):
    subprocess.run([sh, "bin/vh", "install-skill", which], capture_output=True, text=True, env=env, check=True)
bad = []
c = check("skills")
if c["state"] != "unchecked" or "install-skill" not in c["note"]:
    bad.append(f"nothing installed: {c}")
install("claude"); c = check("skills")
if c["state"] != "ok" or "2 installed stubs" not in c["note"]:
    bad.append(f"a fresh install: {c}")
front = lambda text: text.split("\n---\n", 1)[0]
HL = re.compile(r"(?m)^Harness path \(set by install\.sh\): (.*)$")   # (compared resolved: bin/vh writes its logical pwd, a link in it kept)
here = lambda text: bool(HL.search(text)) and os.path.realpath(HL.search(text).group(1)) == os.path.realpath(os.getcwd())
point = lambda text, at: HL.sub(lambda m: "Harness path (set by install.sh): " + at, re.sub(r"(?m)^<!-- bin/vh install-skill wrote this stub;.*\n", "", text))
for name in ("open-video-harness", "open-video-harness-web"):
    got = open(os.path.join(home, ".claude/skills", name, "SKILL.md"), encoding="utf-8").read()
    repo = open(os.path.join("skills", name, "SKILL.md"), encoding="utf-8").read()
    if front(got) != front(repo) or f"<harness>/skills/{name}/SKILL.md" not in got or not here(got) or len(got.splitlines()) > 30:
        bad.append(f"the stub for {name}: {got[:300]!r}")
p = os.path.join(home, ".claude/skills/open-video-harness/SKILL.md")
with open(p, "a", encoding="utf-8") as f:
    f.write("\nan older line\n")
c = check("skills")
if c["state"] != "outdated" or "open-video-harness/SKILL.md is not the stub" not in c["note"] or "bin/vh install-skill claude " not in c["note"]:
    bad.append(f"an edited stub: {c}")
whole = re.sub(r"(?m)^(Harness path \(set by install\.sh\):).*$", lambda m: m.group(1) + " " + os.getcwd(), open("skills/open-video-harness/SKILL.md", encoding="utf-8").read())
open(p, "w", encoding="utf-8").write(whole); c = check("skills")   # what install-skill wrote before the stubs, or another installer
if c["state"] != "outdated" or "is a whole copy of skills/open-video-harness/SKILL.md" not in c["note"]:
    bad.append(f"a whole copy: {c}")
install("all"); os.remove(os.path.join(home, ".agents/skills/open-video-harness-web/SKILL.md")); c = check("skills")
if c["state"] != "outdated" or "~/.agents/skills has no open-video-harness-web" not in c["note"] or "bin/vh install-skill codex " not in c["note"]:
    bad.append(f"a skill the folder has not got: {c}")
p = os.path.join(home, ".claude/skills/open-video-harness/SKILL.md")   # a copy that is another clone's (there: bin/vh in it) is left alone
os.makedirs(os.path.join(t, "elsewhere", "bin")); open(os.path.join(t, "elsewhere", "bin", "vh"), "w").write("#!/bin/sh\n")
text = re.sub(r"(?m)^(Harness path \(set by install\.sh\):).*$", lambda m: m.group(1) + " " + os.path.join(t, "elsewhere"), open(p, encoding="utf-8").read())
open(p, "w", encoding="utf-8").write(text + "\ntheirs\n"); install("codex"); c = check("skills")
if c["state"] != "ok" or "left alone: 1 copy pointing at" not in c["note"]:
    bad.append(f"another clone's copy: {c}")
odd = os.path.normpath(os.path.join(t, "a&b #c"))   # a clone path the bash replacement must write as it is (normpath: bash's pwd has no // in it)
os.makedirs(os.path.join(odd, "bin")); os.makedirs(os.path.join(odd, "tools"))
shutil.copy("bin/vh", os.path.join(odd, "bin")); shutil.copy("tools/skill_stub.md", os.path.join(odd, "tools")); shutil.copytree("skills", os.path.join(odd, "skills"))
for f in ("tools/doctor.py", "tools/jsonerr.py", "tools/keys.py", "tools/platform_env.py"): shutil.copy(f, os.path.join(odd, "tools"))   # (install-skill writes what doctor.py --stub renders; doctor reads keys through keys.py)
oh = os.path.join(t, "oddhome")
subprocess.run([sh, os.path.join(odd, "bin/vh"), "install-skill", "codex"], capture_output=True, text=True, env=dict(env, HOME=oh), check=True)
got = open(os.path.join(oh, ".agents/skills/open-video-harness/SKILL.md"), encoding="utf-8").read()
if "Harness path (set by install.sh): " + odd + "\n" not in got:
    bad.append(f"a clone path with & and #: {got[:400]!r}")
# a CRLF checkout writes the same stub, frontmatter and all (awk's "---" and Python's would part on a \r otherwise)
crlf = os.path.normpath(os.path.join(t, "crlf"))
os.makedirs(os.path.join(crlf, "bin")); shutil.copy("bin/vh", os.path.join(crlf, "bin")); os.makedirs(os.path.join(crlf, "tools")); [shutil.copy(f, os.path.join(crlf, "tools")) for f in ("tools/doctor.py", "tools/jsonerr.py", "tools/keys.py", "tools/platform_env.py")]
for src in ["tools/skill_stub.md"] + [os.path.join("skills", n, "SKILL.md") for n in os.listdir("skills") if os.path.isfile(os.path.join("skills", n, "SKILL.md"))]:
    os.makedirs(os.path.dirname(os.path.join(crlf, src)), exist_ok=True)
    open(os.path.join(crlf, src), "wb").write(open(src, "rb").read().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
ch = os.path.join(t, "crlfhome")
subprocess.run([sh, os.path.join(crlf, "bin/vh"), "install-skill", "codex"], capture_output=True, text=True, env=dict(env, HOME=ch), check=True)
got = open(os.path.join(ch, ".agents/skills/open-video-harness/SKILL.md"), "rb").read()
real = open(os.path.join(home, ".agents/skills/open-video-harness/SKILL.md"), "rb").read()
if b"\r" in got or not got.startswith(b"---\nname: open-video-harness\n") or point(got.decode(), "x") != point(real.decode(), "x"):
    bad.append(f"a CRLF checkout's stub: {got[:200]!r}")
# a stub whose clone has gone (moved or removed) is outdated, not another clone's; install-skill from here takes it back
h9 = os.path.join(t, "h9")
def install9(which):
    return subprocess.run([sh, "bin/vh", "install-skill", which], capture_output=True, text=True, env=dict(env, HOME=h9))
install9("claude")
q = os.path.join(h9, ".claude/skills/open-video-harness/SKILL.md")
text = re.sub(r"(?m)^(Harness path \(set by install\.sh\):).*$", lambda m: m.group(1) + " " + os.path.join(t, "gone"), open(q, encoding="utf-8").read())
open(q, "w", encoding="utf-8").write(text)
c = check("skills", HOME=h9)
if c["state"] != "outdated" or "points at " + os.path.join(t, "gone") + ", where there is no clone now" not in c["note"]:
    bad.append(f"a stub whose clone has gone: {c}")
# a stub this clone wrote for a skill skills/ no longer has: doctor says so; install-skill removes it when it is alone in its
# folder and names this clone, and leaves another skill, another clone's stub and a folder with more in it
sk = os.path.join(h9, ".claude/skills")
stub = open(os.path.join(sk, "open-video-harness-web/SKILL.md"), encoding="utf-8").read()
for n, text, extra in (("ovh-old", stub, None), ("ovh-old2", stub, "notes.txt"), ("someone-else", "---\nname: someone-else\n---\n\nTheirs.\n", None),
                       ("other-old", point(stub, os.path.join(t, "elsewhere")), None)):
    os.makedirs(os.path.join(sk, n)); open(os.path.join(sk, n, "SKILL.md"), "w", encoding="utf-8").write(text)
    if extra:
        open(os.path.join(sk, n, extra), "w").write("mine\n")
c = check("skills", HOME=h9)
if c["state"] != "outdated" or "ovh-old/SKILL.md is this clone's, for a skill skills/ no longer has" not in c["note"] or "someone-else" in c["note"] or "other-old" in c["note"]:
    bad.append(f"stubs for a skill skills/ no longer has: {c}")
r = install9("claude")
left = sorted(os.listdir(sk))
c = check("skills", HOME=h9)
if left != ["open-video-harness", "open-video-harness-web", "other-old", "ovh-old2", "someone-else"] or "ovh-old2" not in r.stderr \
        or c["state"] != "outdated" or "ovh-old2" not in c["note"] or "where there is no clone" in c["note"]:
    bad.append(f"install-skill and the stubs it wrote for skills it no longer has: {left} {r.stderr[-300:]!r} {c}")
c = check("caches")
if c["state"] != "ok":
    bad.append(f"caches in a home that can be written: {c}")
if os.geteuid() != 0:   # root writes into a read-only folder all the same
    shut = os.path.join(t, "shut"); os.makedirs(shut); os.chmod(shut, 0o555)
    c = check("caches", UV_CACHE_DIR=os.path.join(shut, "uv"), HF_HOME=shut)
    os.chmod(shut, 0o755)
    if c["state"] != "incomplete" or "UV_CACHE_DIR=<folder>" not in c["note"] or "HF_HOME=<folder>" not in c["note"] or "NPM_CONFIG_CACHE" in c["note"]:
        bad.append(f"two caches that cannot be written: {c}")
    if any(n.startswith(".vh-doctor-") for d, _, names in os.walk(t) for n in names):
        bad.append("the write test left a file behind")
print("\n".join(bad))
sys.exit(1 if bad else 0)
