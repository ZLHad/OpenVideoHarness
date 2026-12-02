"""The API keys of the outside services (tools/modules.json's needs.keys), looked up one way by every command: the
environment first, as before, then the key the person saved in Studio's settings page, kept in this computer's own
password store (macOS: the Keychain; Linux: the Secret Service through secret-tool, when there is one; Windows:
Windows Credential Manager through advapi32). Stdlib only.

A key never goes into a file, a log, a URL, an event or the page, and never onto a command line (where the process list
shows it): it is written to the store through standard input. Only names in KEY_NAMES are read or written here.

A command that stops because a key is missing says one sentence, the same everywhere (missing()): which service and key,
where to set it (Studio's Settings → Services, or the environment), where to get one, and what works with none; stopping()
also puts it on the run's record with the code no_key (tools/jsonerr.py), which bin/vh status and Studio say while the
film waits on that key (tools/standing.py).

usage: python3 tools/keys.py has <NAME>       exit 0 when a command would find that key (environment or store), else 1
       python3 tools/keys.py where            each name: env, studio or -, and what kind of store this computer has
       python3 tools/keys.py settings …       bin/vh settings keys [--json], keys save <NAME> [--json] (the key on standard
                                              input) and keys clear <NAME> [--json]: cli(), through listing(), save() and
                                              clear(); bin/vh settings -h says the --json fields and the error codes
       (there is no command that prints a key)

"The environment first" is per name: MINIMAX_API_KEY set in the environment and MINIMAX_TOKEN_PLAN_KEY saved in Studio
are both found, and tts.py's MiniMax takes the Token Plan key first, wherever each came from.

A process asks the store once per name (what it found, nothing, or no answer within LOOKUP_S seconds, is remembered
until save or clear changes that name, or forget()): a store that is slow or locked costs a command a few seconds once,
never on every request of a long run.

Who can read a saved key: the item is made by /usr/bin/security with the Keychain's default access, so any program run
as this user (an agent in Studio's column included) reads it without a prompt, as it could read the person's shell
files. The Secret Service is the same once the person's login has unlocked it.

Tests: OVH_KEYCHAIN=<file> names a keychain of their own on every call (macOS), OVH_KEYSTORE_SERVICE a service name of
their own, OVH_SECRET_TOOL a stand-in for secret-tool (Linux); OVH_KEYSTORE=none turns the store off. tools/ci.sh sets
OVH_KEYSTORE=none for all its checks and passes it on where a check builds an environment of its own (acp.clean_env
keeps it too); a check that never set it still runs with a scratch HOME, whose search list has no keychain of the person's.
"""
import json, os, platform, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VALUE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:+/=-]{7,2047}")   # what a provider's API key looks like (JWT-style ones run past 600): no space, quote or newline
LOOKUP_S, WRITE_S = 3, 10   # seconds a store may take to answer a lookup, and a save or a clear
_CACHE, _FOUND = {}, {}   # the store's kind; name → the saved key or None, as this process last asked the store
_WINCRED = None           # lazily built on win32, or replaced by tests with an in-memory stand-in


class _WinCred:
    """Windows Credential Manager (advapi32.dll Generic Credentials, UTF-8 blob) using ctypes only."""
    CRED_TYPE_GENERIC = 1
    CRED_PERSIST_LOCAL_MACHINE = 2
    CRED_MAX_CREDENTIAL_BLOB_SIZE = 2560
    ERROR_NOT_FOUND = 1168

    def __init__(self):
        import ctypes
        from ctypes import wintypes

        class _FILETIME(ctypes.Structure):
            _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

        class _CREDENTIALW(ctypes.Structure):
            _fields_ = [
                ("Flags", wintypes.DWORD),
                ("Type", wintypes.DWORD),
                ("TargetName", wintypes.LPWSTR),
                ("Comment", wintypes.LPWSTR),
                ("LastWritten", _FILETIME),
                ("CredentialBlobSize", wintypes.DWORD),
                ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)),
                ("Persist", wintypes.DWORD),
                ("AttributeCount", wintypes.DWORD),
                ("Attributes", ctypes.c_void_p),
                ("TargetAlias", wintypes.LPWSTR),
                ("UserName", wintypes.LPWSTR),
            ]

        self._ctypes = ctypes
        self._CRED = _CREDENTIALW
        self._PCRED = ctypes.POINTER(_CREDENTIALW)
        dll = ctypes.WinDLL("advapi32", use_last_error=True)
        dll.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(self._PCRED)]
        dll.CredReadW.restype = wintypes.BOOL
        dll.CredWriteW.argtypes = [self._PCRED, wintypes.DWORD]
        dll.CredWriteW.restype = wintypes.BOOL
        dll.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        dll.CredDeleteW.restype = wintypes.BOOL
        dll.CredFree.argtypes = [ctypes.c_void_p]
        dll.CredFree.restype = None
        self._dll = dll

    @staticmethod
    def _decode_blob(raw):
        if b"\x00" not in raw:
            try:
                return raw.decode("utf-8").strip() or None
            except UnicodeDecodeError:
                pass
        if len(raw) % 2 == 0:
            try:
                return raw.decode("utf-16-le").rstrip("\x00").strip() or None
            except UnicodeDecodeError:
                pass
        return raw.decode("utf-8", "replace").rstrip("\x00").strip() or None

    def read(self, target):
        pcred = self._PCRED()
        if not self._dll.CredReadW(target, self.CRED_TYPE_GENERIC, 0, self._ctypes.byref(pcred)):
            err = self._ctypes.get_last_error()
            if err == self.ERROR_NOT_FOUND:
                return None
            raise NotKept(f"wincred read failed (Win32 error {err})")
        try:
            cred = pcred.contents
            if not cred.CredentialBlob or cred.CredentialBlobSize <= 0:
                return None
            raw = self._ctypes.string_at(cred.CredentialBlob, cred.CredentialBlobSize)
        finally:
            self._dll.CredFree(pcred)
        return self._decode_blob(raw)

    def write(self, target, name, comment, value):
        raw = value.encode("utf-8")
        if len(raw) > self.CRED_MAX_CREDENTIAL_BLOB_SIZE:
            raise NotKept(f"wincred write refused (key exceeds {self.CRED_MAX_CREDENTIAL_BLOB_SIZE}-byte limit)")
        buf = (self._ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
        cred = self._CRED(
            Type=self.CRED_TYPE_GENERIC,
            TargetName=target,
            Comment=comment,
            CredentialBlobSize=len(raw),
            CredentialBlob=buf,
            Persist=self.CRED_PERSIST_LOCAL_MACHINE,
            UserName=name,
        )
        if not self._dll.CredWriteW(self._ctypes.byref(cred), 0):
            err = self._ctypes.get_last_error()
            raise NotKept(f"wincred write failed (Win32 error {err})")
        return True

    def delete(self, target):
        if self._dll.CredDeleteW(target, self.CRED_TYPE_GENERIC, 0):
            return True
        err = self._ctypes.get_last_error()
        if err == self.ERROR_NOT_FOUND:
            return True
        raise NotKept(f"wincred delete failed (Win32 error {err})")


def _wincred():
    global _WINCRED
    if _WINCRED is not None:
        return _WINCRED
    if sys.platform != "win32":
        return None
    try:
        _WINCRED = _WinCred()
    except (OSError, AttributeError):
        return None
    return _WINCRED


def _win_target(name):
    return f"{service()}:{name}"


def key_names():
    """Every key a service in tools/modules.json needs, in the table's order."""
    try:
        t = json.loads((ROOT / "tools" / "modules.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for m in t.get("modules") or []:
        for k in ((m.get("needs") or {}).get("keys") or []):
            if k not in out:
                out.append(k)
    return out


KEY_NAMES = key_names()


def service():
    return os.environ.get("OVH_KEYSTORE_SERVICE") or "OpenVideoHarness"


class NotAKey(ValueError):
    """A value that does not look like an API key (Studio's page says so in the person's language)."""


class NotKept(OSError):
    """The store did not take a save or a clear, or there is no store."""


def _known(name):
    if name not in KEY_NAMES:
        raise ValueError(f"{name}: not the name of a key a service needs (tools/modules.json)")


def store_kind():
    """keychain, secret-service, wincred or none: where a key saved in Studio is kept on this computer."""
    if "kind" in _CACHE:
        return _CACHE["kind"]
    kind = "none"
    if os.environ.get("OVH_KEYSTORE") != "none":
        if _WINCRED is not None:
            kind = "wincred"
        elif sys.platform == "darwin" and shutil.which("security"):
            kind = "keychain"
        elif sys.platform.startswith("linux") and _secret_tool():
            try:   # a lookup of nothing: exit 1 when the Secret Service answers, an error message when there is none to answer
                r = subprocess.run([_secret_tool(), "lookup", "service", service(), "key", "-"], capture_output=True, text=True,
                                   timeout=LOOKUP_S, stdin=subprocess.DEVNULL)
                kind = "secret-service" if r.returncode in (0, 1) and not r.stderr.strip() else "none"
            except (OSError, subprocess.SubprocessError):
                kind = "none"
        elif sys.platform == "win32" and _wincred() is not None:
            kind = "wincred"
    _CACHE["kind"] = kind
    return kind


def _secret_tool():
    return os.environ.get("OVH_SECRET_TOOL") or shutil.which("secret-tool")


def _keychain():
    k = os.environ.get("OVH_KEYCHAIN")
    return [k] if k else []


def _run(argv, stdin=None, timeout=LOOKUP_S):
    try:
        return subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout,
                              stdin=None if stdin is not None else subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None


def stored(name):
    """The key saved in Studio for this name, or None (no store, nothing saved, the store did not answer): asked once
    per process, then remembered."""
    _known(name)
    if name not in _FOUND:
        _FOUND[name] = _lookup(name)
    return _FOUND[name]


def forget(name=None):
    """Ask the store again next time (one name, or all): for a long-running process when something else changed it."""
    if name is None:
        _FOUND.clear()
    else:
        _FOUND.pop(name, None)


def _lookup(name, *, strict=False):
    kind = store_kind()
    if kind == "keychain":
        r = _run(["security", "find-generic-password", "-s", service(), "-a", name, "-w", *_keychain()])
    elif kind == "secret-service":
        r = _run([_secret_tool(), "lookup", "service", service(), "key", name])
    elif kind == "wincred":
        wc = _wincred()
        if wc is None:
            if strict:
                raise NotKept("wincred store is not available")
            return None
        try:
            return wc.read(_win_target(name))
        except NotKept:
            if strict:
                raise
            return None
    else:
        return None
    v = r.stdout.strip() if r is not None and r.returncode == 0 else ""
    return v or None


def get(name):
    """What a command uses for this key: the environment's when it is set (it wins), else the one saved in Studio, else None."""
    _known(name)
    return os.environ.get(name) or stored(name)


def source(name):
    """env, studio or None: where a command would find this key (the value is not handed back)."""
    _known(name)
    return "env" if os.environ.get(name) else "studio" if stored(name) else None


def save(name, value):
    """Save (or replace) the key for this name in this computer's store. ValueError: an unknown name, a value that is not
    a key; OSError: no store, or it did not take it."""
    _known(name)
    if not isinstance(value, str) or not VALUE.fullmatch(value):
        raise NotAKey(f"{name}: that is not an API key (8 to 2048 letters, digits and . _ : + / = -, starting with a letter or digit)")
    kind = store_kind()
    ok = False
    if kind == "keychain":   # security's own prompt reads the line on stdin: the key never is an argument of a process
        r = _run(["security", "-i"], timeout=WRITE_S, stdin=f'add-generic-password -U -s "{service()}" -a {name} -l "{service()} {name}" -w {value} {" ".join(chr(34) + k + chr(34) for k in _keychain())}\n')
        ok = r is not None and r.returncode == 0
    elif kind == "secret-service":
        r = _run([_secret_tool(), "store", f"--label={service()} {name}", "service", service(), "key", name], stdin=value, timeout=WRITE_S)
        ok = r is not None and r.returncode == 0
    elif kind == "wincred":
        wc = _wincred()
        if wc is None:
            raise NotKept("wincred store is not available")
        ok = bool(wc.write(_win_target(name), name, f"{service()} {name}", value))
    else:
        raise NotKept("this computer has no password store: the key can only come from the environment")
    _FOUND[name] = _lookup(name, strict=True)   # what the store holds now, asked afresh
    if not ok or _FOUND[name] != value:
        raise NotKept(f"{name} was not saved ({kind} did not take it)")


def clear(name):
    """Take the key saved for this name out of the store (nothing saved: nothing to do)."""
    _known(name)
    kind = store_kind()
    if kind == "keychain":
        _run(["security", "delete-generic-password", "-s", service(), "-a", name, *_keychain()], timeout=WRITE_S)
    elif kind == "secret-service":
        _run([_secret_tool(), "clear", "service", service(), "key", name], timeout=WRITE_S)
    elif kind == "wincred":
        wc = _wincred()
        if wc is None:
            raise NotKept("wincred store is not available")
        if not wc.delete(_win_target(name)):
            raise NotKept(f"{name} was not cleared ({kind} did not take it out)")
    _FOUND[name] = _lookup(name, strict=True)
    if _FOUND[name]:
        raise NotKept(f"{name} is still saved ({kind} did not take it out)")


def services():
    """tools/modules.json's services that take a key, in the table's order: [{module, keys (the names), cost, key_url, probe
    (whether bin/vh doctor --probe can try it)}]."""
    try:
        t = json.loads((ROOT / "tools" / "modules.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [{"module": m.get("name"), "keys": list(m["needs"]["keys"]), "cost": m.get("cost"), "key_url": m.get("key_url"),
             "probe": bool(m.get("probe"))}
            for m in t.get("modules") or [] if m.get("kind") == "service" and (m.get("needs") or {}).get("keys")]


def listing():
    """bin/vh settings keys --json: this computer's store, each key's name, where a command finds it (source) and whether one
    is saved in the store, and services(). Never a key's value."""
    return {"version": 1, "tool": "bin/vh settings keys", "store": store_kind(),
            "keys": [{"name": n, "source": source(n), "saved": bool(stored(n))} for n in KEY_NAMES], "services": services()}


SERVICE = {"gemini": "Gemini", "minimax": "MiniMax", "elevenlabs": "ElevenLabs", "dashscope": "Alibaba Cloud Model Studio"}   # as Studio's page names them


def module_of(name):
    """tools/modules.json's service whose keys include this name, or None."""
    try:
        t = json.loads((ROOT / "tools" / "modules.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return next((m for m in t.get("modules") or [] if name in ((m.get("needs") or {}).get("keys") or [])), None)


def missing(names, instead=None):
    """The sentence for a command that stops because none of these keys (one service's) is set."""
    names = [names] if isinstance(names, str) else list(names)
    m = module_of(names[0]) or {}
    said = " or ".join(names)
    s = f"no {SERVICE.get(m.get('name'), m.get('name') or 'service')} API Key ({said}): paste one into Studio's Settings → Services"
    if m.get("key_url"):
        s += f" (get one at {m['key_url']})"
    s += f", or set {said} in the environment"
    return s + (f"; {instead}" if instead else "")


def machine():
    """(sys.platform, the processor): what decides the ways that need no key (a check fakes it)."""
    return sys.platform, platform.machine()


def has_codex():
    try:
        import platform_env
        return platform_env.which("codex") is not None   # as bin/vh doctor finds it (tools/modules.json's codex: the program on PATH)
    except ImportError:
        return shutil.which("codex") is not None


def local_way(need, align="--align local", size=None):
    """What does the same work with no API Key here: (word, the command's words). word is what tools/standing.py says
    (voice, voice_say, timing, music, image_codex), None when this computer has no such way (the words say so plainly, or
    are None). need: voice | timing | music | image."""
    plat, cpu = machine()
    apple = plat == "darwin" and cpu == "arm64"
    if need == "voice":
        if apple:
            return "voice", "or leave the provider out for this computer's own voice, which needs no key (qwen, free" + (f", about {size} on first use)" if size else ")")
        if plat == "darwin":
            return "voice_say", "or --provider say, macOS's own voice on this computer, which needs no key (free; good enough for a draft)"
        return None, "this computer has no voice of its own that needs no key (the local one, qwen, runs only on Apple Silicon); --provider edge needs none, but it is an online service"
    if need == "timing":
        if apple:
            return "timing", f"or {align}, which times the words on this computer with no key"
        return None, f"this computer has no way of its own to time the words ({align} runs only on Apple Silicon)"
    if need == "music":
        return "music", "or bin/vh music without --provider, composed on this computer with no key"
    if need == "image":
        return ("image_codex", "or --provider codex, on the ChatGPT plan Codex is signed in with (no API Key)") if has_codex() else (None, None)
    return None, None


def stopping(names, need=None, tail=None, align="--align local", size=None):
    """missing() with what works with no key here (local_way), put on the run's record with the code no_key, what the key
    was for (need) and its names (once a run; nothing outside a logged run): → the sentence, for the caller to print and
    stop with."""
    names = [names] if isinstance(names, str) else list(names)
    instead = "; ".join(x for x in (local_way(need, align, size)[1], tail) if x) or None
    msg = missing(names, instead)
    try:
        import jsonerr
        jsonerr.report("no_key", msg, "Studio's Settings → Services takes the key", need=need, keys=names)
    except Exception:   # the sentence is said all the same
        pass
    return msg


def wanted(names):
    """The key names a no_key message names that are still not set: [] once any of them is (the film waits no more)."""
    names = [n for n in names if n in KEY_NAMES]
    return [] if any(get(n) for n in names) else names


STORES = {
    "keychain": "this computer's Keychain",
    "secret-service": "this computer's Secret Service",
    "wincred": "Windows Credential Manager",
}   # as bin/vh settings keys says them


def _read_key(name):
    """One line from standard input, the key (in a terminal, read without showing it): stripped, "" when nothing came; None
    when it was interrupted."""
    try:
        if sys.stdin is None:
            return ""
        if sys.stdin.isatty():
            import getpass
            return getpass.getpass(f"{name} (paste it and press Return; it is not shown): ").strip()
        return sys.stdin.buffer.readline(8192).decode("utf-8", "replace").strip()
    except EOFError:
        return ""
    except KeyboardInterrupt:
        print(file=sys.stderr)
        return None


def _show(rec):
    """bin/vh settings keys without --json: a line a key, where a command finds it, and its service."""
    kind = rec["store"]
    print("API keys (a key itself is never shown): " + (f"a command takes the one in the environment, else the one saved in {STORES[kind]}"
                                                         if kind in STORES else "only from the environment, as this computer has no password store"))
    by = {n: s["module"] for s in rec["services"] for n in s["keys"]}
    rows = [(k["name"], {"env": "environment" + (" (also saved)" if k["saved"] else ""), "studio": "saved"}.get(k["source"], "-"),
             SERVICE.get(by.get(k["name"]), by.get(k["name"]) or "")) for k in rec["keys"]]
    w0, w1 = (max([len(r[i]) for r in rows] or [0]) for i in (0, 1))
    for n, where, svc in rows:
        print(f"  {n:<{w0}}  {where:<{w1}}  {svc}".rstrip())
    if kind in STORES:
        print("  bin/vh settings keys save <NAME> saves one (it is read from standard input), keys clear <NAME> takes it out")


USAGE = "usage: bin/vh settings keys [--json] | keys save <NAME> [--json] (the key on standard input) | keys clear <NAME> [--json]"


def cli(args):
    """bin/vh settings keys [--json], keys save <NAME> [--json] and keys clear <NAME> [--json]: bin/vh runs python3 tools/keys.py
    settings …, so a key is only ever touched here (bin/vh settings -h says the --json fields and the error codes). What was
    typed is never said back: it may be the key. → the exit status."""
    import jsonerr
    as_json = "--json" in args
    rest = [a for a in args if a != "--json"]

    def said(line):   # a line a person reads: on stderr when stdout holds the --json record
        print(line, file=sys.stderr if as_json else sys.stdout)
    if any(a in ("-h", "--help") for a in rest[:2]):
        print(USAGE + "\n(bin/vh settings -h: the --json fields and the error codes)"); return 0
    if not rest:
        if as_json:
            print(json.dumps(listing(), ensure_ascii=False, indent=1))
        else:
            _show(listing())
        return 0
    verb = rest[0]
    if verb not in ("save", "clear"):
        return jsonerr.fail("usage", USAGE)
    if verb == "save" and len(rest) > 2:
        return jsonerr.fail("usage", "bin/vh settings keys save <NAME>: the key comes on standard input, one line, never on the "
                            "command line (the process list would show it there)")
    if len(rest) != 2 or rest[1] not in KEY_NAMES:
        return jsonerr.fail("usage", f"bin/vh settings keys {verb} <NAME>: NAME is one of {', '.join(KEY_NAMES)}")
    name, kind = rest[1], store_kind()
    no_store = "set it in the environment instead" + ("; or install secret-tool (libsecret), with a Secret Service running"
                                                     if sys.platform.startswith("linux") else "")
    if verb == "save":
        if kind == "none":
            return jsonerr.fail("missing_tool", f"bin/vh settings keys save: this computer has no password store to keep {name} in: "
                                "it can only come from the environment", no_store, rc=1)
        value = _read_key(name)
        if value is None:
            return 130
        paste = "the key as the provider shows it, one line on standard input"
        if not value:
            return jsonerr.fail("invalid", f"bin/vh settings keys save: nothing came on standard input for {name}", paste)
        try:
            save(name, value)
        except NotAKey as e:   # (its words without "NAME: that", which a log's scrub reads as a secret's name and its value)
            rule = str(e)[str(e).find("("):] if "(" in str(e) else ""
            return jsonerr.fail("invalid", f"bin/vh settings keys save: what came for {name} is not an API key {rule}".rstrip(), paste)
        except NotKept as e:   # (there is a store: none was refused above)
            print(f"✗ {e}", file=sys.stderr)
            jsonerr.report("failed", str(e))
            return 1
        said(f"✓ {name} saved in {STORES[kind]}" + (f"; the {name} set in this environment still comes first here" if source(name) == "env" else ""))
    else:
        was = stored(name) if kind != "none" else None
        try:
            clear(name)
        except NotKept as e:
            print(f"✗ {e}", file=sys.stderr)
            jsonerr.report("failed", str(e))
            return 1
        said(f"✓ {name} taken out of {STORES[kind]}" if was else
             f"✓ nothing saved for {name}" + (f" in {STORES[kind]}" if kind in STORES else ": this computer has no password store"))
    if as_json:
        print(json.dumps(listing(), ensure_ascii=False, indent=1))
    return 0


def main(argv):
    if argv[:1] in (["-h"], ["--help"]) or not argv:
        print(__doc__.strip()); return 0 if argv else 2
    if argv[:1] == ["settings"]:   # (bin/vh settings keys …)
        return cli(argv[1:])
    if argv[0] == "has" and len(argv) == 2 and argv[1] in KEY_NAMES:
        return 0 if get(argv[1]) else 1
    if argv == ["where"]:
        print(f"store: {store_kind()}")
        for k in KEY_NAMES:
            print(f"  {k}  {source(k) or '-'}")
        return 0
    print("usage: python3 tools/keys.py has <NAME> | where | settings …   (bin/vh settings keys)", file=sys.stderr)
    return 2


if __name__ == "__main__":
    import jsonerr
    sys.exit(jsonerr.guard(lambda: main(sys.argv[1:])))
