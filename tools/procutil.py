"""Cross-platform process inspection and termination helpers (stdlib only).

POSIX uses os.kill, ps and killpg, preserving existing behavior byte-for-byte. Windows uses Win32 OpenProcess +
WaitForSingleObject / GetProcessTimes via ctypes (avoiding GetExitCodeProcess's STILL_ACTIVE=259 ambiguity),
absolute-path PowerShell CIM (Win32_Process) with explicit UTF-8 output encoding and CreationDate correlation
(avoiding deprecated wmic and CWD binary hijacking), and Job Objects / System32 taskkill for reliable tree kills.
"""
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path, PureWindowsPath

NOT_KNOWN = object()
_WIN_EPOCH_DIFF = 11644473600.0   # seconds between 1601-01-01 and 1970-01-01 (Windows FILETIME epoch)
_MAX_PID = 0xFFFFFFFF             # Win32 DWORD max; prevents silent 32-bit truncation in ctypes

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes

    _SYNCHRONIZE = 0x00100000
    _PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    _PROCESS_SET_QUOTA = 0x0100
    _PROCESS_TERMINATE = 0x0001
    _WAIT_TIMEOUT = 0x00000102
    _ERROR_ACCESS_DENIED = 5
    _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
    _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000

    class _FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", ctypes.c_uint32), ("dwHighDateTime", ctypes.c_uint32)]

    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [(n, ctypes.c_uint64) for n in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount",
                                                   "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]

    class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", wintypes.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", wintypes.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", wintypes.DWORD),
            ("SchedulingClass", wintypes.DWORD),
        ]

    class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
            ("IoInfo", _IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
    _kernel32.OpenProcess.restype = ctypes.c_void_p
    _kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    _kernel32.WaitForSingleObject.restype = ctypes.c_uint32
    _kernel32.GetProcessTimes.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(_FILETIME), ctypes.POINTER(_FILETIME),
        ctypes.POINTER(_FILETIME), ctypes.POINTER(_FILETIME),
    ]
    _kernel32.GetProcessTimes.restype = ctypes.c_int
    _kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    _kernel32.CloseHandle.restype = ctypes.c_int
    _kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    _kernel32.CreateJobObjectW.restype = ctypes.c_void_p
    _kernel32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    _kernel32.SetInformationJobObject.restype = ctypes.c_int
    _kernel32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    _kernel32.AssignProcessToJobObject.restype = ctypes.c_int
    _kernel32.TerminateJobObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    _kernel32.TerminateJobObject.restype = ctypes.c_int
    _kernel32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    _kernel32.TerminateProcess.restype = ctypes.c_int


def _valid_pid(pid):
    if isinstance(pid, bool):
        return None
    try:
        n = int(pid)
    except (TypeError, ValueError, OverflowError):
        return None
    return n if 1 <= n <= _MAX_PID else None


def filetime_to_epoch(low, high):
    """Convert a 64-bit Windows FILETIME (100 ns ticks since 1601-01-01 UTC) to Unix epoch seconds."""
    ticks = ((int(high) & 0xFFFFFFFF) << 32) | (int(low) & 0xFFFFFFFF)
    return ticks / 1e7 - _WIN_EPOCH_DIFF


def elapsed_start(etime, now=None):
    """ps's etime ([[dd-]hh:]mm:ss) as the epoch second the process started, or None."""
    m = re.fullmatch(r"(?:(\d+)-)?(?:(\d+):)?(\d+):(\d+)", (etime or "").strip())
    if not m:
        return None
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return float(int((time.time() if now is None else now) - (((d * 24 + h) * 60 + mi) * 60 + s)))


def lstart(text):
    """ps's lstart ("Thu Nov 19 21:14:32 2026") as epoch seconds, or None."""
    try:
        return time.mktime(time.strptime(" ".join(str(text).split()), "%a %b %d %H:%M:%S %Y")) if text else None
    except (ValueError, OverflowError):
        return None


def win_system_exe(*rel_parts, env=None):
    """Absolute path under %SystemRoot%\\System32 (never searches CWD or allows path redirection)."""
    if not rel_parts:
        raise ValueError("win_system_exe requires at least one relative path component")
    for part in rel_parts:
        s = str(part)
        if not s or s in (".", "..") or "/" in s or "\\" in s or ":" in s:
            raise ValueError(f"invalid System32 path component: {part!r}")
    e = os.environ if env is None else env
    root = e.get("SystemRoot") or e.get("WINDIR") or r"C:\Windows"
    if not PureWindowsPath(root).is_absolute():
        root = r"C:\Windows"
    p = PureWindowsPath(root, "System32", *rel_parts)
    return str(p)


def _win_powershell_exes(env=None):
    """Trusted absolute PowerShell executable paths on Windows (never searches CWD)."""
    e = os.environ if env is None else env
    cands = [win_system_exe("WindowsPowerShell", "v1.0", "powershell.exe", env=e)]
    pf = e.get("PROGRAMFILES") or r"C:\Program Files"
    if PureWindowsPath(pf).is_absolute():
        cands.append(str(PureWindowsPath(pf, "PowerShell", "7", "pwsh.exe")))
    return cands


def ps(*args, timeout=10):
    """POSIX ps lines, or None when ps cannot be run (including on Windows)."""
    if sys.platform == "win32":
        return None
    try:
        r = subprocess.run(["ps", *args], capture_output=True, text=True,
                           env=dict(os.environ, LC_ALL="C", LANG="C"), timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.splitlines() if r.returncode == 0 else []


def _ps_text(pid, fields, timeout=5):
    rows = ps("-o", fields, "-p", str(pid), timeout=timeout)
    return "\n".join(rows).strip() if rows else ""


def parse_win_cim(raw):
    """Parse ConvertTo-Json output of Win32_Process rows into a list of dicts (None when malformed)."""
    text = (raw or "").strip()
    if not text:
        return []
    try:
        data = json.loads(text)
    except ValueError:
        return None
    if isinstance(data, dict):
        return [data]
    if isinstance(data, list):
        return [x for x in data if isinstance(x, dict)]
    return None


def _win_cim_processes(pid=None, timeout=10):
    """Query Windows Win32_Process via absolute-path PowerShell CIM with explicit UTF-8 output. Returns list[dict] or None."""
    if sys.platform != "win32":
        return None
    filt = f" -Filter 'ProcessId={int(pid)}'" if pid is not None else ""
    script = (
        "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); "
        f"Get-CimInstance Win32_Process{filt} "
        "| Select-Object ProcessId,ParentProcessId,Name,CommandLine,"
        "@{n='Created';e={if($_.CreationDate){([DateTimeOffset]$_.CreationDate).ToUnixTimeMilliseconds()/1000.0}}} "
        "| ConvertTo-Json -Compress"
    )
    for exe in _win_powershell_exes():
        if not os.path.isfile(exe):
            continue
        try:
            r = subprocess.run([exe, "-NoProfile", "-NonInteractive", "-Command", script],
                               capture_output=True, encoding="utf-8", errors="replace", timeout=timeout)
        except OSError:
            continue
        except subprocess.SubprocessError:
            return None
        if r.returncode == 0:
            return parse_win_cim(r.stdout)
        return None
    return None


def _win_handle_state(pid):
    """(alive_bool_or_none, start_epoch_or_none) from one Win32 handle; avoids STILL_ACTIVE=259 exit-code ambiguity."""
    h = _kernel32.OpenProcess(_SYNCHRONIZE | _PROCESS_QUERY_LIMITED_INFORMATION, 0, pid)
    if not h:
        err = ctypes.get_last_error()
        if err == _ERROR_ACCESS_DENIED:
            h2 = _kernel32.OpenProcess(_SYNCHRONIZE, 0, pid)
            if not h2:
                return (True, None) if ctypes.get_last_error() == _ERROR_ACCESS_DENIED else (False, None)
            try:
                return _kernel32.WaitForSingleObject(h2, 0) == _WAIT_TIMEOUT, None
            finally:
                _kernel32.CloseHandle(h2)
        return False, None
    try:
        is_live = _kernel32.WaitForSingleObject(h, 0) == _WAIT_TIMEOUT
        if not is_live:
            return False, None
        created, exited, kernel, user = _FILETIME(), _FILETIME(), _FILETIME(), _FILETIME()
        if not _kernel32.GetProcessTimes(h, ctypes.byref(created), ctypes.byref(exited),
                                         ctypes.byref(kernel), ctypes.byref(user)):
            return True, None
        return True, filetime_to_epoch(created.dwLowDateTime, created.dwHighDateTime)
    finally:
        _kernel32.CloseHandle(h)


def alive(pid):
    """Is process pid alive right now? (0, negative, bool, or >DWORD is rejected)."""
    n = _valid_pid(pid)
    if n is None:
        return False
    if sys.platform == "win32":
        return bool(_win_handle_state(n)[0])
    try:
        os.kill(n, 0)
        return True
    except PermissionError:
        return True
    except (OSError, OverflowError):
        return False


def start_time(pid):
    """When process pid started, as Unix epoch seconds, or None when it cannot be read."""
    n = _valid_pid(pid)
    if n is None:
        return None
    if sys.platform == "win32":
        live, st = _win_handle_state(n)
        return st if live else None
    t = lstart(_ps_text(n, "lstart="))
    return t if t is not None else elapsed_start(_ps_text(n, "etime="))


def process_info(pid):
    """(stat, start epoch, command line) of a live process; None when gone or zombie; NOT_KNOWN when uninspectable."""
    n = _valid_pid(pid)
    if n is None:
        return None
    if sys.platform == "win32":
        # Hold the process handle open across the CIM query so NT cannot recycle PID n in between.
        h = _kernel32.OpenProcess(_SYNCHRONIZE | _PROCESS_QUERY_LIMITED_INFORMATION, 0, n)
        if not h:
            return NOT_KNOWN if ctypes.get_last_error() == _ERROR_ACCESS_DENIED else None
        try:
            if _kernel32.WaitForSingleObject(h, 0) != _WAIT_TIMEOUT:
                return None
            created, exited, kernel, user = _FILETIME(), _FILETIME(), _FILETIME(), _FILETIME()
            if not _kernel32.GetProcessTimes(h, ctypes.byref(created), ctypes.byref(exited),
                                             ctypes.byref(kernel), ctypes.byref(user)):
                return NOT_KNOWN
            st = filetime_to_epoch(created.dwLowDateTime, created.dwHighDateTime)
            rows = _win_cim_processes(n)
            if rows is None:
                return NOT_KNOWN
            if not rows:
                return None if _kernel32.WaitForSingleObject(h, 0) != _WAIT_TIMEOUT else NOT_KNOWN
            row = rows[0]
            cim_t = row.get("Created")
            if not isinstance(cim_t, (int, float)) or isinstance(cim_t, bool):
                return NOT_KNOWN   # cannot correlate PID identity without CreationDate
            if abs(float(cim_t) - st) > 0.005:
                return None   # mismatched creation time
            cmd = row.get("CommandLine") or row.get("Name")
            if not cmd:
                return NOT_KNOWN
            return "R", st, str(cmd)
        finally:
            _kernel32.CloseHandle(h)
    rows = ps("-ww", "-o", "stat=", "-o", "lstart=", "-o", "command=", "-p", str(n))
    if rows:
        m = re.match(r"\s*(\S+)\s+(\w{3}\s+\w{3}\s+\d+\s+[\d:]+\s+\d{4})\s+(.*)$", rows[0])
        if not m:
            return NOT_KNOWN
        if m.group(1).startswith("Z"):
            return None
        t = lstart(m.group(2))
        if t is None:
            return NOT_KNOWN
        cmd = m.group(3)
        if sys.platform.startswith("linux"):
            # Linux ps under LC_ALL=C replaces non-ASCII bytes with '?'; /proc/<pid>/cmdline keeps the raw argv bytes.
            try:
                raw = Path(f"/proc/{n}/cmdline").read_bytes().rstrip(b"\x00")
                if raw:
                    cmd = b" ".join(raw.split(b"\x00")).decode("utf-8", errors="surrogateescape")
            except OSError:
                pass
        return (m.group(1), t, cmd)
    return NOT_KNOWN if alive(n) else None


def can_inspect():
    """Can this platform inspect process identity (ps on POSIX, Win32+CIM on Windows)?"""
    if sys.platform == "win32":
        return isinstance(process_info(os.getpid()), tuple)
    return bool(ps("-o", "pid=", "-p", str(os.getpid())))


def walk_descendants(pairs, pid, created=None, *, tol=0.05):
    """Given iterable of (child_pid, parent_pid), return all descendant pids of pid.
    When created ({pid: epoch}) is supplied, edges without valid parent/child timestamps or where parent started
    after child (>tol s) are ignored (reused PPID)."""
    root = int(pid)
    root_t = None
    if created is not None:
        root_t = created.get(root)
        if root_t is None:
            return []
    kids = {}
    for child, parent in pairs:
        c, p = int(child), int(parent)
        if created is not None:
            tp, tc = created.get(p), created.get(c)
            if tp is None or tc is None or tp > tc + tol or tc < root_t - tol:
                continue
        kids.setdefault(p, []).append(c)
    out, todo, seen = [], list(kids.get(root, [])), {root}
    while todo:
        k = todo.pop()
        if k in seen:
            continue
        seen.add(k)
        out.append(k)
        todo += kids.get(k, [])
    return out


def descendants_info(pid, *, expected_start=None):
    """List of (child_pid, start_epoch_or_None) for every descendant of pid, or None when the process table cannot be read."""
    n = _valid_pid(pid)
    if n is None:
        return []
    if sys.platform == "win32":
        rows = _win_cim_processes()
        if rows is None:
            return None
        pairs, created = [], {}
        for r in rows:
            c, p = _valid_pid(r.get("ProcessId")), _valid_pid(r.get("ParentProcessId"))
            if c is not None:
                t = r.get("Created")
                created[c] = float(t) if isinstance(t, (int, float)) and not isinstance(t, bool) else None
                if p is not None:
                    pairs.append((c, p))
        if expected_start is not None:
            rt = created.get(n)
            if rt is None or abs(rt - float(expected_start)) > 0.005:
                return []
        return [(c, created.get(c)) for c in walk_descendants(pairs, n, created=created)]
    rows = ps("-A", "-o", "pid=", "-o", "ppid=", "-o", "lstart=")
    if not rows:
        return None
    pairs, created = [], {}
    for row in rows:
        m = re.match(r"\s*(\d+)\s+(\d+)\s+(\w{3}\s+\w{3}\s+\d+\s+[\d:]+\s+\d{4})\s*$", row)
        if not m:
            continue
        c, p, ts = int(m.group(1)), int(m.group(2)), lstart(m.group(3))
        pairs.append((c, p))
        if ts is not None:
            created[c] = ts
    if expected_start is not None:
        rt = created.get(n)
        if rt is None or abs(rt - float(expected_start)) > 0.001:
            return []
    # POSIX reparents orphaned children to PID 1 on parent exit, so live ps -A pairs need no DST-sensitive tp <= tc filter.
    return [(c, created.get(c)) for c in walk_descendants(pairs, n)]


def descendants(pid):
    """Every descendant pid under process pid, or None when the process table cannot be read."""
    info = descendants_info(pid)
    return None if info is None else [c for c, _ in info]


def walk_ancestors(table, pid, limit=16, created=None):
    """Walk parent chain in {pid: (ppid, name, cmdline)} starting at pid; yields (step, pid, name, cmdline)."""
    p, seen = _valid_pid(pid), set()
    steps = 0
    while p is not None and p > 1 and steps < limit and p not in seen:
        row = table.get(p)
        if not row:
            break
        seen.add(p)
        ppid, name, cmdline = row
        yield steps, p, name, cmdline
        nxt = _valid_pid(ppid)
        if created is not None and nxt is not None:
            tn, tp = created.get(nxt), created.get(p)
            if tn is None or tp is None or tn > tp + 0.05:
                break
        p = nxt
        steps += 1


def process_name(pid, matcher=None, runtimes=("node", "bun", "deno", "python", "python3")):
    """Basename (or runtime command token matching matcher) of pid across platforms, or None."""
    n = _valid_pid(pid)
    if n is None:
        return None
    if sys.platform == "win32":
        rows = _win_cim_processes(n)
        if not rows:
            return None
        name = str(rows[0].get("Name") or "")
        cmdline = str(rows[0].get("CommandLine") or "")
        stem = Path(name).stem.lower() if name.lower().endswith(".exe") else os.path.basename(name)
        if stem in runtimes and cmdline and matcher:
            stem = next((Path(w.strip('"\'')).stem.lower() for w in cmdline.split()
                         if matcher(Path(w.strip('"\'')).stem.lower())), stem)
        if matcher is None:
            return stem or None
        return stem if matcher(stem) else None
    name = os.path.basename(_ps_text(n, "comm=") or "")
    if name in runtimes and matcher:
        name = next((os.path.basename(w) for w in _ps_text(n, "command=").split() if matcher(os.path.basename(w))), name)
    if matcher is None:
        return name or None
    return name if matcher(name) else None


def has_ancestor_cmd(pid, pattern, limit=16):
    """True if pid or any ancestor's command line matches regex pattern, False if walked to init without match,
    None when the process table cannot be read."""
    n = _valid_pid(pid)
    if n is None:
        return False
    rx = re.compile(pattern) if isinstance(pattern, str) else pattern
    if sys.platform == "win32":
        rows = _win_cim_processes()
        if rows is None:
            return None
        table, created = {}, {}
        for r in rows:
            p = _valid_pid(r.get("ProcessId"))
            if p is not None:
                table[p] = (r.get("ParentProcessId"), str(r.get("Name") or ""), str(r.get("CommandLine") or ""))
                t = r.get("Created")
                created[p] = float(t) if isinstance(t, (int, float)) and not isinstance(t, bool) else None
        if n not in table:
            return None
        os_roots = {"system", "system idle process", "smss.exe", "csrss.exe", "wininit.exe", "services.exe", "lsass.exe", "winlogon.exe"}
        seen_ids = set()
        p = n
        for _ in range(limit):
            if p <= 1 or p in seen_ids:
                return False
            row = table.get(p)
            if not row:
                return False
            seen_ids.add(p)
            ppid, name, cmdline = row
            if name.lower() in os_roots:
                return False
            if not cmdline:
                return None   # unreadable CommandLine on a non-OS ancestor: cannot rule out match
            if rx.search(cmdline):
                return True
            nxt = _valid_pid(ppid)
            if nxt is None or nxt <= 1 or nxt not in table:
                return False
            tn, tp = created.get(nxt), created.get(p)
            if tn is None or tp is None:
                return None
            if tn > tp + 0.05:
                return False   # original parent already exited and its PID was reused
            p = nxt
        return False
    p = n
    for _ in range(limit):
        if p <= 1:
            return False
        line = _ps_text(p, "ppid=,command=").split(None, 1)
        if len(line) < 2 or not line[0].isdigit():
            return None
        if rx.search(line[1]):
            return True
        p = int(line[0])
    return False


def find_ancestor(pid, matcher, runtimes=("node", "bun", "deno", "python", "python3"), limit=16):
    """Nearest strict ancestor of pid whose basename (or runtime command token) matches matcher; returns pid or None."""
    n = _valid_pid(pid)
    if n is None:
        return None
    if sys.platform == "win32":
        rows = _win_cim_processes()
        if not rows:
            return None
        table, created = {}, {}
        for r in rows:
            p = _valid_pid(r.get("ProcessId"))
            if p is not None:
                table[p] = (r.get("ParentProcessId"), str(r.get("Name") or ""), str(r.get("CommandLine") or ""))
                t = r.get("Created")
                created[p] = float(t) if isinstance(t, (int, float)) else None
        for step, p, name, cmdline in walk_ancestors(table, n, limit=limit, created=created):
            stem = Path(name).stem.lower() if name.lower().endswith(".exe") else os.path.basename(name)
            if stem in runtimes and cmdline:
                stem = next((Path(w.strip('"\'')).stem.lower() for w in cmdline.split()
                             if matcher(Path(w.strip('"\'')).stem.lower())), stem)
            if step and matcher(stem):
                return p
        return None
    p, steps = n, 0
    while p > 1 and steps < limit:
        out = _ps_text(p, "ppid=,comm=").split(None, 1)
        if len(out) < 2 or not out[0].isdigit():
            return None
        name = os.path.basename(out[1])
        if name in runtimes:
            name = next((os.path.basename(w) for w in _ps_text(p, "command=").split() if matcher(os.path.basename(w))), name)
        if steps and matcher(name):
            return p
        p, steps = int(out[0]), steps + 1
    return None


def popen_group_kwargs():
    """subprocess.Popen kwargs to place a child in its own process group/session across platforms."""
    if sys.platform == "win32":
        return {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)}
    return {"start_new_session": True}


class ProcessTreeGuard:
    """Optional Windows Job Object that owns a spawned Popen and kills all descendants on kill() or close()."""

    def __init__(self, proc):
        self.proc = proc
        self._job = None
        if sys.platform == "win32":
            job = _kernel32.CreateJobObjectW(None, None)
            if job:
                info = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
                info.BasicLimitInformation.LimitFlags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                ok = _kernel32.SetInformationJobObject(
                    job, _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, ctypes.byref(info), ctypes.sizeof(info),
                )
                if ok:
                    ph = _kernel32.OpenProcess(_PROCESS_SET_QUOTA | _PROCESS_TERMINATE, 0, proc.pid)
                    if ph:
                        try:
                            if _kernel32.AssignProcessToJobObject(job, ph):
                                self._job = job
                                job = None
                        finally:
                            _kernel32.CloseHandle(ph)
                if job is not None:
                    _kernel32.CloseHandle(job)

    @property
    def attached(self):
        return self._job is not None

    def kill(self):
        if sys.platform == "win32" and self._job is not None:
            if _kernel32.TerminateJobObject(self._job, 1):
                return
        kill_tree(self.proc)

    def close(self):
        if sys.platform == "win32" and self._job is not None:
            _kernel32.CloseHandle(self._job)
            self._job = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def _win_match_start(h, expected_start):
    if expected_start is None:
        return True
    created, exited, kernel, user = _FILETIME(), _FILETIME(), _FILETIME(), _FILETIME()
    if not _kernel32.GetProcessTimes(h, ctypes.byref(created), ctypes.byref(exited),
                                     ctypes.byref(kernel), ctypes.byref(user)):
        return False
    return abs(filetime_to_epoch(created.dwLowDateTime, created.dwHighDateTime) - float(expected_start)) <= 0.005


def send_signal(pid, sig, *, expected_start=None):
    """Deliver a signal to pid across platforms (returns True when delivered).
    On Windows, expected_start binds signaling to an open process handle verified by CreationTime (zero PID-reuse window)."""
    n = _valid_pid(pid)
    if n is None:
        return False
    if sys.platform == "win32":
        if sig == signal.SIGINT:
            h = _kernel32.OpenProcess(_SYNCHRONIZE | _PROCESS_QUERY_LIMITED_INFORMATION, 0, n)
            if not h:
                return False
            try:
                if _kernel32.WaitForSingleObject(h, 0) != _WAIT_TIMEOUT:
                    return False
                if not _win_match_start(h, expected_start):
                    return False
                try:
                    os.kill(n, getattr(signal, "CTRL_BREAK_EVENT", sig))
                    return True
                except OSError:
                    return False
            finally:
                _kernel32.CloseHandle(h)
        h = _kernel32.OpenProcess(_PROCESS_TERMINATE | _PROCESS_QUERY_LIMITED_INFORMATION | _SYNCHRONIZE, 0, n)
        if not h:
            return False
        try:
            if _kernel32.WaitForSingleObject(h, 0) != _WAIT_TIMEOUT:
                return False
            if not _win_match_start(h, expected_start):
                return False
            return bool(_kernel32.TerminateProcess(h, 1))
        finally:
            _kernel32.CloseHandle(h)
    try:
        os.kill(n, sig)
        return True
    except OSError:
        return False


def kill_process_group(pid, *, expected_start=None):
    """Force-terminate pid (and its POSIX process group when distinct from our own), checking expected_start if given."""
    n = _valid_pid(pid)
    if n is None:
        return False
    if sys.platform == "win32":
        return send_signal(n, signal.SIGTERM, expected_start=expected_start)
    if expected_start is not None:
        cur = lstart(_ps_text(n, "lstart="))
        if cur is None or abs(cur - float(expected_start)) > 0.001:
            return False
    try:
        pgid = os.getpgid(n)
        if pgid > 1 and pgid != os.getpgrp():
            os.killpg(pgid, signal.SIGKILL)
            return True
    except OSError:
        pass
    return send_signal(n, signal.SIGKILL)


def kill_win_matching_cmdline(*needles, min_start=None):
    """Windows fallback: terminate live processes whose CommandLine contains every needle (case-insensitive)."""
    if sys.platform != "win32":
        return 0
    terms = [str(x).lower() for x in needles if x]
    if not terms:
        return 0
    rows = _win_cim_processes()
    if not rows:
        return 0
    me = os.getpid()
    killed = 0
    for r in rows:
        pid = _valid_pid(r.get("ProcessId"))
        if pid is None or pid == me:
            continue
        cmd = str(r.get("CommandLine") or "").lower()
        if not cmd or not all(t in cmd for t in terms):
            continue
        created = r.get("Created")
        ct = float(created) if isinstance(created, (int, float)) and not isinstance(created, bool) else None
        if min_start is not None and ct is not None and ct < float(min_start) - 1.0:
            continue
        if send_signal(pid, signal.SIGTERM, expected_start=ct):
            killed += 1
    return killed


def child_pgid(pid):
    """POSIX process group id of pid when distinct from our own group, else None."""
    if sys.platform == "win32":
        return None
    n = _valid_pid(pid)
    if n is None:
        return None
    try:
        pgid = os.getpgid(n)
        return pgid if pgid > 1 and pgid != os.getpgrp() else None
    except OSError:
        return None


def pgrp_alive(pgid):
    """True when a POSIX process group still has at least one live member."""
    if sys.platform == "win32" or not pgid or pgid <= 1:
        return False
    try:
        os.killpg(pgid, 0)
        return True
    except PermissionError:
        return True
    except OSError:
        return False


def signal_pgrp(pgid, sig):
    """Send sig to a distinct POSIX process group (never our own group)."""
    if sys.platform == "win32" or not pgid or pgid <= 1 or pgid == os.getpgrp():
        return False
    try:
        os.killpg(pgid, sig)
        return True
    except OSError:
        return False


def signal_tree(proc, sig):
    """Send sig to a subprocess.Popen child (and its own POSIX process group if distinct from ours; never our own group)."""
    if proc.poll() is not None:
        return False
    if sys.platform == "win32":
        brk = getattr(signal, "CTRL_BREAK_EVENT", None)
        if brk is not None and sig in (signal.SIGINT, brk):
            try:
                os.kill(proc.pid, brk)
                return True
            except OSError:
                return False
        kill_tree(proc)
        return True
    try:
        pgid = os.getpgid(proc.pid)
        if pgid > 1 and pgid != os.getpgrp():
            os.killpg(pgid, sig)
            return True
    except OSError:
        pass
    kids = descendants_info(proc.pid) or []
    sent = False
    for k, k_start in kids:
        sent = send_signal(k, sig, expected_start=k_start) or sent
    try:
        proc.send_signal(sig)
        sent = True
    except OSError:
        pass
    return sent


def kill_tree(proc):
    """Force-terminate a subprocess.Popen process and its process group/tree (never killing our own process group)."""
    if sys.platform == "win32":
        tk = win_system_exe("taskkill.exe")
        if os.path.isfile(tk):
            try:
                r = subprocess.run([tk, "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=10)
                if r.returncode == 0:
                    return
            except (OSError, subprocess.SubprocessError):
                pass
        try:
            proc.kill()
        except OSError:
            pass
        return
    try:
        pgid = os.getpgid(proc.pid)
        if pgid > 1 and pgid != os.getpgrp():
            os.killpg(pgid, signal.SIGKILL)
            return
    except (ProcessLookupError, PermissionError, OSError):
        pass
    for k, k_start in (descendants_info(proc.pid) or []):
        send_signal(k, signal.SIGKILL, expected_start=k_start)
    try:
        proc.kill()
    except OSError:
        pass
