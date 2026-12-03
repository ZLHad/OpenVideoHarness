"""Cross-platform advisory file locking and symlink-safe open (stdlib only).

Named ovh_filelock (not filelock) so tools/ on sys.path[0] never shadows the third-party PyPI `filelock` package
imported by huggingface_hub (used by local Qwen3-TTS and mlx-whisper).

POSIX uses fcntl.flock; Windows uses Win32 LockFileEx / UnlockFileEx via ctypes on synchronous handles so both
exclusive and shared locks work, non-blocking locks raise BlockingIOError, and blocking locks do not hit
msvcrt.locking's 10-second limit. Every lock file in tools/ goes through this module.
"""
import contextlib
import errno
import os
import stat
import sys
import time
from pathlib import Path

_FILE_ATTRIBUTE_REPARSE_POINT = 0x0400

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes
    import msvcrt

    LOCKFILE_FAIL_IMMEDIATELY = 0x00000001
    LOCKFILE_EXCLUSIVE_LOCK = 0x00000002
    ERROR_LOCK_VIOLATION = 33
    ERROR_NOT_LOCKED = 158
    ERROR_IO_PENDING = 997

    _GENERIC_WRITE = 0x40000000
    _GENERIC_READ = 0x80000000
    _FILE_LIST_DIRECTORY = 0x0001
    _FILE_READ_ATTRIBUTES = 0x0080
    _DELETE = 0x00010000
    _FILE_SHARE_READ = 0x00000001
    _FILE_SHARE_WRITE = 0x00000002
    _FILE_SHARE_DELETE = 0x00000004
    _OPEN_ALWAYS = 4
    _OPEN_EXISTING = 3
    _CREATE_NEW = 1
    _FILE_FLAG_BACKUP_SEMANTICS = 0x02000000
    _FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
    _FILE_ATTRIBUTE_DIRECTORY = 0x0010
    _INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    _FILE_BEGIN = 0
    _VOLUME_NAME_DOS = 0x0
    _FILE_DISPOSITION_INFO_CLASS = 4
    _FILE_ATTRIBUTE_TAG_INFO_CLASS = 9
    _REPARSE_TAG_NAME_SURROGATE = 0x20000000   # IsReparseTagNameSurrogate: symlinks and junctions, not OneDrive cloud tags

    class _OVERLAPPED(ctypes.Structure):
        _fields_ = [
            ("Internal", ctypes.c_size_t),
            ("InternalHigh", ctypes.c_size_t),
            ("Offset", ctypes.c_uint32),
            ("OffsetHigh", ctypes.c_uint32),
            ("hEvent", ctypes.c_void_p),
        ]

    class _FILETIME(ctypes.Structure):
        _fields_ = [("dwLowDateTime", wintypes.DWORD), ("dwHighDateTime", wintypes.DWORD)]

    class _BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("dwFileAttributes", wintypes.DWORD),
            ("ftCreationTime", _FILETIME),
            ("ftLastAccessTime", _FILETIME),
            ("ftLastWriteTime", _FILETIME),
            ("dwVolumeSerialNumber", wintypes.DWORD),
            ("nFileSizeHigh", wintypes.DWORD),
            ("nFileSizeLow", wintypes.DWORD),
            ("nNumberOfLinks", wintypes.DWORD),
            ("nFileIndexHigh", wintypes.DWORD),
            ("nFileIndexLow", wintypes.DWORD),
        ]

    class _FILE_DISPOSITION_INFO(ctypes.Structure):
        _fields_ = [("DeleteFile", ctypes.c_ubyte)]

    class _FILE_ATTRIBUTE_TAG_INFO(ctypes.Structure):
        _fields_ = [("FileAttributes", wintypes.DWORD), ("ReparseTag", wintypes.DWORD)]

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.LockFileEx.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(_OVERLAPPED),
    ]
    _kernel32.LockFileEx.restype = ctypes.c_int
    _kernel32.UnlockFileEx.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32,
        ctypes.c_uint32, ctypes.c_uint32, ctypes.POINTER(_OVERLAPPED),
    ]
    _kernel32.UnlockFileEx.restype = ctypes.c_int
    _kernel32.CancelIoEx.argtypes = [ctypes.c_void_p, ctypes.POINTER(_OVERLAPPED)]
    _kernel32.CancelIoEx.restype = ctypes.c_int
    _kernel32.GetOverlappedResult.argtypes = [
        ctypes.c_void_p, ctypes.POINTER(_OVERLAPPED), ctypes.POINTER(ctypes.c_uint32), ctypes.c_int,
    ]
    _kernel32.GetOverlappedResult.restype = ctypes.c_int
    _kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
        wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    ]
    _kernel32.CreateFileW.restype = ctypes.c_void_p
    _kernel32.GetFileInformationByHandle.argtypes = [ctypes.c_void_p, ctypes.POINTER(_BY_HANDLE_FILE_INFORMATION)]
    _kernel32.GetFileInformationByHandle.restype = wintypes.BOOL
    _kernel32.GetFileInformationByHandleEx.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
    ]
    _kernel32.GetFileInformationByHandleEx.restype = wintypes.BOOL
    _kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    _kernel32.CreateEventW.restype = ctypes.c_void_p
    _kernel32.GetFinalPathNameByHandleW.argtypes = [
        ctypes.c_void_p, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD,
    ]
    _kernel32.GetFinalPathNameByHandleW.restype = wintypes.DWORD
    _kernel32.SetFileInformationByHandle.argtypes = [
        ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
    ]
    _kernel32.SetFileInformationByHandle.restype = wintypes.BOOL
    _kernel32.SetFilePointerEx.argtypes = [ctypes.c_void_p, ctypes.c_int64, ctypes.POINTER(ctypes.c_int64), wintypes.DWORD]
    _kernel32.SetFilePointerEx.restype = wintypes.BOOL
    _kernel32.SetEndOfFile.argtypes = [ctypes.c_void_p]
    _kernel32.SetEndOfFile.restype = wintypes.BOOL
    _kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
    _kernel32.CloseHandle.restype = wintypes.BOOL
else:
    import fcntl


def _fd_of(file_or_fd):
    return file_or_fd if isinstance(file_or_fd, int) else file_or_fd.fileno()


def acquire(file_or_fd, *, shared=False, blocking=True):
    """Acquire an advisory lock on a synchronous open file or fd. Raises BlockingIOError when blocking=False and held."""
    fd = _fd_of(file_or_fd)
    if sys.platform == "win32":
        handle = msvcrt.get_osfhandle(fd)
        flags = (0 if shared else LOCKFILE_EXCLUSIVE_LOCK) | (0 if blocking else LOCKFILE_FAIL_IMMEDIATELY)
        ov = _OVERLAPPED()
        if not _kernel32.LockFileEx(handle, flags, 0, 1, 0, ctypes.byref(ov)):
            err = ctypes.get_last_error()
            if err == ERROR_IO_PENDING:
                # Synchronous handles never return ERROR_IO_PENDING; cancel and wait so stack OVERLAPPED is not freed early.
                _kernel32.CancelIoEx(handle, ctypes.byref(ov))
                done = ctypes.c_uint32()
                if _kernel32.GetOverlappedResult(handle, ctypes.byref(ov), ctypes.byref(done), 1):
                    # Lock completed before CancelIoEx took effect; use a dedicated event so concurrent I/O on the same
                    # handle cannot wake GetOverlappedResult before UnlockFileEx finishes.
                    ev = _kernel32.CreateEventW(None, 1, 0, None)
                    try:
                        ov_un = _OVERLAPPED(hEvent=ev or None)
                        if not _kernel32.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(ov_un)):
                            if ctypes.get_last_error() == ERROR_IO_PENDING:
                                _kernel32.GetOverlappedResult(handle, ctypes.byref(ov_un), ctypes.byref(done), 1)
                    finally:
                        if ev:
                            _kernel32.CloseHandle(ev)
                raise OSError(errno.EINVAL, "ovh_filelock requires a synchronous file handle")
            if not blocking and err == ERROR_LOCK_VIOLATION:
                raise BlockingIOError(errno.EAGAIN, "file is locked")
            raise ctypes.WinError(err)
        return
    op = (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | (0 if blocking else fcntl.LOCK_NB)
    fcntl.flock(fd, op)


def release(file_or_fd):
    """Release an advisory lock on an open file or file descriptor."""
    fd = _fd_of(file_or_fd)
    if sys.platform == "win32":
        handle = msvcrt.get_osfhandle(fd)
        ov = _OVERLAPPED()
        if not _kernel32.UnlockFileEx(handle, 0, 1, 0, ctypes.byref(ov)):
            err = ctypes.get_last_error()
            if err != ERROR_NOT_LOCKED:
                raise ctypes.WinError(err)
        return
    fcntl.flock(fd, fcntl.LOCK_UN)


def acquire_wait(file_or_fd, *, shared=False, timeout=None, poll=0.05):
    """Acquire a lock, waiting up to timeout seconds (None: block until acquired). Raises TimeoutError on timeout."""
    if timeout is None:
        acquire(file_or_fd, shared=shared, blocking=True)
        return
    deadline = time.monotonic() + float(timeout)
    while True:
        try:
            acquire(file_or_fd, shared=shared, blocking=False)
            return
        except BlockingIOError:
            if time.monotonic() >= deadline:
                raise TimeoutError(f"file lock timed out after {timeout:g} s") from None
            time.sleep(poll)


@contextlib.contextmanager
def hold(path, *, shared=False, blocking=True, timeout=None, poll=0.05, mode="ab"):
    """Hold an advisory lock on path (created if absent, never unlinked: another process may still hold the old inode).
    mode defaults to write-only append binary ('ab') so POSIX write-only lock files stay lockable; pass 'a+b' when
    read+write access is needed (e.g. shared locks). timeout=seconds raises TimeoutError; blocking=False raises BlockingIOError."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    f = open(p, mode)
    locked = False
    try:
        if timeout is not None:
            acquire_wait(f, shared=shared, timeout=timeout, poll=poll)
        else:
            acquire(f, shared=shared, blocking=blocking)
        locked = True
        yield f
    finally:
        try:
            if locked:
                release(f)
        finally:
            f.close()


def is_reparse_or_symlink(path):
    """True if path is a symlink, or on Windows any reparse point (including directory junctions)."""
    p = Path(path)
    if p.is_symlink():
        return True
    if sys.platform == "win32":
        try:
            st = os.lstat(p)
            return bool(getattr(st, "st_file_attributes", 0) & _FILE_ATTRIBUTE_REPARSE_POINT)
        except OSError:
            return False
    return False


def _rel_parts(path, root):
    """Relative path components of path inside root (raising ELOOP if outside or containing ..)."""
    p = Path(path)
    root_real = Path(os.path.realpath(root))
    for base in (root_real, Path(root)):
        try:
            rel = p.relative_to(base)
            parts = rel.parts
            if parts and all(x not in ("", ".", "..") for x in parts):
                return root_real, parts
        except ValueError:
            continue
    raise OSError(errno.ELOOP, "path escapes root", str(path))


def _posix_open_parent_dir(root_real, parent_parts):
    """Walk parent_parts from root_real using O_DIRECTORY | O_NOFOLLOW (zero parent-symlink TOCTOU)."""
    dir_flags = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0)
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    dfd = os.open(root_real, dir_flags)
    try:
        for seg in parent_parts:
            try:
                nxt = os.open(seg, dir_flags | nofollow, dir_fd=dfd)
            except OSError as e:
                if e.errno == errno.ENOTDIR:
                    is_lnk = False
                    try:
                        is_lnk = stat.S_ISLNK(os.lstat(seg, dir_fd=dfd).st_mode)
                    except OSError:
                        pass
                    if is_lnk:
                        raise OSError(errno.ELOOP, "refusing to traverse symlink", seg) from None
                raise
            os.close(dfd)
            dfd = nxt
        return dfd
    except Exception:
        os.close(dfd)
        raise


def _win_strip_prefix(p):
    s = str(p)
    if s.startswith("\\\\?\\UNC\\"):
        s = "\\\\" + s[8:]
    elif s.startswith("\\\\?\\"):
        s = s[4:]
    return os.path.normpath(s)


def _win_final_path(h):
    """Canonical kernel path of open handle h preserving exact filesystem casing (safe on case-sensitive NTFS)."""
    buf = ctypes.create_unicode_buffer(512)
    n = _kernel32.GetFinalPathNameByHandleW(h, buf, len(buf), _VOLUME_NAME_DOS)
    if n == 0:
        raise ctypes.WinError(ctypes.get_last_error())
    if n >= len(buf):
        buf = ctypes.create_unicode_buffer(n + 1)
        n = _kernel32.GetFinalPathNameByHandleW(h, buf, len(buf), _VOLUME_NAME_DOS)
        if n == 0 or n >= len(buf):
            raise ctypes.WinError(ctypes.get_last_error())
    return _win_strip_prefix(buf.value)


def _win_inside_root(final_path, root_final):
    prefix = root_final.rstrip("\\") + "\\"
    return final_path.startswith(prefix)


@contextlib.contextmanager
def _win_pin_parents(root_real, parent_parts):
    """Pin root_real and each parent directory with FILE_LIST_DIRECTORY (participates in MS-FSA share checks) and
    without FILE_SHARE_DELETE so no concurrent junction swap/rename can occur while operating on the leaf entry."""
    dir_access = _FILE_LIST_DIRECTORY | _FILE_READ_ATTRIBUTES
    share_dir = _FILE_SHARE_READ | _FILE_SHARE_WRITE
    dir_flags = _FILE_FLAG_BACKUP_SEMANTICS | _FILE_FLAG_OPEN_REPARSE_POINT
    handles = []
    try:
        rh = _kernel32.CreateFileW(str(root_real), dir_access, share_dir, None,
                                   _OPEN_EXISTING, _FILE_FLAG_BACKUP_SEMANTICS, None)
        if rh is None or rh == _INVALID_HANDLE_VALUE:
            raise ctypes.WinError(ctypes.get_last_error())
        handles.append(rh)
        root_final = _win_final_path(rh)
        cur = root_real
        for seg in parent_parts:
            cur = cur / seg
            dh = _kernel32.CreateFileW(str(cur), dir_access, share_dir, None,
                                       _OPEN_EXISTING, dir_flags, None)
            if dh is None or dh == _INVALID_HANDLE_VALUE:
                raise ctypes.WinError(ctypes.get_last_error())
            handles.append(dh)
            info = _BY_HANDLE_FILE_INFORMATION()
            if not _kernel32.GetFileInformationByHandle(dh, ctypes.byref(info)):
                raise ctypes.WinError(ctypes.get_last_error())
            if info.dwFileAttributes & _FILE_ATTRIBUTE_REPARSE_POINT:
                raise OSError(errno.ELOOP, "refusing to traverse reparse point", str(cur))
            if not (info.dwFileAttributes & _FILE_ATTRIBUTE_DIRECTORY):
                raise OSError(errno.ENOTDIR, "not a directory", str(cur))
            if not _win_inside_root(_win_final_path(dh), root_final):
                raise OSError(errno.ELOOP, "path escapes root via reparse point", str(cur))
        yield root_final
    finally:
        for h in reversed(handles):
            _kernel32.CloseHandle(h)


def open_nofollow(path, flags, mode=0o644, *, root=None):
    """os.open that refuses to follow a symlink or Windows reparse point at path (and, when root is given, in any
    parent component between root and path) without truncating its target."""
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    if nofollow:
        if root is not None:
            root_real, parts = _rel_parts(path, root)
            dfd = _posix_open_parent_dir(root_real, parts[:-1])
            try:
                return os.open(parts[-1], flags | nofollow, mode, dir_fd=dfd)
            finally:
                os.close(dfd)
        return os.open(path, flags | nofollow, mode)
    if sys.platform == "win32":
        want_write = bool(flags & (os.O_WRONLY | os.O_RDWR))
        want_read = not bool(flags & os.O_WRONLY)
        access = _FILE_READ_ATTRIBUTES | (_GENERIC_WRITE if want_write else 0) | (_GENERIC_READ if want_read else 0)
        if flags & os.O_CREAT and flags & os.O_EXCL:
            disp = _CREATE_NEW
        elif flags & os.O_CREAT:
            disp = _OPEN_ALWAYS
        else:
            disp = _OPEN_EXISTING
        share = _FILE_SHARE_READ | _FILE_SHARE_WRITE | _FILE_SHARE_DELETE
        if root is not None:
            root_real, parts = _rel_parts(path, root)
            target = root_real.joinpath(*parts)
            pin_ctx = _win_pin_parents(root_real, parts[:-1])
        else:
            target = Path(path)
            pin_ctx = contextlib.nullcontext(None)
        with pin_ctx as root_final:
            h = _kernel32.CreateFileW(str(target), access, share, None, disp, _FILE_FLAG_OPEN_REPARSE_POINT, None)
            if h is None or h == _INVALID_HANDLE_VALUE:
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                info = _BY_HANDLE_FILE_INFORMATION()
                if not _kernel32.GetFileInformationByHandle(h, ctypes.byref(info)):
                    raise ctypes.WinError(ctypes.get_last_error())
                if info.dwFileAttributes & _FILE_ATTRIBUTE_REPARSE_POINT:
                    raise OSError(errno.ELOOP, "refusing to follow symlink or reparse point", str(path))
                if root_final is not None and not _win_inside_root(_win_final_path(h), root_final):
                    raise OSError(errno.ELOOP, "path escapes root via reparse point", str(path))
                if flags & os.O_TRUNC:
                    if not (_kernel32.SetFilePointerEx(h, 0, None, _FILE_BEGIN) and _kernel32.SetEndOfFile(h)):
                        raise ctypes.WinError(ctypes.get_last_error())
                crt_flags = 0
                if not want_write:
                    crt_flags |= os.O_RDONLY
                if flags & os.O_APPEND:
                    crt_flags |= os.O_APPEND
                fd = msvcrt.open_osfhandle(h, crt_flags)
                h = None   # ownership transferred to CRT fd
                return fd
            finally:
                if h is not None:
                    _kernel32.CloseHandle(h)
    if Path(path).is_symlink():
        raise OSError(errno.ELOOP, "refusing to follow symlink", str(path))
    return os.open(path, flags, mode)


def unlink_nofollow(path, *, root=None):
    """Remove a file (or leaf symlink/junction itself, never its target or a real directory) without traversing a parent symlink/junction."""
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    if nofollow and root is not None:
        root_real, parts = _rel_parts(path, root)
        dfd = _posix_open_parent_dir(root_real, parts[:-1])
        try:
            os.unlink(parts[-1], dir_fd=dfd)
        finally:
            os.close(dfd)
        return
    if sys.platform == "win32":
        share = _FILE_SHARE_READ | _FILE_SHARE_WRITE | _FILE_SHARE_DELETE
        if root is not None:
            root_real, parts = _rel_parts(path, root)
            target = root_real.joinpath(*parts)
            pin_ctx = _win_pin_parents(root_real, parts[:-1])
        else:
            target = Path(path)
            pin_ctx = contextlib.nullcontext(None)
        with pin_ctx as root_final:
            # BACKUP_SEMANTICS + OPEN_REPARSE_POINT lets us inspect and unlink leaf directory symlinks/junctions too,
            # while still rejecting real (non-reparse) directories below.
            h = _kernel32.CreateFileW(str(target), _DELETE | _FILE_READ_ATTRIBUTES, share, None,
                                      _OPEN_EXISTING, _FILE_FLAG_BACKUP_SEMANTICS | _FILE_FLAG_OPEN_REPARSE_POINT, None)
            if h is None or h == _INVALID_HANDLE_VALUE:
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                info = _BY_HANDLE_FILE_INFORMATION()
                if not _kernel32.GetFileInformationByHandle(h, ctypes.byref(info)):
                    raise ctypes.WinError(ctypes.get_last_error())
                attrs = info.dwFileAttributes
                if attrs & _FILE_ATTRIBUTE_DIRECTORY:
                    # Allow unlinking only name-surrogate directory symlinks/junctions, never real or cloud directories.
                    is_surrogate = False
                    if attrs & _FILE_ATTRIBUTE_REPARSE_POINT:
                        tag_info = _FILE_ATTRIBUTE_TAG_INFO()
                        if _kernel32.GetFileInformationByHandleEx(h, _FILE_ATTRIBUTE_TAG_INFO_CLASS,
                                                                  ctypes.byref(tag_info), ctypes.sizeof(tag_info)):
                            is_surrogate = bool(tag_info.ReparseTag & _REPARSE_TAG_NAME_SURROGATE)
                    if not is_surrogate:
                        raise OSError(errno.EISDIR, "refusing to unlink directory", str(path))
                if root_final is not None and not _win_inside_root(_win_final_path(h), root_final):
                    raise OSError(errno.ELOOP, "path escapes root via reparse point", str(path))
                disp = _FILE_DISPOSITION_INFO(1)
                if not _kernel32.SetFileInformationByHandle(h, _FILE_DISPOSITION_INFO_CLASS,
                                                            ctypes.byref(disp), ctypes.sizeof(disp)):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                _kernel32.CloseHandle(h)
        return
    os.unlink(path)


def rmdir_nofollow(path, *, root=None):
    """Remove an empty directory (never a file, symlink, or junction) without traversing a parent symlink/junction."""
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    if nofollow and root is not None:
        root_real, parts = _rel_parts(path, root)
        dfd = _posix_open_parent_dir(root_real, parts[:-1])
        try:
            os.rmdir(parts[-1], dir_fd=dfd)
        finally:
            os.close(dfd)
        return
    if sys.platform == "win32":
        share = _FILE_SHARE_READ | _FILE_SHARE_WRITE | _FILE_SHARE_DELETE
        if root is not None:
            root_real, parts = _rel_parts(path, root)
            target = root_real.joinpath(*parts)
            pin_ctx = _win_pin_parents(root_real, parts[:-1])
        else:
            target = Path(path)
            pin_ctx = contextlib.nullcontext(None)
        with pin_ctx as root_final:
            h = _kernel32.CreateFileW(str(target), _DELETE | _FILE_READ_ATTRIBUTES, share, None,
                                      _OPEN_EXISTING, _FILE_FLAG_BACKUP_SEMANTICS | _FILE_FLAG_OPEN_REPARSE_POINT, None)
            if h is None or h == _INVALID_HANDLE_VALUE:
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                info = _BY_HANDLE_FILE_INFORMATION()
                if not _kernel32.GetFileInformationByHandle(h, ctypes.byref(info)):
                    raise ctypes.WinError(ctypes.get_last_error())
                attrs = info.dwFileAttributes
                if attrs & _FILE_ATTRIBUTE_REPARSE_POINT:
                    raise OSError(errno.ELOOP, "refusing to remove reparse point directory", str(path))
                if not (attrs & _FILE_ATTRIBUTE_DIRECTORY):
                    raise OSError(errno.ENOTDIR, "not a directory", str(path))
                if root_final is not None and not _win_inside_root(_win_final_path(h), root_final):
                    raise OSError(errno.ELOOP, "path escapes root via reparse point", str(path))
                disp = _FILE_DISPOSITION_INFO(1)
                if not _kernel32.SetFileInformationByHandle(h, _FILE_DISPOSITION_INFO_CLASS,
                                                            ctypes.byref(disp), ctypes.sizeof(disp)):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                _kernel32.CloseHandle(h)
        return
    os.rmdir(path)
