"""Cross-platform primitives guard and unit tests (a test of tools/ci.sh's static_checks; not a bin/vh command).

usage: python3 tools/ci/py/static_checks/portable_primitives.py

1. Static AST guard over tracked Python files under tools/ (outside tools/ci/ and test_*.py):
   - tools/filelock.py must not exist (would shadow PyPI filelock imported by huggingface_hub);
   - fcntl is imported only in tools/ovh_filelock.py;
   - from os import * / from fcntl import * are rejected;
   - os.O_NOFOLLOW (including from-import, os aliases and getattr / builtins.getattr aliases) is used only in tools/ovh_filelock.py;
   - os.killpg / os.getpgid (including from-import, os aliases and getattr / builtins.getattr aliases) are used only in tools/procutil.py.
   Tried on synthetic bad examples first so a broken check fails too.
2. Behavioral unit tests for tools/ovh_filelock.py, tools/procutil.py, tools/platform_env.py, tools/cancel.py's
   Windows command matcher, and tools/keys.py's Windows Credential Manager (wincred) backend (in-memory stand-in
   everywhere, plus native advapi32 round-trip under a disposable service name on win32).
"""
import ast
import errno
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
import cancel         # noqa: E402
import keys as K      # noqa: E402
import ovh_filelock   # noqa: E402
import platform_env   # noqa: E402
import procutil       # noqa: E402
import schemalite     # noqa: E402


def _is_getattr_call(func, getattr_names, builtins_names):
    if isinstance(func, ast.Name) and func.id in getattr_names:
        return True
    if isinstance(func, ast.Attribute) and func.attr == "getattr" and isinstance(func.value, ast.Name):
        return func.value.id in builtins_names
    return False


def scan_source(rel, text):
    """Return list of 'rel:line: reason' for POSIX-only APIs used outside their abstraction modules."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []
    os_names = {"os"}
    builtins_names = {"builtins"}
    getattr_names = {"getattr"}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                if a.name == "os":
                    os_names.add(a.asname or "os")
                elif a.name == "builtins":
                    builtins_names.add(a.asname or "builtins")
        elif isinstance(n, ast.ImportFrom) and n.module == "builtins":
            for a in n.names:
                if a.name == "getattr":
                    getattr_names.add(a.asname or "getattr")
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            val = n.value
            if val is not None and (
                (isinstance(val, ast.Name) and val.id in getattr_names)
                or (isinstance(val, ast.Attribute) and val.attr == "getattr"
                    and isinstance(val.value, ast.Name) and val.value.id in builtins_names)
            ):
                targets = n.targets if isinstance(n, ast.Assign) else [n.target]
                for tgt in targets:
                    if isinstance(tgt, ast.Name):
                        getattr_names.add(tgt.id)
    out = []
    for n in ast.walk(tree):
        if rel != "tools/ovh_filelock.py":
            if isinstance(n, ast.Import) and any(a.name == "fcntl" or a.name.startswith("fcntl.") for a in n.names):
                out.append(f"{rel}:{n.lineno}: import fcntl outside tools/ovh_filelock.py")
            elif isinstance(n, ast.ImportFrom) and n.module and (n.module == "fcntl" or n.module.startswith("fcntl.")):
                out.append(f"{rel}:{n.lineno}: from fcntl import outside tools/ovh_filelock.py")
            elif isinstance(n, ast.ImportFrom) and n.module == "os" and any(a.name in ("O_NOFOLLOW", "*") for a in n.names):
                out.append(f"{rel}:{n.lineno}: from os import O_NOFOLLOW/* outside tools/ovh_filelock.py")
            elif isinstance(n, ast.Attribute) and n.attr == "O_NOFOLLOW" and isinstance(n.value, ast.Name) and n.value.id in os_names:
                out.append(f"{rel}:{n.lineno}: os.O_NOFOLLOW outside tools/ovh_filelock.py (use ovh_filelock.open_nofollow)")
            elif (isinstance(n, ast.Call) and _is_getattr_call(n.func, getattr_names, builtins_names) and len(n.args) >= 2
                  and isinstance(n.args[0], ast.Name) and n.args[0].id in os_names
                  and isinstance(n.args[1], ast.Constant) and n.args[1].value == "O_NOFOLLOW"):
                out.append(f"{rel}:{n.lineno}: getattr(os, 'O_NOFOLLOW') outside tools/ovh_filelock.py")
        if rel != "tools/procutil.py":
            if isinstance(n, ast.ImportFrom) and n.module == "os":
                for a in n.names:
                    if a.name in ("killpg", "getpgid", "*"):
                        out.append(f"{rel}:{n.lineno}: from os import {a.name} outside tools/procutil.py")
            elif isinstance(n, ast.Attribute) and n.attr in ("killpg", "getpgid") and isinstance(n.value, ast.Name) and n.value.id in os_names:
                out.append(f"{rel}:{n.lineno}: os.{n.attr} outside tools/procutil.py (use procutil.kill_tree)")
            elif (isinstance(n, ast.Call) and _is_getattr_call(n.func, getattr_names, builtins_names) and len(n.args) >= 2
                  and isinstance(n.args[0], ast.Name) and n.args[0].id in os_names
                  and isinstance(n.args[1], ast.Constant) and n.args[1].value in ("killpg", "getpgid")):
                out.append(f"{rel}:{n.lineno}: getattr(os, {n.args[1].value!r}) outside tools/procutil.py")
    return out


TRIES = {
    "tools/a.py": "import fcntl\nfcntl.flock(1, fcntl.LOCK_EX)\n",
    "tools/b.py": "from fcntl import flock\n",
    "tools/b2.py": "from fcntl import *\n",
    "tools/c.py": "import os\nos.open('x', os.O_WRONLY | os.O_NOFOLLOW)\n",
    "tools/c2.py": "from os import O_NOFOLLOW\n",
    "tools/c3.py": "import os as p_os\np_os.open('x', p_os.O_NOFOLLOW)\n",
    "tools/c4.py": "import os\ngetattr(os, 'O_NOFOLLOW', 0)\n",
    "tools/c5.py": "import os\ng = getattr\ng(os, 'O_NOFOLLOW', 0)\n",
    "tools/d.py": "import os, signal\nos.killpg(os.getpgid(1), signal.SIGKILL)\n",
    "tools/d2.py": "from os import killpg, getpgid\n",
    "tools/d3.py": "import os as p_os\np_os.killpg(1, 9)\n",
    "tools/d4.py": "import os\ngetattr(os, 'killpg')\n",
    "tools/d5.py": "from os import *\ngetpgid(1)\n",
    "tools/d6.py": "import os\nfrom builtins import getattr as ga\nga(os, 'killpg')\n",
    "tools/d7.py": "import os, builtins as bi\nbi.getattr(os, 'getpgid')\n",
    "tools/d8.py": "import os\nga: object = getattr\nga(os, 'killpg')\n",
}


def check_ast_guard():
    assert not (ROOT / "tools" / "filelock.py").exists(), "tools/filelock.py shadows PyPI filelock (huggingface_hub)"
    missed = [f for f, src in TRIES.items() if not scan_source(f, src)]
    assert not missed, f"portable_primitives guard missed: {missed}"
    assert not scan_source("tools/ovh_filelock.py", "import fcntl\nos.O_NOFOLLOW\n"), "ovh_filelock.py must be allowed"
    assert not scan_source("tools/procutil.py", "os.killpg(os.getpgid(1), 9)\n"), "procutil.py must be allowed"
    r = subprocess.run(["git", "ls-files", "-z", "tools"], cwd=str(ROOT), capture_output=True, text=True, timeout=30, check=True)
    bad, seen = [], 0
    for rel in r.stdout.split("\0"):
        if not rel or not rel.endswith(".py") or rel.startswith("tools/ci/"):
            continue
        if rel.rsplit("/", 1)[-1].startswith("test_") or "/fixtures/" in rel:
            continue
        seen += 1
        bad += scan_source(rel, (ROOT / rel).read_text(encoding="utf-8"))
    assert seen >= 50, f"too few files scanned: {seen}"
    assert not bad, "non-portable primitives found:\n  " + "\n  ".join(bad)
    return seen


def test_filelock():
    with tempfile.TemporaryDirectory(prefix="vh-fl-") as td:
        lp = Path(td) / "sub" / "test.lock"
        # Deterministic handshake: holder prints READY once locked and holds until stdin closes.
        holder = (
            "import sys; sys.path.insert(0, sys.argv[1]); import ovh_filelock\n"
            "with ovh_filelock.hold(sys.argv[2]):\n"
            "    print('READY', flush=True)\n"
            "    sys.stdin.readline()\n"
        )
        p = subprocess.Popen([sys.executable, "-c", holder, str(ROOT / "tools"), str(lp)],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            assert p.stdout.readline().strip() == "READY", "holder process did not acquire lock"
            got_block = False
            try:
                with ovh_filelock.hold(lp, blocking=False):
                    pass
            except BlockingIOError:
                got_block = True
            assert got_block, "non-blocking exclusive lock did not raise BlockingIOError"
            got_to = False
            try:
                with ovh_filelock.hold(lp, timeout=0.1, poll=0.02):
                    pass
            except TimeoutError:
                got_to = True
            assert got_to, "timed lock did not raise TimeoutError"
            p.stdin.close()
            p.wait(timeout=10)
            with ovh_filelock.hold(lp):
                pass
        finally:
            if p.poll() is None:
                p.kill()
                p.wait(timeout=10)
        # Write-only lock file (POSIX 0o200) stays lockable under default mode='ab'
        if sys.platform != "win32":
            wo = Path(td) / "writeonly.lock"
            wo.touch()
            os.chmod(wo, 0o200)
            try:
                with ovh_filelock.hold(wo):
                    pass
            finally:
                os.chmod(wo, 0o600)
        # Shared locks: deterministic handshake; concurrent shared succeeds, exclusive fails while shared held
        shared_holder = (
            "import sys; sys.path.insert(0, sys.argv[1]); import ovh_filelock\n"
            "with ovh_filelock.hold(sys.argv[2], shared=True, blocking=False, mode='a+b'):\n"
            "    print('READY', flush=True)\n"
            "    sys.stdin.readline()\n"
        )
        p2 = subprocess.Popen([sys.executable, "-c", shared_holder, str(ROOT / "tools"), str(lp)],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            assert p2.stdout.readline().strip() == "READY", "shared holder did not acquire lock"
            with ovh_filelock.hold(lp, shared=True, blocking=False, mode="a+b"):
                pass
            ex_blocked = False
            try:
                with ovh_filelock.hold(lp, shared=False, blocking=False):
                    pass
            except BlockingIOError:
                ex_blocked = True
            assert ex_blocked, "exclusive lock succeeded while shared lock held"
            p2.stdin.close()
            p2.wait(timeout=10)
        finally:
            if p2.poll() is None:
                p2.kill()
                p2.wait(timeout=10)
        # open_nofollow normal create, write, truncate, unlink_nofollow and rmdir_nofollow inside root
        proj = Path(td) / "proj"
        cdir = proj / ".ovh" / "cancel"
        cdir.mkdir(parents=True)
        normal = cdir / "run-1"
        fd = ovh_filelock.open_nofollow(normal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644, root=proj)
        try:
            os.write(fd, b"first-content\n")
        finally:
            os.close(fd)
        assert normal.read_text(encoding="utf-8") == "first-content\n"
        fd = ovh_filelock.open_nofollow(normal, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644, root=proj)
        try:
            os.write(fd, b"130\n")
        finally:
            os.close(fd)
        assert normal.read_text(encoding="utf-8") == "130\n", "open_nofollow did not truncate normal file"
        # rmdir_nofollow must refuse a plain file (never delete it via FileDispositionInfo)
        not_dir = False
        try:
            ovh_filelock.rmdir_nofollow(normal, root=proj)
        except OSError:
            not_dir = True
        assert not_dir and normal.exists(), "rmdir_nofollow deleted or accepted a plain file"
        ovh_filelock.unlink_nofollow(normal, root=proj)
        assert not normal.exists(), "unlink_nofollow did not remove normal file"
        # Parent directory symlink (POSIX) or directory junction (Windows, works without admin privileges)
        outside = Path(td) / "outside"
        outside.mkdir()
        victim = outside / "keep.txt"
        victim.write_text("keep-me", encoding="utf-8")
        jdir = proj / ".ovh" / "junc"
        if sys.platform == "win32":
            r = subprocess.run([procutil.win_system_exe("cmd.exe"), "/c", "mklink", "/J", str(jdir), str(outside)],
                               capture_output=True, text=True)
            assert r.returncode == 0, f"mklink /J failed: {r.stderr}"
        else:
            jdir.symlink_to(outside)
        assert ovh_filelock.is_reparse_or_symlink(jdir), "junction/dir-symlink not detected"
        escaped_open = False
        try:
            fd = ovh_filelock.open_nofollow(jdir / "keep.txt", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, root=proj)
            os.close(fd)
        except OSError as e:
            escaped_open = e.errno == errno.ELOOP
        assert escaped_open, "open_nofollow did not raise ELOOP through parent junction/symlink"
        assert victim.read_text(encoding="utf-8") == "keep-me", "target truncated through parent junction/symlink"
        escaped_unlink = False
        try:
            ovh_filelock.unlink_nofollow(jdir / "keep.txt", root=proj)
        except OSError as e:
            escaped_unlink = e.errno == errno.ELOOP
        assert escaped_unlink, "unlink_nofollow did not raise ELOOP through parent junction/symlink"
        assert victim.exists(), "target deleted through parent junction/symlink"
        # File symlink at leaf: open_nofollow raises ELOOP without truncating; unlink_nofollow deletes link, keeps target
        link = cdir / "link.txt"
        try:
            link.symlink_to(victim)
        except OSError as e:
            if sys.platform == "win32" and getattr(e, "winerror", None) == 1314:
                return
            raise
        refused_eloop = False
        try:
            fd = ovh_filelock.open_nofollow(link, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, root=proj)
            os.close(fd)
        except OSError as e:
            refused_eloop = e.errno == errno.ELOOP
        assert refused_eloop, "open_nofollow did not raise ELOOP on leaf symlink"
        assert victim.read_text(encoding="utf-8") == "keep-me", "open_nofollow truncated symlink target"
        ovh_filelock.unlink_nofollow(link, root=proj)
        assert not link.is_symlink() and not link.exists(), "unlink_nofollow did not remove leaf symlink"
        assert victim.read_text(encoding="utf-8") == "keep-me", "unlink_nofollow touched symlink target"
        ovh_filelock.rmdir_nofollow(cdir, root=proj)
        assert not cdir.exists(), "rmdir_nofollow did not remove empty cancel dir"


def test_procutil():
    assert procutil.alive(os.getpid())
    assert procutil.can_inspect()
    info = procutil.process_info(os.getpid())
    assert isinstance(info, tuple) and len(info) == 3, f"unexpected process_info(self): {info!r}"
    assert not procutil.alive(0)
    assert not procutil.alive(-1)
    assert not procutil.alive(False)
    assert not procutil.alive("not-a-pid")
    assert not procutil.alive((1 << 32) + os.getpid()), "DWORD wrap-around PID must be rejected"
    st = procutil.start_time(os.getpid())
    assert st is not None and abs(time.time() - st) < 3600, f"unexpected start_time: {st}"
    # FILETIME conversion: 1970-01-01T00:00:00Z = 11644473600 * 10^7 ticks
    epoch_ticks = 11644473600 * 10_000_000
    assert abs(procutil.filetime_to_epoch(epoch_ticks & 0xFFFFFFFF, epoch_ticks >> 32)) < 1e-6
    t2026 = epoch_ticks + 1796256000 * 10_000_000
    assert abs(procutil.filetime_to_epoch(t2026 & 0xFFFFFFFF, t2026 >> 32) - 1796256000.0) < 1e-6
    # System32 absolute path resolution (never CWD, never redirected by relative-path argument)
    tk = procutil.win_system_exe("taskkill.exe", env={"SystemRoot": r"C:\Windows"})
    assert tk == r"C:\Windows\System32\taskkill.exe", tk
    assert procutil.win_system_exe("taskkill.exe", env={"SystemRoot": "relative"}) == r"C:\Windows\System32\taskkill.exe"
    for bad_part in (r"D:\Tools\taskkill.exe", r"..\evil.exe", r"\abs.exe", ""):
        rejected = False
        try:
            procutil.win_system_exe(bad_part)
        except ValueError:
            rejected = True
        assert rejected, f"win_system_exe accepted unsafe part: {bad_part!r}"
    # CIM JSON parsing (single object, list, empty, malformed, Unicode)
    assert procutil.parse_win_cim("") == []
    assert procutil.parse_win_cim('{"ProcessId": 42, "ParentProcessId": 1, "CommandLine": "视频.py"}') == [
        {"ProcessId": 42, "ParentProcessId": 1, "CommandLine": "视频.py"}
    ]
    assert len(procutil.parse_win_cim('[{"ProcessId": 1}, {"ProcessId": 2}]')) == 2
    assert procutil.parse_win_cim("{broken") is None
    # Descendant & ancestor graph walks: cycle-safe + strict CreationDate (rejects 500ms-younger parent & missing parent)
    kids = procutil.walk_descendants([(2, 1), (3, 2), (4, 2), (2, 4)], 1)
    assert set(kids) == {2, 3, 4}, f"bad descendants: {kids}"
    filtered = procutil.walk_descendants([(20, 10), (30, 10)], 10, created={10: 200.0, 20: 205.0, 30: 199.5})
    assert filtered == [20], f"reused PPID child (500ms older than parent) should be excluded: {filtered}"
    assert procutil.walk_descendants([(20, 10)], 10, created={20: 205.0}) == [], "missing parent timestamp must be excluded"
    chain = list(procutil.walk_ancestors({10: (5, "python.exe", "python.exe x.py"), 5: (2, "codex.exe", "codex"), 2: (1, "init", "")}, 10))
    assert [c[1] for c in chain] == [10, 5, 2], f"bad ancestor chain: {chain}"
    reused_anc = list(procutil.walk_ancestors(
        {20: (10, "a.exe", ""), 10: (1, "b.exe", "")}, 20, created={20: 200.0, 10: 200.5}
    ))
    assert [c[1] for c in reused_anc] == [20], f"ancestor 500ms younger than child must stop walk: {reused_anc}"
    # Windows command-line & shell matching for cancel (Program Files, cmd /s /c, bash.exe, and rejecting arbitrary editors)
    assert cancel._is_ours_win("render", r'"C:\Program Files\nodejs\node.exe" "C:\Program Files\OpenVideoHarness\tools\film\render.mjs" proj')
    assert cancel._is_ours_win("tts", r'"C:\Program Files\OVH\bin\ovh.cmd" tts proj')
    cmd_wrap = r'C:\Windows\System32\cmd.exe /d /s /c ""C:\Program Files\OVH\bin\ovh.cmd" tts proj"'
    assert cancel._is_ours_win("tts", cmd_wrap), f"cmd /s /c wrapper missed: {cmd_wrap}"
    assert cancel._is_shell_win(cmd_wrap), "cmd /s /c must be classified as shell"
    qcmd_wrap = r'"cmd.exe" /d /s /c ""C:\Program Files\OVH\bin\ovh.cmd" tts proj"'
    assert cancel._is_ours_win("tts", qcmd_wrap), f'quoted "cmd.exe" wrapper missed: {qcmd_wrap}'
    assert cancel._is_shell_win(qcmd_wrap), 'quoted "cmd.exe" must be classified as shell'
    bash_wrap = r'"C:\Program Files\Git\bin\bash.exe" "C:\Program Files\OVH\bin\vh" qa proj'
    assert cancel._is_ours_win("qa", bash_wrap), f"quoted bash.exe wrapper missed: {bash_wrap}"
    assert cancel._is_shell_win(bash_wrap), "quoted bash.exe must be classified as shell"
    assert not cancel._is_ours_win("render", r'"C:\Program Files\VS Code\Code.exe" "C:\repo\tools\film\render.mjs"'), \
        "editor opening render.mjs must NOT match cancel"
    assert not cancel._is_ours_win("render", r'"C:\Windows\System32\notepad.exe" foo.txt')
    # standing.py + activity._ps compatibility (Studio depends on program_of / in_studio)
    import activity, standing
    assert standing.in_studio({"pid": os.getpid()}) in (True, False), "standing.in_studio returned None for live self"
    assert isinstance(activity._ps(os.getpid(), "pid="), str)
    # ProcessTreeGuard + TemporaryFile kills parent & grandchild holding inherited stdout without hanging.
    # Parent waits on stdin for GO before spawning grandchild so the Win32 Job Object is attached first.
    with tempfile.TemporaryDirectory(prefix="vh-tree-") as td:
        gpid_file = Path(td) / "gpid"
        gpid_tmp = Path(td) / "gpid.tmp"
        parent_code = (
            "import os, subprocess, sys, time\n"
            "sys.stdin.readline()\n"
            "g = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(30)'])\n"
            "open(sys.argv[1], 'w').write(str(g.pid))\n"
            "os.replace(sys.argv[1], sys.argv[2])\n"
            "time.sleep(30)\n"
        )
        with tempfile.TemporaryFile() as out_f, tempfile.TemporaryFile() as err_f:
            p = subprocess.Popen([sys.executable, "-c", parent_code, str(gpid_tmp), str(gpid_file)],
                                 stdin=subprocess.PIPE, stdout=out_f, stderr=err_f, **procutil.popen_group_kwargs())
            with procutil.ProcessTreeGuard(p) as guard:
                try:
                    if sys.platform == "win32":
                        assert guard.attached, "ProcessTreeGuard failed to attach Win32 Job Object"
                    p.stdin.write(b"GO\n")
                    p.stdin.flush()
                    t0 = time.monotonic()
                    gpid = None
                    while time.monotonic() - t0 < 5:
                        if gpid_file.exists():
                            txt = gpid_file.read_text(encoding="utf-8").strip()
                            if txt.isdigit():
                                gpid = int(txt)
                                break
                        time.sleep(0.02)
                    assert gpid is not None, "grandchild pid file was not atomically written"
                    assert procutil.alive(p.pid) and procutil.alive(gpid)
                    # On win32, prove TerminateJobObject itself kills parent+grandchild without taskkill fallback
                    orig_kill_tree = procutil.kill_tree
                    if sys.platform == "win32":
                        procutil.kill_tree = lambda _p: (_ for _ in ()).throw(AssertionError("fallback kill_tree called"))
                    try:
                        guard.kill()
                    finally:
                        procutil.kill_tree = orig_kill_tree
                    p.wait(timeout=5)
                    deadline = time.monotonic() + 5
                    while procutil.alive(gpid) and time.monotonic() < deadline:
                        time.sleep(0.05)
                    assert not procutil.alive(p.pid), "parent still alive after guard.kill()"
                    assert not procutil.alive(gpid), "grandchild still alive after guard.kill()"
                finally:
                    if p.poll() is None:
                        guard.kill()
                        p.wait(timeout=5)


def test_platform_env():
    # POSIX config/cache with absolute vs relative XDG (and lazy Path.home() when XDG is absolute)
    assert str(platform_env.config_dir("ovh", env={"XDG_CONFIG_HOME": "/tmp/cfg"}, platform="darwin")) == "/tmp/cfg/ovh"
    assert str(platform_env.config_dir("ovh", env={"XDG_CONFIG_HOME": "rel"}, platform="darwin", home="/Users/u")) == "/Users/u/.config/ovh"
    assert str(platform_env.cache_dir("ovh", env={}, platform="linux", home="/home/u")) == "/home/u/.cache/ovh"
    # Windows config/cache: XDG > APPDATA/LOCALAPPDATA > ~/.config, and drive-relative \foo ignored
    w_cfg = str(platform_env.config_dir("ovh", env={"APPDATA": r"C:\Users\u\AppData\Roaming"}, platform="win32", home=r"C:\Users\u"))
    assert w_cfg == r"C:\Users\u\AppData\Roaming\ovh", w_cfg
    w_xdg = str(platform_env.config_dir("ovh", env={"XDG_CONFIG_HOME": r"D:\cfg", "APPDATA": r"C:\Users\u\AppData\Roaming"}, platform="win32"))
    assert w_xdg == r"D:\cfg\ovh", w_xdg
    w_rel = str(platform_env.config_dir("ovh", env={"XDG_CONFIG_HOME": r"\rel", "APPDATA": r"C:\Users\u\AppData\Roaming"}, platform="win32", home=r"C:\Users\u"))
    assert w_rel == r"C:\Users\u\AppData\Roaming\ovh", w_rel
    w_cache = str(platform_env.cache_dir("ovh", env={"LOCALAPPDATA": r"C:\Users\u\AppData\Local"}, platform="win32", home=r"C:\Users\u"))
    assert w_cache == r"C:\Users\u\AppData\Local\ovh", w_cache
    assert not platform_env.is_abs(r"\cache", "win32")
    assert platform_env.is_abs(r"C:\cache", "win32")
    # CWD-safe which() on Windows: ignores CWD / relative PATH entries and rejects relative explicit paths
    fake_files = {r"D:\Bin\node.exe", r"C:\Tools\codex.cmd"}
    assert platform_env.which("node", env={"PATH": r".;rel\bin;D:\Bin"}, platform="win32",
                              isfile=lambda p: p in fake_files) == r"D:\Bin\node.exe"
    assert platform_env.which("codex", env={"PATH": r".;\drive_rel;C:\Tools"}, platform="win32",
                              isfile=lambda p: p in fake_files) == r"C:\Tools\codex.cmd"
    assert platform_env.which(r".\node.exe", env={"PATH": r"D:\Bin"}, platform="win32",
                              isfile=lambda p: True) is None
    assert platform_env.which("node", env={"PATH": r".;rel\bin"}, platform="win32",
                              isfile=lambda p: True) is None
    # Chrome discovery candidates on Windows: trusted locations + absolute PATH entries only (never relative/CWD)
    wc = platform_env.chrome_candidates(
        env={"PROGRAMFILES": r"C:\Program Files", "LOCALAPPDATA": r"C:\Users\u\AppData\Local", "PATH": r".;rel\bin;D:\Tools"},
        platform="win32",
    )
    assert r"C:\Program Files\Google\Chrome\Application\chrome.exe" in wc, wc
    assert r"C:\Program Files\Microsoft\Edge\Application\msedge.exe" in wc, wc
    assert r"D:\Tools\chrome.exe" in wc, wc
    assert not any(c.startswith(".") or c.startswith("rel") for c in wc), f"relative PATH entry leaked: {wc}"
    assert platform_env.chrome_candidates(env={"CHROME_PATH": r"D:\custom\chrome.exe"}, platform="win32") == [r"D:\custom\chrome.exe"]
    assert platform_env.chrome_candidates(env={"CHROME_PATH": "chrome.exe"}, platform="win32") == [], \
        "relative CHROME_PATH must be rejected on Windows"
    # Font folders on Windows & Linux
    wf = [str(x) for x in platform_env.font_folders(platform="win32", home=r"C:\Users\u", env={"WINDIR": r"C:\Windows", "LOCALAPPDATA": r"C:\Users\u\AppData\Local"})]
    assert wf == [r"C:\Windows\Fonts", r"C:\Users\u\AppData\Local\Microsoft\Windows\Fonts"], wf
    lf = [str(x) for x in platform_env.font_folders(platform="linux", home="/home/u", env={})]
    assert "/usr/share/fonts" in lf and "/home/u/.local/share/fonts" in lf, lf


def test_keys_wincred():
    class MemCred:
        def __init__(self, fail_read=False, fail_delete=False):
            self.data = {}
            self.fail_read = fail_read
            self.fail_delete = fail_delete

        def read(self, target):
            if self.fail_read:
                raise K.NotKept("wincred read failed (Win32 error 1312)")
            return self.data.get(target)

        def write(self, target, name, comment, value):
            raw = value.encode("utf-8")
            if len(raw) > K._WinCred.CRED_MAX_CREDENTIAL_BLOB_SIZE:
                raise K.NotKept("too large")
            self.data[target] = value
            return True

        def delete(self, target):
            if self.fail_delete:
                raise K.NotKept("wincred delete failed (Win32 error 1312)")
            self.data.pop(target, None)
            return True

    old_wc, old_cache, old_found = K._WINCRED, dict(K._CACHE), dict(K._FOUND)
    saved_env = dict(os.environ)
    clean_env = {k: v for k, v in saved_env.items() if k not in K.KEY_NAMES and k != "OVH_KEYSTORE"}
    try:
        os.environ.clear()
        os.environ.update(clean_env)
        os.environ["OVH_KEYSTORE_SERVICE"] = "ovh-unit-test"
        mc = MemCred()
        K._WINCRED = mc
        K._CACHE.clear()
        K._FOUND.clear()
        assert K.store_kind() == "wincred", K.store_kind()
        # 2048-char boundary key (fits under Windows 2560-byte blob cap in UTF-8)
        long_fake = "A" + ("k9" * 1023) + "Z"
        assert len(long_fake) == 2048
        K.save("GEMINI_API_KEY", long_fake)
        assert "ovh-unit-test:GEMINI_API_KEY" in mc.data
        assert K.stored("GEMINI_API_KEY") == long_fake
        assert K.source("GEMINI_API_KEY") == "studio"
        assert K.get("GEMINI_API_KEY") == long_fake
        rec = K.listing()
        assert rec["store"] == "wincred"
        assert long_fake not in str(rec), "secret leaked into listing()"
        sch = schemalite.load(ROOT / "tools" / "schemas" / "output" / "settings-keys.schema.json")
        errs = schemalite.problems(sch, rec)
        assert not errs, f"wincred listing failed schema: {errs}"
        # Env wins over saved
        os.environ["GEMINI_API_KEY"] = "ovhEnvKey987654321"
        assert K.source("GEMINI_API_KEY") == "env"
        assert K.get("GEMINI_API_KEY") == "ovhEnvKey987654321"
        os.environ.clear()
        os.environ.update(clean_env)
        os.environ["OVH_KEYSTORE_SERVICE"] = "ovh-unit-test"
        # Clear removes saved key
        K.clear("GEMINI_API_KEY")
        assert K.stored("GEMINI_API_KEY") is None
        assert K.source("GEMINI_API_KEY") is None
        # Failing backend MUST raise NotKept on clear/save (never report false success)
        K._WINCRED = MemCred(fail_read=True, fail_delete=True)
        K._CACHE.clear()
        K._FOUND.clear()
        for op in (lambda: K.clear("GEMINI_API_KEY"), lambda: K.save("GEMINI_API_KEY", "ovhFailKey123456")):
            raised = False
            try:
                op()
            except K.NotKept as e:
                raised = True
                assert "ovhFailKey123456" not in str(e), "secret leaked into error message"
            assert raised, "failing wincred backend must raise NotKept"
        # OVH_KEYSTORE=none disables wincred
        os.environ["OVH_KEYSTORE"] = "none"
        K._CACHE.clear()
        assert K.store_kind() == "none"
        # Native Win32 advapi32 round-trip when actually running on Windows
        if sys.platform == "win32":
            os.environ.clear()
            os.environ.update(clean_env)
            os.environ["OVH_KEYSTORE_SERVICE"] = f"ovh-ci-{os.getpid()}-{int(time.time())}"
            K._WINCRED = None
            K._CACHE.clear()
            K._FOUND.clear()
            assert K.store_kind() == "wincred", "native win32 must detect wincred"
            try:
                K.save("GEMINI_API_KEY", long_fake)
                assert K.stored("GEMINI_API_KEY") == long_fake
                K.clear("GEMINI_API_KEY")
                assert K.stored("GEMINI_API_KEY") is None
            finally:
                try:
                    K.clear("GEMINI_API_KEY")
                except K.NotKept:
                    pass
    finally:
        K._WINCRED = old_wc
        K._CACHE.clear()
        K._CACHE.update(old_cache)
        K._FOUND.clear()
        K._FOUND.update(old_found)
        os.environ.clear()
        os.environ.update(saved_env)


def main():
    seen = check_ast_guard()
    test_filelock()
    test_procutil()
    test_platform_env()
    test_keys_wincred()
    print(f"{seen} files checked; ovh_filelock, procutil, platform_env and wincred key store passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
