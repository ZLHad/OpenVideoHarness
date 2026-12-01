"""bin/vh settings keys, keys save and keys clear, on a password store of this check's own: on macOS a keychain file in a scratch
folder (HOME there too, so no keychain search list of the person's is touched), named on every call (OVH_KEYCHAIN); on Linux a
stand-in secret-tool (OVH_SECRET_TOOL) that keeps its secrets in a file and notes its arguments; under a service name of its
own (OVH_KEYSTORE_SERVICE). Each record is what tools/keys.py's functions and tools/modules.json give. With no store
(OVH_KEYSTORE=none) save is refused (missing_tool) and clear has nothing to take out; saved, a key's source is studio and saved
is true, and bin/vh doctor --json's key_source says studio too; set in the environment as well, its source is env; taken out,
both are gone; a line that is no key, nothing on standard input, a name it does not know and a key on the command line are
refused; in a terminal the key is read without being shown. tools/keys.py itself: saved, found, the environment first, taken
out; and, as on Linux, its words for a way with no key. The made-up keys never appear on stdout or stderr, nor among the
stand-in's arguments. Prints how many runs, or what differs."""
import json, os, pty, select, shutil, subprocess, sys, tempfile, time
from pathlib import Path
sh, root = sys.argv[1:3]
sys.path.insert(0, f"{root}/tools")
import keys as K, schemalite   # noqa: E402

t = Path(tempfile.mkdtemp(prefix="vh-keys.")).resolve()
(t / "home").mkdir()
STORE = ("OVH_KEYSTORE", "OVH_KEYCHAIN", "OVH_KEYSTORE_SERVICE", "OVH_SECRET_TOOL")
mine = {k: v for k, v in os.environ.items() if k not in K.KEY_NAMES and k not in STORE}   # (no key of this machine's reaches anything here,
os.environ.clear()                                                                       # and the store is this check's own)
os.environ.update(mine)
os.environ.update(HOME=str(t / "home"), XDG_CONFIG_HOME=str(t / "config"), OVH_KEYSTORE_SERVICE="ovh-check-" + os.urandom(4).hex())
MAC = sys.platform == "darwin"
kc, args_log = t / "keys" / "check.keychain-db", t / "store-args.log"   # (the store program's arguments, every call)
if MAC:
    real = shutil.which("security") or "/usr/bin/security"
    kc.parent.mkdir()
    for a in (["create-keychain", "-p", "made-up", str(kc)], ["set-keychain-settings", str(kc)]):   # (no lock after a while)
        subprocess.run([real, *a], check=True, capture_output=True, timeout=30)
    os.environ["OVH_KEYCHAIN"] = str(kc)
    (t / "bin").mkdir()   # security, noting its arguments before it runs: tools/keys.py finds it on the PATH
    (t / "bin" / "security").write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{args_log}"\nexec "{real}" "$@"\n')
    (t / "bin" / "security").chmod(0o755)
    os.environ["PATH"] = str(t / "bin") + os.pathsep + os.environ.get("PATH", "")
else:
    kept = t / "secrets.json"
    (t / "secret-tool").write_text(f"""#!{sys.executable}
import json, os, sys
a = sys.argv[1:]
with open({str(args_log)!r}, "a") as f:
    f.write(json.dumps(a) + "\\n")
d = json.loads(open({str(kept)!r}).read()) if os.path.exists({str(kept)!r}) else {{}}
k = "/".join(a[a.index(w) + 1] for w in ("service", "key"))
if a[0] == "lookup":
    if k not in d:
        sys.exit(1)
    print(d[k])
    sys.exit(0)
if a[0] == "store":
    d[k] = sys.stdin.read()
if a[0] == "clear":
    d.pop(k, None)
open({str(kept)!r}, "w").write(json.dumps(d))
""")
    (t / "secret-tool").chmod(0o755)
    os.environ["OVH_SECRET_TOOL"] = str(t / "secret-tool")
os.chdir(t)
E = dict(os.environ)
FAKE = "ovhCheckKey" + os.urandom(6).hex()   # made up: never a real key
SCH = schemalite.load(f"{root}/tools/schemas/output/settings-keys.schema.json")
said, bad, n = [], [], 0   # said: everything the runs printed, held against the made-up keys at the end


def restore():
    """os.environ as the runs have it (E), after a key set in it for tools/keys.py's own checks."""
    os.environ.clear()
    os.environ.update(E)


def vh(*a, env=None, line=None):
    global n
    n += 1
    kw = {"input": line} if line is not None else {"stdin": subprocess.DEVNULL}
    r = subprocess.run([sh, f"{root}/bin/vh", *a], capture_output=True, text=True, env=env or E, timeout=180, **kw)
    said.append(r.stdout + r.stderr)
    return r


def want():
    """The keys record from tools/keys.py's functions (the store asked afresh) and tools/modules.json."""
    K.forget()
    table = json.loads(Path(root, "tools", "modules.json").read_text(encoding="utf-8"))["modules"]
    return {"version": 1, "tool": "bin/vh settings keys", "store": K.store_kind(),
            "keys": [{"name": x, "source": K.source(x), "saved": bool(K.stored(x))} for x in K.KEY_NAMES],
            "services": [{"module": m["name"], "keys": m["needs"]["keys"], "cost": m.get("cost"), "key_url": m.get("key_url"), "probe": bool(m.get("probe"))}
                         for m in table if m.get("kind") == "service" and (m.get("needs") or {}).get("keys")]}


def record(r, what, rc=0):
    """The one record a run prints on stdout, held to settings-keys.schema.json: → it, or None (said)."""
    try:
        d = json.loads(r.stdout)
    except ValueError:
        bad.append(f"{what}: exit {r.returncode}, stdout is not one JSON record: {r.stdout[:200]!r} {r.stderr[-200:]!r}")
        return None
    if r.returncode != rc:
        bad.append(f"{what}: exit {r.returncode}: {r.stderr[-200:]!r}")
    bad.extend(f"{what}: {x}" for x in schemalite.problems(SCH, d)[:3])
    return d


def same(what, d):
    if d is not None and d != want():
        bad.append(f"{what}: not what tools/keys.py says: {d} / {want()}")


def one(d, name="GEMINI_API_KEY"):
    return next((k for k in (d or {}).get("keys", []) if k["name"] == name), None)


def refused(r, what, rc, code, says=""):
    try:
        d = json.loads(r.stdout)
    except ValueError:
        d = {}
    if r.returncode != rc or (d.get("error") or {}).get("code") != code or "Traceback" in r.stderr or says not in r.stderr or not r.stderr.strip():
        bad.append(f"{what}: exit {r.returncode}, {r.stdout[:160]!r}, {r.stderr[-160:]!r} (not {rc} {code})")


def typed(name, key):
    """keys save in a terminal of its own, the key typed once the prompt is up: → (exit status, what the terminal showed)."""
    pid, fd = pty.fork()
    if pid == 0:
        try:
            os.execvpe(sh, [sh, f"{root}/bin/vh", "settings", "keys", "save", name], E)
        finally:
            os._exit(127)
    seen, sent, end = b"", False, time.time() + 60
    while time.time() < end:
        if select.select([fd], [], [], 0.2)[0]:
            try:
                b = os.read(fd, 4096)
            except OSError:   # (the terminal is gone with the command)
                b = b""
            if not b:
                break
            seen += b
        if not sent and b"not shown" in seen:
            time.sleep(0.2)
            os.write(fd, key.encode() + b"\n")
            sent = True
    else:
        os.kill(pid, 9)
    rc = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
    os.close(fd)
    said.append(seen.decode("utf-8", "replace"))
    return rc, seen.decode("utf-8", "replace")


try:
    # no store: save refused before anything is read, clear has nothing to do
    none = dict(E, OVH_KEYSTORE="none")
    d = record(vh("settings", "keys", "--json", env=none), "keys --json with no store")
    if d and (d["store"] != "none" or any(k["source"] or k["saved"] for k in d["keys"])):
        bad.append(f"keys --json with no store: {d['store']} {d['keys']}")
    refused(vh("settings", "keys", "save", "GEMINI_API_KEY", "--json", env=none, line=FAKE + "\n"), "save with no store", 1, "missing_tool")
    d = record(vh("settings", "keys", "clear", "GEMINI_API_KEY", "--json", env=none), "clear with no store")
    if d and d["store"] != "none":
        bad.append(f"clear with no store: {d['store']}")
    # the store of this check's own: nothing, saved, found by bin/vh doctor, the environment first, taken out
    d = record(vh("settings", "keys", "--json"), "keys --json")
    same("keys --json", d)
    if d and (d["store"] not in ("keychain", "secret-service") or one(d) != {"name": "GEMINI_API_KEY", "source": None, "saved": False}):
        bad.append(f"keys --json on the check's store: {d['store']} {one(d)}")
    r = vh("settings", "keys", "save", "GEMINI_API_KEY", "--json", line=FAKE + "\n")
    d = record(r, "keys save --json")
    same("keys save --json", d)
    if d and (one(d) != {"name": "GEMINI_API_KEY", "source": "studio", "saved": True} or "✓ GEMINI_API_KEY saved" not in r.stderr):
        bad.append(f"keys save --json: {one(d)}, {r.stderr[-200:]!r}")
    h = vh("settings", "keys").stdout
    if not all(x in h for x in K.KEY_NAMES) or "saved" not in next((x for x in h.splitlines() if "GEMINI_API_KEY" in x), ""):
        bad.append(f"keys without --json: {h[:300]!r}")
    doc = vh("doctor", "--json")
    g = next((m for m in json.loads(doc.stdout or "{}").get("modules", []) if m.get("name") == "gemini"), {})
    if g.get("keys") != {"GEMINI_API_KEY": True} or g.get("key_source") != {"GEMINI_API_KEY": "studio"}:
        bad.append(f"doctor --json with the key saved: exit {doc.returncode}, {g.get('keys')} {g.get('key_source')}")
    os.environ["GEMINI_API_KEY"] = "fromTheEnvironment1"
    try:
        d = record(vh("settings", "keys", "--json", env=dict(E, GEMINI_API_KEY="fromTheEnvironment1")), "keys --json, set in the environment too")
        same("keys --json, set in the environment too", d)
        if d and one(d) != {"name": "GEMINI_API_KEY", "source": "env", "saved": True}:
            bad.append(f"keys --json, set in the environment too: {one(d)}")
    finally:
        restore()
    # what is refused, and the saved key stays as it was
    refused(vh("settings", "keys", "save", "GEMINI_API_KEY", "--json", line="has a space in it\n"), "save a line that is no key", 2, "invalid")
    refused(vh("settings", "keys", "save", "GEMINI_API_KEY", "--json"), "save with nothing on standard input", 2, "invalid")
    refused(vh("settings", "keys", "save", "NOPE_API_KEY", "--json", line=FAKE + "\n"), "save a name it does not know", 2, "usage")
    refused(vh("settings", "keys", "save", "GEMINI_API_KEY", FAKE + "Arg", "--json"), "save with the key on the command line", 2, "usage", "standard input")
    refused(vh("settings", "keys", "drop", "GEMINI_API_KEY", "--json"), "keys with a word it does not know", 2, "usage")
    K.forget()
    if K.stored("GEMINI_API_KEY") != FAKE:
        bad.append("a refused save changed the saved key")
    # in a terminal: the prompt, the key not shown
    rc, shown = typed("MINIMAX_API_KEY", FAKE + "Tty")
    K.forget()
    if rc or "not shown" not in shown or "✓ MINIMAX_API_KEY saved" not in shown or K.stored("MINIMAX_API_KEY") != FAKE + "Tty":
        bad.append(f"keys save in a terminal: exit {rc}, {shown[-200:]!r}")
    for x in ("GEMINI_API_KEY", "MINIMAX_API_KEY"):
        r = vh("settings", "keys", "clear", x, "--json")
        d = record(r, f"keys clear {x} --json")
        same(f"keys clear {x} --json", d)
        if d and (one(d, x) != {"name": x, "source": None, "saved": False} or f"✓ {x} taken out" not in r.stderr):
            bad.append(f"keys clear {x} --json: {one(d, x)}, {r.stderr[-200:]!r}")
    r = vh("settings", "keys", "clear", "GEMINI_API_KEY")
    if r.returncode or not r.stdout.startswith("✓ nothing saved for GEMINI_API_KEY"):
        bad.append(f"keys clear with nothing saved: exit {r.returncode}, {r.stdout[:200]!r}")
    # tools/keys.py itself: saved, found, the environment first, taken out; what is no key, or no key's name, refused
    name, mine = "ELEVENLABS_API_KEY", FAKE + "Module"
    K.save(name, mine)
    got = [K.stored(name) == mine, K.get(name) == mine, K.source(name)]
    os.environ[name] = "fromTheEnvironment2"
    got += [K.get(name) == "fromTheEnvironment2", K.source(name)]
    restore()
    K.clear(name)
    got += [K.get(name), K.source(name)]
    for x, v in ((name, "has a space"), (name, "-looksLikeAnOption"), (name, "short"), ("HOME", mine)):
        try:
            K.save(x, v)
            got.append(f"took {x}")
        except ValueError:
            pass
    if got != [True, True, "studio", True, "env", None, None]:
        bad.append(f"tools/keys.py on the check's store: {got}")
    # the words for a way with no key, where there is none (Linux)
    real = K.machine
    K.machine = lambda: ("linux", "x86_64")
    try:
        v, w = K.local_way("voice"), K.local_way("timing", "--align whisper")
    finally:
        K.machine = real
    if v[0] is not None or w[0] is not None or not v[1].startswith("this computer has no voice of its own that needs no key") \
            or not w[1].startswith("this computer has no way of its own to time the words"):
        bad.append(f"local_way on Linux: {v} / {w}")
    # the made-up keys, never shown, nor (Linux) an argument of the store's program
    if any(FAKE in x for x in said):
        bad.append("a made-up key was printed")
    if not args_log.exists() or FAKE in args_log.read_text():
        bad.append(f"a made-up key was an argument of {'security' if MAC else 'secret-tool'}, or it was never run")
finally:
    if MAC:
        subprocess.run(["security", "delete-keychain", str(kc)], capture_output=True, timeout=30)
    shutil.rmtree(t, ignore_errors=True)
print("\n".join(bad) if bad else f"{n} runs and a terminal, on {'a keychain' if MAC else 'a stand-in secret-tool'} of its own")
sys.exit(1 if bad else 0)
