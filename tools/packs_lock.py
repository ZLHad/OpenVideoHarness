"""Record and verify the pack contents and HyperFrames used by a project."""
import hashlib
import json
import os
import shlex
import subprocess
import sys
import tempfile
from collections import defaultdict
from collections.abc import Mapping
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

import ovh_filelock
import pack_roots

LOCK = pack_roots.LOCK_PATH
GUARD = Path(".ovh/.packs-write.lock")
LAYERS = ("project", "linked", "installed", "bundled")
PACK_FIELDS = ("id", "pack_version", "tier", "layer", "sha256")
VH = "ovh" if sys.platform == "win32" else "bin/vh"


def digest(folder):
    """SHA-256 of the sorted UTF-8 paths and raw file bytes, each prefixed by its 8-byte big-endian length."""
    folder = Path(folder)
    manifest, data = pack_roots.manifest_snapshot(folder)
    return _digest(folder.resolve(), manifest, data)


def _digest(folder, manifest, manifest_bytes):
    sha = hashlib.sha256()
    for relative, path in sorted(pack_roots.pack_files(folder, manifest).items()):
        data = manifest_bytes if relative == "pack.json" else pack_roots.read_file(path, root=folder)
        for field in (relative.encode("utf-8"), data):
            sha.update(len(field).to_bytes(8, "big"))
            sha.update(field)
    return sha.hexdigest()


def _snapshots(uses):
    sources = defaultdict(list)
    for use, item in uses:
        if item is not None and item.pack != pack_roots.BUILTIN:
            sources[item.pack, item.layer, item.pack_dir].append(use)
    for (ident, layer, folder), names in sources.items():
        manifest, data = pack_roots.manifest_snapshot(folder)
        if manifest["id"] != ident:
            raise ValueError(f"{folder.as_posix()}: pack ID changed while resolving {ident}")
        yield {"id": ident, "pack_version": manifest["pack_version"], "tier": manifest["tier"],
               "layer": layer, "sha256": _digest(folder, manifest, data), "used_for": sorted(names)}


def type_use(kind):
    if kind["pack"] == pack_roots.BUILTIN:
        return {}
    doc = Path(kind["path"])
    ident = kind["id"]
    for pack, tier, layer, root, folder in pack_roots.iter_sources("types"):
        if (pack, layer, root) == (kind["pack"], kind["layer"], doc.parents[1]):
            return {f"types:{ident}": pack_roots.Item(pack, tier, layer, root, ident, doc, "types", folder)}
    raise ValueError(f"{doc.as_posix()}: pack source changed while resolving {kind['pack']}:{ident}")


def _key(pack):
    return tuple(pack[field] for field in PACK_FIELDS)


def _merge(packs, new, replaced):
    """Reapplying an item replaces its use. Keep the old snapshot for items that were left in place."""
    merged = {}
    for pack in packs:
        names = sorted(set(pack["used_for"]) - replaced)
        if names:
            merged[_key(pack)] = dict(pack, used_for=names)
    for pack in new:
        key = _key(pack)
        previous = merged.get(key, pack)
        merged[key] = dict(previous, used_for=sorted(set(previous["used_for"]) | set(pack["used_for"])))
    return [merged[key] for key in sorted(merged)]


def _publish(path, record):
    with tempfile.TemporaryDirectory(prefix=".pack-lock-", dir=path.parent) as tmp:
        staged = Path(tmp) / path.name
        staged.write_bytes((json.dumps(record, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
        staged.replace(path)


@contextmanager
def record(project, *, uses=None, hyperframes=None):
    """Write uses (a mapping or pairs) and/or an engine after success. None as a source clears that slot."""
    path = project / LOCK
    uses = tuple(uses.items() if isinstance(uses, Mapping) else uses or ())
    external = any(item is not None and item.pack != pack_roots.BUILTIN for _, item in uses)
    guard = project / GUARD
    if not (hyperframes or external or (uses and (os.path.lexists(path) or guard.is_file()))):
        yield
        return
    if ovh_filelock.is_reparse_or_symlink(path.parent) or ovh_filelock.is_reparse_or_symlink(guard):
        raise ValueError(f"{guard.as_posix()}: expected an ordinary project lock path")
    # Lock a stable sibling: replacing packs.lock must not change the inode that writers lock.
    with ovh_filelock.hold(guard):
        previous = pack_roots.read_lock(project) or {"version": 1, "engines": {}, "packs": []}
        updated = dict(previous)
        if uses:
            updated["packs"] = _merge(previous["packs"], _snapshots(uses), {use for use, _ in uses})
        if hyperframes:
            updated["engines"] = dict(previous["engines"], hyperframes=hyperframes)
        yield
        if updated != previous:
            _publish(path, updated)


def _command(*words):
    return subprocess.list2cmdline(words) if sys.platform == "win32" else shlex.join(words)


def _move_aside(folder):
    command = "move" if sys.platform == "win32" else "mv"
    target = folder.with_name(f".{folder.name}-disabled")
    return _command(command, folder.as_posix(), target.as_posix())


def _restore_pack(locked):
    # The original folder is supplied by the person restoring the project, on either machine.
    flags = ("--link", "--force") if locked["layer"] == "linked" else ("--force",)
    return _command(VH, "pack", "add", "/path/to/original-pack", *flags)


def _difference(code, message, fix):
    return {"code": code, "message": message, "fix": fix}


def _pack_differences(locked, current, hash_error):
    ident, ver, layer = (locked[k] for k in ("id", "pack_version", "layer"))
    name = f"{ident} {ver}"
    restore = _restore_pack(locked)
    if current is None:
        return [_difference("missing", f"{name} is missing. Supply the original pack folder.", restore)]
    issues = []
    if LAYERS.index(current["layer"]) < LAYERS.index(layer):
        fix = _move_aside(Path(current["dir"])) if current["layer"] == "project" else _command(VH, "pack", "remove", ident)
        issues.append(_difference("shadowed", f"{name} ({layer}) is shadowed by the {current['layer']} pack at {current['dir']}.", fix))
    if current["pack_version"] != ver:
        issues.append(_difference("version_changed", f"{name} resolves to version {current['pack_version']}.", restore))
    if hash_error or current["sha256"] != locked["sha256"]:
        if current["layer"] == "project":
            restore = _move_aside(Path(current["dir"]))
            next_step = f" After moving it aside, restore the original folder at {current['dir']}."
        else:
            next_step = " Supply the original pack folder."
        why = f"could not be hashed ({hash_error})" if hash_error else "digest changed"
        issues.append(_difference("unreadable" if hash_error else "digest_changed", f"{name}: {why}.{next_step}", restore))
    return issues


def _pack_checks(project, locked_packs):
    ids = {pack["id"] for pack in locked_packs}
    if not ids:
        return []
    store = pack_roots.packs_root()
    try:
        links = pack_roots.read_links(store)
    except ValueError:
        links = {}  # same fallback as ordinary pack resolution
    by_id = defaultdict(list)
    for pack, active in pack_roots.discover(project, store, links):
        if active and pack.id in ids:
            by_id[pack.id].append(pack)

    @lru_cache(maxsize=None)
    def names(root, kind):
        if kind == "types":
            import video_types

            return {entry["id"] for entry, _ in video_types.pack_types(root)}
        return {name for name, _ in pack_roots.item_paths(kind, root)}

    @lru_cache(maxsize=None)
    def hashed(folder):
        try:
            return digest(folder), None
        except (OSError, ValueError) as e:
            return None, str(e)

    rows = []
    for locked in locked_packs:
        candidates = by_id[locked["id"]]
        # A higher layer may provide only some of this ID's items. Compare with the source each use resolves to.
        groups = defaultdict(list)
        for use in locked["used_for"]:
            kind, _, name = use.partition(":")
            index = next((i for i, p in enumerate(candidates)
                          if kind in p.manifest["kinds"] and name in names(pack_roots.kind_root(p.dir, p.manifest, kind), kind)), 0)
            groups[index].append(use)
        for index, uses in groups.items():
            pack = candidates[index] if candidates else None
            current = error = None
            if pack:
                sha, error = hashed(pack.dir)
                current = {"pack_version": pack.version, "tier": pack.manifest["tier"], "layer": pack.layer,
                           "sha256": sha, "dir": pack.dir.as_posix()}
            rows.append({"id": locked["id"], "used_for": uses,
                         "locked": {f: locked[f] for f in PACK_FIELDS if f != "id"}, "resolved": current,
                         "differences": _pack_differences(locked, current, error)})
    return rows


def _hyperframes_check(project, locked):
    import engine_cache

    install = engine_cache.where(project)
    version, mode = locked["version"], locked["mode"]
    name = f"HyperFrames {version} ({mode})"
    if mode == "local":
        fix = _command("npm", "--prefix", project.as_posix(), "install", "-D", "--save-exact", f"hyperframes@{version}")
        prepare = ""
    else:
        fix = engine_cache.ensure_command(version)
        pin = _command("npm", "--prefix", project.as_posix(), "pkg", "set", f"devDependencies.hyperframes={version}")
        prepare = f" Restore the project's pin with {pin} first." if install.pin != version else ""
    issues = []
    if not install.folder:
        issues.append(_difference("missing", f"{name} is missing.{prepare}", fix))
    else:
        if install.version != version:
            issues.append(_difference("version_changed", f"{name} resolves to version {install.version or 'unknown'}.{prepare}", fix))
        if install.source != mode:
            message = f"{name} resolves to {install.source} at {install.folder.as_posix()}.{prepare}"
            if mode == "shared" and install.source == "local":
                issues.append(_difference("mode_changed", f"{message} Ensure the shared install with {fix}.",
                                          _move_aside(install.folder / engine_cache.PACKAGE)))
            else:
                issues.append(_difference("mode_changed", message, fix))
    return {"locked": locked, "resolved": install.record(), "differences": issues}


def verify(project):
    result = {"project": project.as_posix(), "lock": (project / LOCK).as_posix(), "verdict": "pass",
              "packs": [], "engines": {}, "problems": []}
    try:
        lock = pack_roots.read_lock(project)
    except (OSError, ValueError) as e:
        copy = "copy" if sys.platform == "win32" else "cp"
        result["problems"].append(_difference("invalid_lock", f"{e}. Restore a saved version of the lock.",
                                              _command(copy, "/path/to/saved/packs.lock", result["lock"])))
    else:
        if lock is None:
            result["lock"] = None
        else:
            result["packs"] = _pack_checks(project, lock["packs"])
            if locked := lock["engines"].get("hyperframes"):
                result["engines"]["hyperframes"] = _hyperframes_check(project, locked)
    if result["problems"] or any(row["differences"] for row in (*result["packs"], *result["engines"].values())):
        result["verdict"] = "fail"
    return result


def warning(project):
    """A short advisory for status and doctor. A failed inspection is advisory too."""
    try:
        if verify(project)["verdict"] == "pass":
            return None
    except (OSError, ValueError, RuntimeError):
        pass
    return f"! .ovh/packs.lock does not verify. Run {_command(VH, 'pack', 'verify', project.as_posix())}"
