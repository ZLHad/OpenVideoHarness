"""Content-addressed editable project snapshots for bin/vh versions. Stdlib only.

Each render or patch captures the project's editable source files (pages, scripts, styles,
storyboards, shots, edit lists, timing/event/caption JSONs, audio inputs, and project assets)
into <project>/.ovh/snapshots/ so bin/vh versions use can restore both the video and the
editable workspace to continue editing and re-rendering from an earlier version.

What is intentionally excluded (never captured, never overwritten or deleted on restore):
  - top-level .git/, .ovh/, out/, media/, renders/
  - node_modules/, __pycache__/, .venv/, venv/, .next/, .cache/, partial_movie_files/ at any depth
  - top-level REVIEW.md (chronological human review journal — never rolled back)
  - hidden files/folders (.*), *.env, *.lock, *.tmp, *.bak, *.pyc, *.pyo, *.swp
  - symlinks / Windows reparse points (junctions), and any non-binary file holding what looks like
    an API key (checked across streaming chunks)
  - subprojects (subfolders holding their own BRIEF.md)

Large files above MAX_FILE (default 64 MiB; OVH_SNAPSHOT_MAX_FILE overrides for tests) are not
copied into objects/: instead their path, size and SHA-256 are recorded in manifest["refs"] and
verified before restore. Lock ordering: whenever both locks are needed, versions.Locked is always
acquired before snapshots.Lock.
"""
import hashlib, json, os, re, shutil, stat, sys, tempfile, time, unicodedata
from pathlib import Path
import ovh_filelock

import activity   # noqa: E402

# Same secret/API-key detector as tools/history.py (kept self-contained so snapshots.py does not pull artifacts/know/cases)
_KEY_RE = re.compile(
    r"""(?<![A-Za-z0-9_-])(?:sk-[A-Za-z0-9_-]{20,}|sk_[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{30,}|AQ\.[A-Za-z0-9_-]{20,}|gh[pous]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}"""
    r"""|glpat-[A-Za-z0-9_-]{16,}|xox[abposr]-[A-Za-z0-9-]{16,}|hf_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|ya29\.[A-Za-z0-9_-]{20,}|eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"""
    r"""|(?i:bearer)\s+[A-Za-z0-9._~+/-]{16,})|(?i:api[_-]?key|secret|token|passw(?:or)?d)[A-Za-z0-9_-]*["']?\s*[:=]\s*["']?[A-Za-z0-9_./+=-]{16,}"""
)


def holds_key(data):
    return any(re.search(r"[0-9]", m.group(0)) for m in _KEY_RE.finditer(data.decode("utf-8", "replace")))

ID = re.compile(r"p[1-9][0-9]*\Z")
SHA = re.compile(r"[0-9a-f]{64}\Z")
MAX_FILE_DEFAULT = 64 << 20
DISK_FLOOR_DEFAULT = 64 << 20
CHUNK = 1 << 20
KEY_OVERLAP = 512

EXCLUDED_TOP_DIRS = {".git", ".ovh", "out", "media", "renders"}
EXCLUDED_ANY_DIRS = {"node_modules", "__pycache__", ".venv", "venv", ".next", ".cache", "partial_movie_files"}
EXCLUDED_TOP_FILES = {"review.md"}
EXCLUDED_NAMES = {"thumbs.db", "desktop.ini"}
EXCLUDED_SUFFIXES = (".env", ".lock", ".tmp", ".bak", ".pyc", ".pyo", ".swp")
WIN_RESERVED = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}


class SnapshotError(Exception):
    """Base error for project snapshots."""


class NotEditable(SnapshotError):
    """The target version has no intact editable project snapshot."""


class Refused(SnapshotError):
    """Restoring now would lose unsavable workspace state or touch an unsafe path."""


def store(project):
    return Path(project) / ".ovh" / "snapshots"


def objects_dir(project):
    return store(project) / "objects"


def manifests_dir(project):
    return store(project) / "manifests"


def fold_rel(rel):
    """Case- and Unicode-normalization-folded key for cross-platform collision checks."""
    return unicodedata.normalize("NFD", rel).casefold()


def max_file_bytes():
    raw = os.environ.get("OVH_SNAPSHOT_MAX_FILE")
    if raw:
        try:
            n = int(raw)
            if n > 0:
                return n
        except ValueError:
            pass
    return MAX_FILE_DEFAULT


def free_bytes(path):
    raw = os.environ.get("OVH_SNAPSHOT_FREE_BYTES")
    if raw:
        try:
            return float(raw)
        except ValueError:
            pass
    try:
        return shutil.disk_usage(path).free
    except OSError:
        return float("inf")


def safe_rel(rel):
    """True when rel is a canonical, safe project-relative editable POSIX file path."""
    if not isinstance(rel, str) or not rel or "\x00" in rel or "\\" in rel or ":" in rel:
        return False
    if any(ord(c) < 32 for c in rel):
        return False
    if rel.startswith("/") or rel.endswith("/") or "//" in rel:
        return False
    parts = rel.split("/")
    if not parts:
        return False
    for part in parts:
        if part in ("", ".", "..") or part.startswith("."):
            return False
        stem = part.split(".", 1)[0].casefold()
        if stem in WIN_RESERVED:
            return False
    p = Path(rel)
    if p.is_absolute() or p.drive or p.anchor or "/".join(p.parts) != rel:
        return False
    low = tuple(part.casefold() for part in parts)
    if len(low) > 1 and low[0] in EXCLUDED_TOP_DIRS:
        return False
    if any(part in EXCLUDED_ANY_DIRS for part in low[:-1]):
        return False
    if len(low) == 1 and low[0] in EXCLUDED_TOP_FILES:
        return False
    name = low[-1]
    if name in EXCLUDED_NAMES or name.endswith(EXCLUDED_SUFFIXES):
        return False
    return True


def _is_subproject_dir(path):
    try:
        return os.path.isdir(path) and os.path.isfile(os.path.join(path, "BRIEF.md"))
    except OSError:
        return False


def in_the_way(project, rel, *, allow_clear=()):
    """Return a reason if writing, reading or removing rel is unsafe (symlink/reparse point,
    directory/file type block, subproject boundary, path escape, permission error), else None."""
    root = os.path.realpath(project)
    at = root
    parts = rel.split("/")
    clear_fold = {fold_rel(x) for x in allow_clear}
    for i, part in enumerate(parts):
        at = os.path.join(at, part)
        cur_rel = "/".join(parts[:i + 1])
        cur_fold = fold_rel(cur_rel)
        if ovh_filelock.is_reparse_or_symlink(at):
            return f"{cur_rel} is a link"
        if i < len(parts) - 1:
            if _is_subproject_dir(at):
                return f"{cur_rel} is a subproject of its own"
            try:
                st = os.lstat(at)
            except FileNotFoundError:
                continue
            except OSError as e:
                return f"{cur_rel}: {e.strerror or e}"
            if not stat.S_ISDIR(st.st_mode):
                if cur_fold in clear_fold:
                    continue
                return f"{cur_rel} is not a folder"
    try:
        if os.path.commonpath([root, os.path.realpath(at)]) != root:
            return f"{rel} leads out of the project"
    except ValueError:
        return f"{rel} leads out of the project"
    try:
        st = os.lstat(at)
    except FileNotFoundError:
        return None
    except OSError as e:
        return f"{rel}: {e.strerror or e}"
    if stat.S_ISDIR(st.st_mode):
        # Allowed only when every tracked file under this dir will be cleared before writing.
        prefix = fold_rel(rel) + "/"
        if any(x.startswith(prefix) for x in clear_fold):
            return None
        return f"{rel} is a folder"
    if not stat.S_ISREG(st.st_mode):
        return f"{rel} is no plain file"
    return None


def _open_read_nofollow(path, root=None):
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
    fd = ovh_filelock.open_nofollow(path, flags, root=root)
    return os.fdopen(fd, "rb")


def sha256_file(path, *, root=None):
    """Stream-hash a file without following symlinks/junctions. Returns (hex_digest, byte_count)."""
    h = hashlib.sha256()
    total = 0
    with _open_read_nofollow(path, root=root) as f:
        while True:
            buf = f.read(CHUNK)
            if not buf:
                break
            h.update(buf)
            total += len(buf)
    return h.hexdigest(), total


def _hash_and_scan_file(path, root, limit):
    """Single-pass nofollow stream read returning (sha256, byte_count, has_key).
    Binary files (NUL byte in first 8 KiB) skip regex key scan; all non-binary files up to
    `limit` are scanned across chunks with overlap so secrets in any extension or multi-MiB
    text file are detected and never stored."""
    h = hashlib.sha256()
    total = 0
    has_key = False
    is_binary = None
    tail = b""
    with _open_read_nofollow(path, root=root) as f:
        while True:
            buf = f.read(CHUNK)
            if not buf:
                break
            h.update(buf)
            total += len(buf)
            if is_binary is None:
                is_binary = b"\x00" in buf[:8192]
            if not is_binary and not has_key and total <= limit + CHUNK:
                window = tail + buf
                if holds_key(window):
                    has_key = True
                tail = buf[-KEY_OVERLAP:]
    return h.hexdigest(), total, has_key


class Lock:
    """Flock on .ovh/snapshots/.lock. Always acquired after versions.Locked when both are held."""

    def __init__(self, project):
        d = store(project)
        d.mkdir(parents=True, exist_ok=True)
        gi = d / ".gitignore"
        if not gi.exists():
            try:
                gi.write_text("*\n", encoding="utf-8")
            except OSError:
                pass
        self.fd = os.open(d / ".lock", os.O_WRONLY | os.O_CREAT, 0o644)

    def __enter__(self):
        try:
            ovh_filelock.acquire(self.fd)
            return self
        except BaseException:
            os.close(self.fd)
            raise

    def __exit__(self, *exc):
        try:
            ovh_filelock.release(self.fd)
        finally:
            os.close(self.fd)


def _should_skip_dir(d, rel_parts, name):
    low = name.casefold()
    if name.startswith(".") or low in EXCLUDED_ANY_DIRS:
        return True
    if not rel_parts and low in EXCLUDED_TOP_DIRS:
        return True
    p = d / name
    if ovh_filelock.is_reparse_or_symlink(p):
        return True
    if _is_subproject_dir(p):
        return True
    return False


def _should_skip_file(rel_parts, name):
    low = name.casefold()
    if name.startswith(".") or low in EXCLUDED_NAMES or low.endswith(EXCLUDED_SUFFIXES):
        return True
    if not rel_parts and low in EXCLUDED_TOP_FILES:
        return True
    return False


def scan_workspace(project):
    """Walk editable files in project without modifying disk.
    Returns (files, refs, skipped):
      files:   {rel: {"sha256", "size", "mode"}} for regular files <= max_file_bytes()
      refs:    {rel: {"sha256", "size"}} for regular files > max_file_bytes()
      skipped: [{"path", "why"}] for links/junctions, keyed files, non-UTF-8 paths, unreadable files
    """
    root = Path(project).resolve()
    limit = max_file_bytes()
    files, refs, skipped = {}, {}, []
    for dirpath, dirs, filenames in os.walk(root, followlinks=False):
        d = Path(dirpath)
        reld = d.relative_to(root)
        rel_parts = reld.parts
        for name in list(dirs):
            if _should_skip_dir(d, rel_parts, name):
                dirs.remove(name)
        dirs.sort()
        for name in sorted(filenames):
            if _should_skip_file(rel_parts, name):
                continue
            p = d / name
            raw_rel = (reld / name).as_posix() if rel_parts else name
            try:
                raw_rel.encode("utf-8")
            except UnicodeEncodeError:
                skipped.append({"path": activity._text(raw_rel), "why": "its name is not UTF-8"})
                continue
            if not safe_rel(raw_rel):
                continue
            try:
                if ovh_filelock.is_reparse_or_symlink(p):
                    skipped.append({"path": raw_rel, "why": "a link"})
                    continue
                lst = os.lstat(p)
                if not stat.S_ISREG(lst.st_mode):
                    continue
                mode = stat.S_IMODE(lst.st_mode)
                sha, counted, has_key = _hash_and_scan_file(p, root, limit)
                if has_key:
                    skipped.append({"path": raw_rel, "why": "it holds what looks like a key"})
                    continue
                if counted <= limit:
                    files[raw_rel] = {"sha256": sha, "size": counted, "mode": mode}
                else:
                    refs[raw_rel] = {"sha256": sha, "size": counted}
            except OSError as e:
                skipped.append({"path": raw_rel, "why": e.strerror or str(e)})
    skipped.sort(key=lambda x: x["path"])
    return files, refs, skipped


def _put_object(project, src_path, sha, size, root):
    """Store src_path bytes into .ovh/snapshots/objects/<sha> atomically if not already intact."""
    obj = objects_dir(project) / sha
    try:
        if not ovh_filelock.is_reparse_or_symlink(obj):
            lst = os.lstat(obj)
            if stat.S_ISREG(lst.st_mode) and lst.st_size == size:
                existing_sha, _ = sha256_file(obj)
                if existing_sha == sha:
                    return
    except OSError:
        pass
    odir = objects_dir(project)
    odir.mkdir(parents=True, exist_ok=True)
    free = free_bytes(odir)
    floor = max(DISK_FLOOR_DEFAULT, 2 * size) if size >= (1 << 20) else 2 * size
    if free < floor:
        raise OSError(f"not enough free disk space for snapshot object ({size} bytes needed)")
    fd, tmp = tempfile.mkstemp(prefix=f".{sha[:12]}.", dir=odir)
    try:
        h = hashlib.sha256()
        written = 0
        with _open_read_nofollow(src_path, root=root) as src, os.fdopen(fd, "wb") as dst:
            while True:
                buf = src.read(CHUNK)
                if not buf:
                    break
                dst.write(buf)
                h.update(buf)
                written += len(buf)
        if h.hexdigest() != sha or written != size:
            raise OSError(f"{src_path} changed while snapshotting")
        os.replace(tmp, obj)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _manifest_ids(project):
    mdir = manifests_dir(project)
    if not mdir.is_dir():
        return []
    nums = []
    for p in mdir.iterdir():
        if p.suffix == ".json" and ID.fullmatch(p.stem):
            nums.append(int(p.stem[1:]))
    nums.sort()
    return [f"p{n}" for n in nums]


def read_manifest(project, snap_id):
    if not isinstance(snap_id, str) or not ID.fullmatch(snap_id):
        return None
    p = manifests_dir(project) / f"{snap_id}.json"
    if not p.is_file() or ovh_filelock.is_reparse_or_symlink(p):
        return None
    try:
        m = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (not isinstance(m, dict) or m.get("version") != 1 or m.get("id") != snap_id
            or not isinstance(m.get("files"), dict) or not isinstance(m.get("refs", {}), dict)):
        return None
    return m


def _validate_manifest_entries(manifest):
    files = manifest.get("files")
    refs = manifest.get("refs") or {}
    if not isinstance(files, dict) or not isinstance(refs, dict):
        return "snapshot manifest has invalid file tables"
    seen_fold = {}
    for table_name, table, has_mode in (("files", files, True), ("refs", refs, False)):
        for rel, meta in table.items():
            if not safe_rel(rel):
                return f"snapshot manifest contains unsafe path {rel!r}"
            fk = fold_rel(rel)
            if fk in seen_fold:
                return f"snapshot manifest has colliding paths {seen_fold[fk]!r} and {rel!r}"
            seen_fold[fk] = rel
            if (not isinstance(meta, dict) or not isinstance(meta.get("sha256"), str)
                    or not SHA.fullmatch(meta["sha256"]) or type(meta.get("size")) is not int or meta["size"] < 0):
                return f"snapshot manifest has invalid {table_name} metadata for {rel}"
            if has_mode and "mode" in meta and meta["mode"] is not None:
                if type(meta["mode"]) is not int or not 0 <= meta["mode"] <= 0o7777:
                    return f"snapshot manifest has invalid mode for {rel}"
    # Reject file/directory prefix collisions inside the same manifest (e.g. "src/a" and "src/a/b.js").
    all_folded = sorted(seen_fold)
    for i in range(len(all_folded) - 1):
        if all_folded[i + 1].startswith(all_folded[i] + "/"):
            return f"snapshot manifest has path prefix collision ({seen_fold[all_folded[i]]!r} and {seen_fold[all_folded[i + 1]]!r})"
    return None


def check(project, snap_id, *, deep=False):
    """Verify snap_id manifest, stored objects, and external refs.
    Returns (ok, why_or_None, manifest_or_None).
    """
    if not snap_id:
        return False, "no editable project snapshot was recorded for this version", None
    if not isinstance(snap_id, str) or not ID.fullmatch(snap_id):
        return False, f"invalid snapshot id {snap_id!r}", None
    m = read_manifest(project, snap_id)
    if m is None:
        return False, f"snapshot manifest {snap_id} is missing or unreadable in .ovh/snapshots/manifests/", None
    bad = _validate_manifest_entries(m)
    if bad:
        return False, f"{snap_id}: {bad}", None
    root = Path(project).resolve()
    odir = objects_dir(project)
    for rel, meta in m["files"].items():
        sha, size = meta["sha256"], meta["size"]
        obj = odir / sha
        if ovh_filelock.is_reparse_or_symlink(obj):
            return False, f"{snap_id}: snapshot object for {rel} ({sha[:12]}) is a link", None
        try:
            lst = os.lstat(obj)
        except OSError:
            return False, f"{snap_id}: missing snapshot object for {rel} ({sha[:12]})", None
        if not stat.S_ISREG(lst.st_mode) or lst.st_size != size:
            return False, f"{snap_id}: snapshot object for {rel} ({sha[:12]}) is damaged or wrong size", None
        if deep:
            try:
                got_sha, got_size = sha256_file(obj)
            except OSError as e:
                return False, f"{snap_id}: cannot read snapshot object for {rel}: {e}", None
            if got_sha != sha or got_size != size:
                return False, f"{snap_id}: snapshot object for {rel} ({sha[:12]}) failed checksum verification", None
    for rel, meta in (m.get("refs") or {}).items():
        sha, size = meta["sha256"], meta["size"]
        block = in_the_way(root, rel)
        if block:
            return False, f"{snap_id}: large dependency {rel} is unsafe ({block})", None
        p = root / rel
        try:
            lst = os.lstat(p)
        except OSError:
            return False, f"{snap_id}: missing large dependency {rel}", None
        if ovh_filelock.is_reparse_or_symlink(p) or not stat.S_ISREG(lst.st_mode) or lst.st_size != size:
            return False, f"{snap_id}: large dependency {rel} changed size or type", None
        if deep:
            try:
                got_sha, got_size = sha256_file(p, root=root)
            except OSError as e:
                return False, f"{snap_id}: cannot read large dependency {rel}: {e}", None
            if got_sha != sha or got_size != size:
                return False, f"{snap_id}: large dependency {rel} changed since {snap_id} was recorded", None
    return True, None, m


def is_editable(project, snap_id):
    """Fast metadata check for listing/status: (bool, why_or_None)."""
    ok, why, _ = check(project, snap_id, deep=False)
    return ok, why


def _same_tree(files_a, refs_a, files_b, refs_b):
    if set(files_a) != set(files_b) or set(refs_a) != set(refs_b):
        return False
    for k, v in files_a.items():
        if v["sha256"] != files_b[k]["sha256"] or v["size"] != files_b[k]["size"]:
            return False
    for k, v in refs_a.items():
        if v["sha256"] != refs_b[k]["sha256"] or v["size"] != refs_b[k]["size"]:
            return False
    return True


def _capture_locked(project, note=None, *, scanned=None):
    root = Path(project).resolve()
    files, refs, skipped = scanned if scanned is not None else scan_workspace(root)
    for rel, meta in files.items():
        _put_object(root, root / rel, meta["sha256"], meta["size"], root)
    ids = _manifest_ids(root)
    if ids:
        last_id = ids[-1]
        ok, _, last = check(root, last_id, deep=False)
        if ok and last is not None and _same_tree(files, refs, last["files"], last.get("refs") or {}) and (last.get("skipped") or []) == skipped:
            return last
    next_n = (int(ids[-1][1:]) + 1) if ids else 1
    snap_id = f"p{next_n}"
    now = time.time()
    clean_note = activity.scrub(activity._text(note)) if note else None
    manifest = {
        "version": 1,
        "id": snap_id,
        "t": round(now, 3),
        "at": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(now)),
        "note": clean_note,
        "files": files,
        "refs": refs,
        "skipped": skipped,
    }
    mdir = manifests_dir(root)
    mdir.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{snap_id}.", dir=mdir)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(manifest, ensure_ascii=False, indent=1) + "\n")
        os.replace(tmp, mdir / f"{snap_id}.json")
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return manifest


def capture(project, note=None):
    """Capture the project's editable workspace into .ovh/snapshots/ and return its manifest."""
    with Lock(project):
        return _capture_locked(project, note=note)


def _write_from_object(project, rel, sha, mode):
    root = Path(project).resolve()
    src = objects_dir(root) / sha
    dst = root / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=f".{dst.name}.", dir=dst.parent)
    try:
        with _open_read_nofollow(src) as s, os.fdopen(fd, "wb") as d:
            shutil.copyfileobj(s, d, CHUNK)
        if sys.platform != "win32" and type(mode) is int:
            try:
                os.chmod(tmp, (mode & 0o777) | 0o600)
            except OSError:
                pass
        os.replace(tmp, dst)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _prune_empty_parents(root, rel):
    cur = (root / rel).parent
    while cur != root and root in cur.parents:
        try:
            ovh_filelock.rmdir_nofollow(cur, root=root)
        except OSError:
            break
        cur = cur.parent


def restore(project, snap_id, *, note=None):
    """Restore editable workspace files to snap_id in a single locked scan.
    Saves the current workspace first so the switch can always be undone.
    Removes displaced files BEFORE writing target files so case-only renames on
    case-insensitive disks (macOS APFS / Windows NTFS) never delete restored files.
    Returns {"changed", "snapshot", "saved_before", "written", "removed"}.
    """
    root = Path(project).resolve()
    with Lock(root):
        ok, why, target = check(root, snap_id, deep=True)
        if not ok:
            raise NotEditable(why)
        cur_files, cur_refs, cur_skipped = scan_workspace(root)
        target_files = target["files"]
        target_refs = target.get("refs") or {}
        target_files_fold = {fold_rel(k) for k in target_files}
        for item in cur_skipped:
            if fold_rel(item["path"]) in target_files_fold:
                raise Refused(f"what is in {item['path']} now cannot be saved first ({item['why']}), "
                              "and restoring would lose it: nothing was written")
        for rel in cur_refs:
            if fold_rel(rel) in target_files_fold:
                raise Refused(f"{rel} is over the snapshot size limit and cannot be saved first; "
                              "move it aside before restoring")
        to_remove = sorted(
            rel for rel in cur_files
            if rel not in target_files and rel not in target_refs
        )
        to_write = sorted(
            rel for rel, meta in target_files.items()
            if rel not in cur_files or cur_files[rel]["sha256"] != meta["sha256"]
        )
        if not to_write and not to_remove:
            return {"changed": False, "snapshot": snap_id, "saved_before": None, "written": [], "removed": []}
        clear_set = set(to_remove)
        for rel in to_remove:
            block = in_the_way(root, rel)
            if block:
                raise Refused(f"{block}: cannot remove {rel}")
        for rel in to_write:
            block = in_the_way(root, rel, allow_clear=clear_set)
            if block:
                raise Refused(f"{block}: cannot restore {rel}")
        # Pre-check disk headroom before mutating workspace files.
        write_bytes = sum(target_files[rel]["size"] for rel in to_write)
        if write_bytes > 0:
            free = free_bytes(root)
            floor = max(DISK_FLOOR_DEFAULT, 2 * write_bytes) if write_bytes >= (1 << 20) else 2 * write_bytes
            if free < floor:
                raise OSError(f"not enough free disk space to restore workspace ({write_bytes} bytes needed)")
        pre = _capture_locked(root, note=note or f"before restoring {snap_id}",
                              scanned=(cur_files, cur_refs, cur_skipped))
        for rel, meta in cur_files.items():
            saved_meta = pre["files"].get(rel)
            if not saved_meta or saved_meta["sha256"] != meta["sha256"]:
                raise Refused(f"could not verify saved copy of {rel} before restore: nothing was written")
        done_removed, done_written = [], []
        try:
            # Remove first (and prune empty dirs) so case-only renames & file<->dir swaps succeed cleanly.
            for rel in to_remove:
                p = root / rel
                ovh_filelock.unlink_nofollow(p, root=root)
                done_removed.append(rel)
                _prune_empty_parents(root, rel)
            for rel in to_write:
                meta = target_files[rel]
                _write_from_object(root, rel, meta["sha256"], meta.get("mode"))
                done_written.append(rel)
        except BaseException:
            # Roll back written files first (unlinking newly added paths before restoring removed aliases).
            for rel in reversed(done_written):
                pm = pre["files"].get(rel)
                try:
                    if pm:
                        _write_from_object(root, rel, pm["sha256"], pm.get("mode"))
                    else:
                        ovh_filelock.unlink_nofollow(root / rel, root=root)
                        _prune_empty_parents(root, rel)
                except OSError:
                    pass
            for rel in reversed(done_removed):
                pm = pre["files"].get(rel)
                if pm:
                    try:
                        _write_from_object(root, rel, pm["sha256"], pm.get("mode"))
                    except OSError:
                        pass
            raise
        return {
            "changed": True,
            "snapshot": snap_id,
            "saved_before": pre["id"],
            "written": done_written,
            "removed": done_removed,
        }
