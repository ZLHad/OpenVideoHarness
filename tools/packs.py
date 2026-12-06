"""Content pack roots and name resolution. Importing this module never writes to the pack store."""
import argparse, json, os, re, shutil, stat, subprocess, sys, tempfile
from collections import defaultdict
from functools import lru_cache
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import NamedTuple

import jsonerr
import ovh_filelock
import platform_env
import schemalite
import version

HERE = Path(__file__).resolve().parent
CORE = HERE.parent
BUILTIN = "@core/builtin"
KINDS = ("styles", "components", "recipes", "types", "domains", "sounds", "providers", "taste")
WIRED = ("styles", "components", "recipes", "taste")
OPEN = {"CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "MIT", "Apache-2.0", "BSD-2-Clause",
        "BSD-3-Clause", "OFL-1.1", "ISC"}
NO_CREDITS = {"CC0-1.0", "PRIVATE", "0BSD", "MIT-0", "Unlicense", "WTFPL"}
ID = re.compile(r"@[a-z0-9-]+/[a-z0-9-]+")
MAX_BYTES = 8_000_000
PROG = "pack"


class PackError(ValueError):
    def __init__(self, code, message, rc=1):
        super().__init__(message)
        self.code, self.rc = code, rc


class NameConflict(ValueError):
    """More than one pack has a short name in the first matching layer."""


class Pack(NamedTuple):
    layer: str
    dir: Path
    manifest: dict

    @property
    def id(self):
        return self.manifest["id"]


class Item(NamedTuple):
    pack: str
    tier: str
    layer: str
    root: Path
    name: str
    path: Path

    @property
    def full_name(self):
        return f"{self.pack}:{self.name}"

    @property
    def label(self):
        return self.name if self.pack == BUILTIN else self.full_name

    @property
    def reference(self):
        if self.pack == BUILTIN:
            return self.path.relative_to(CORE).as_posix() if self.path.is_relative_to(CORE) else self.path.as_posix()
        return f"{self.pack}:{self.path.relative_to(self.root.parent).as_posix()}"


def packs_root():
    given = os.environ.get("OVH_PACKS_DIR")
    return (Path(given).expanduser() if given else platform_env.config_dir("ovh") / "packs").resolve()


def project_root(project=None):
    if project is not None:
        return Path(project).expanduser().resolve()
    cwd = Path.cwd()
    return next((p for p in (cwd, *cwd.parents) if (p / "BRIEF.md").is_file() or (p / ".ovh" / "packs").is_dir()), None)


@lru_cache(maxsize=1)
def _schema():
    return schemalite.load(HERE / "schemas" / "pack.schema.json")


@lru_cache(maxsize=1)
def _compatibility():
    return version._table_version("artifacts.json"), version._table_version("commands.json", "interface")


@lru_cache(maxsize=1)
def _spdx_ids():
    lines = (HERE / "schemas" / "spdx-license-ids.txt").read_text(encoding="utf-8").splitlines()
    return {word for line in lines if not line.startswith("#") for word in line.split()}


def _licence_problems(m):
    lic = m["license"]
    if lic == "PRIVATE":
        return [] if m["kinds"] == ["taste"] else ["PRIVATE is only allowed for a taste-only pack"]
    if re.search(r"(?:^|-)(?:NC|ND|noncommercial|noderivatives)(?:-|$)", lic, re.I):
        return [f"{lic}: NC and ND licences are not allowed"]
    if lic not in _spdx_ids():
        return [f"{lic}: expected an SPDX licence identifier"]
    if {"styles", "components", "sounds"}.intersection(m["kinds"]) and lic not in OPEN:
        return [f"{lic}: styles, components and sounds need one of {', '.join(sorted(OPEN))}"]
    return []


def _plain_dir(p):
    return not ovh_filelock.is_reparse_or_symlink(p) and p.is_dir()


def _plain_file(p):
    return not ovh_filelock.is_reparse_or_symlink(p) and p.is_file()


def _relative_file(root, name):
    """A portable file path with no indirection between it and the pack root."""
    rel = PurePosixPath(name)
    if not rel.parts or rel.is_absolute() or PureWindowsPath(name).drive or "\\" in name or ":" in name or ".." in rel.parts:
        return None
    path = root / rel
    for parent in path.parents:
        if parent == root:
            break
        if not _plain_dir(parent):
            return None
    return path if _plain_file(path) else None


def _read_manifest(folder):
    f = folder / "pack.json"
    if not _plain_file(f):
        raise PackError("invalid", "pack.json: expected a regular file")
    if f.stat().st_size > MAX_BYTES:
        raise PackError("invalid", "pack.json: over 8 MB")
    try:
        m = schemalite.load(f)
        bad = schemalite.problems(_schema(), m)
    except (ValueError, RecursionError):
        raise PackError("invalid", "pack.json: expected a UTF-8 JSON manifest") from None
    if bad:
        raise PackError("invalid", "pack.json: " + "\n".join(bad))
    if not ID.fullmatch(m["id"]) or m["id"] == BUILTIN:
        bad.append(f"pack.json: invalid or reserved id {m['id']!r}")
    semver = _schema()["properties"]["pack_version"]["pattern"]
    if not re.fullmatch(semver, m["pack_version"]):
        bad.append("pack.json: pack_version must be a semantic version")
    if len(set(m["kinds"])) != len(m["kinds"]):
        bad.append("pack.json: kinds must be distinct")
    fmt, iface = _compatibility()
    need = m["requires"]
    if need["format"] != fmt:
        bad.append(f"pack requires project format {need['format']}, this Core has {fmt}")
    if iface is None or not 0 <= need["interface"] <= iface:
        bad.append(f"pack requires interface {need['interface']}, this Core has {iface}")
    bad += _licence_problems(m)
    credits = m.get("credits", "CREDITS.md")
    if ("credits" in m or m["license"] not in NO_CREDITS) and (
            PurePosixPath(credits).name != "CREDITS.md" or not _relative_file(folder, credits)):
        bad.append("pack.json: expected CREDITS.md at the pack-relative credits path")
    if bad:
        raise PackError("invalid", "\n".join(bad))
    return m


def _load(folder, layer, pack_id=None, pack_version=None):
    if not _plain_dir(folder):
        return None
    try:
        m = _read_manifest(folder)
    except (PackError, OSError):
        return None
    if pack_id is not None and m["id"] != pack_id or pack_version is not None and m["pack_version"] != pack_version:
        return None
    return Pack(layer, folder, m)


def _dirs(root):
    if _plain_dir(root):
        yield from (d for d in sorted(root.iterdir()) if _plain_dir(d))


def _links(root):
    path = root / "links.json"
    if not path.exists() and not path.is_symlink():
        return {}
    try:
        d = schemalite.load(path) if _plain_file(path) else None
        links = d.get("links") if isinstance(d, dict) and d.get("version") == 1 else None
        if isinstance(links, dict) and all(ID.fullmatch(k) and k != BUILTIN and isinstance(v, str)
                                           and Path(v).is_absolute() for k, v in links.items()):
            return {k: Path(v) for k, v in links.items()}
    except (OSError, ValueError):
        pass
    raise PackError("invalid", f"{path.as_posix()}: expected a version 1 map of pack IDs to absolute folders")


def _write_links(root, links):
    data = {"version": 1, "links": {k: p.as_posix() for k, p in sorted(links.items())}}
    fd, tmp = tempfile.mkstemp(dir=root, prefix=".links-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, root / "links.json")
    finally:
        Path(tmp).unlink(missing_ok=True)


def _semver_key(word):
    # Compare numeric identifiers by length first so arbitrarily long SemVer numbers stay numeric.
    base, _, build = word.partition("+")
    nums, _, prerelease = base.partition("-")
    numeric = lambda n: (len(n), n)  # noqa: E731
    pre = tuple((0, numeric(n)) if n.isdigit() else (1, n) for n in prerelease.split("."))
    return tuple(map(numeric, nums.split("."))), not prerelease, pre, build


def _install_paths(root, only=None):
    semver = _schema()["properties"]["pack_version"]["pattern"]
    for ns in _dirs(root):
        if only and ns.name != only[1:].split("/")[0]:
            continue
        for folder in _dirs(ns):
            slug, sep, ver = folder.name.rpartition("@")
            ident = f"@{ns.name}/{slug}"
            if sep and ID.fullmatch(ident) and re.fullmatch(semver, ver) and (not only or ident == only):
                yield ident, ver, folder


def _installed(root):
    choices = {}
    for ident, ver, folder in _install_paths(root):
        pack = _load(folder, "installed", ident, ver)
        if pack and (ident not in choices or _semver_key(ver) > _semver_key(choices[ident].manifest["pack_version"])):
            choices[ident] = pack
    return [choices[k] for k in sorted(choices)]


def _discovered(project):
    if project is not None and _plain_dir(project / ".ovh"):
        for ns in _dirs(project / ".ovh" / "packs"):
            for folder in _dirs(ns):
                pack = _load(folder, "project", f"@{ns.name}/{folder.name}")
                if pack:
                    yield pack
    root = packs_root()
    for ident, folder in sorted(_links(root).items()):
        pack = _load(folder, "linked", ident)
        if pack:
            yield pack
    yield from _installed(root)


def _builtin_root(kind):
    if kind == "styles":
        return Path(os.environ.get("OVH_STYLES_ROOT") or CORE).resolve() / kind
    if kind == "components":
        return Path(os.environ.get("OVH_COMPONENTS") or CORE / kind).resolve()
    return CORE / kind


def iter_roots(kind, project=None):
    """(pack_id, tier, layer, kind directory), in descending layer order."""
    if kind not in WIRED:
        return
    for pack in _discovered(project_root(project)):
        if kind in pack.manifest["kinds"] and _plain_dir(pack.dir / kind):
            yield pack.id, pack.manifest["tier"], pack.layer, pack.dir / kind
    yield BUILTIN, "verified", "builtin", _builtin_root(kind)


def not_a_recipe(path):
    """Library documentation and templates do not have recipe IDs."""
    return path.stem.isupper() or any(part.startswith("_") for part in path.parts)


def _walk_error(error):
    raise error


def files_under(root):
    """Walk a pack without descending into symlinks or junctions. Also yield the links for validation."""
    for directory, dirs, files in os.walk(root, onerror=_walk_error):
        base = Path(directory)
        keep = []
        for name in sorted(dirs):
            child = base / name
            if ovh_filelock.is_reparse_or_symlink(child):
                yield child
            else:
                keep.append(name)
        dirs[:] = keep
        yield from (base / name for name in sorted(files))


def item_paths(kind, root):
    """The declared kind's name/path pairs, using the same layout for Core and packs."""
    if kind == "styles":
        for d in _dirs(root):
            if not d.name.startswith(("_", ".")) and (_plain_file(d / "STYLE.md") or _plain_file(d / "tokens.json")):
                yield d.name, d
    elif kind == "components":
        for d in _dirs(root):
            if _plain_file(d / "slots.json"):
                yield d.name, d
    elif kind in ("recipes", "taste"):
        if _plain_dir(root):
            for f in sorted(files_under(root)):
                if f.suffix != ".md" or not _plain_file(f):
                    continue
                rel = f.relative_to(root)
                if kind == "taste":
                    yield rel.as_posix(), f
                elif not not_a_recipe(rel):
                    yield f.stem, f
    elif _plain_dir(root):
        for p in sorted(root.iterdir()):
            if not p.name.startswith(("_", ".")) and (_plain_file(p) or _plain_dir(p)):
                yield p.name, p


def item_index(kind, project=None):
    index = defaultdict(list)
    for pack_id, tier, layer, root in iter_roots(kind, project):
        for name, path in item_paths(kind, root):
            index[name].append(Item(pack_id, tier, layer, root, name, path))
    return index


def find(index, name):
    choice, sep, short = name.partition(":")
    matches = index.get(short if sep else name, [])
    if sep:
        matches = [item for item in matches if item.pack == choice]
    if not matches:
        return None
    top = [item for item in matches if item.layer == matches[0].layer]
    if len(top) > 1:
        raise NameConflict(f"{name!r} is ambiguous in the {top[0].layer} layer: " + ", ".join(i.full_name for i in top))
    return top[0]


def resolve(kind, name, project=None):
    """A name's Path, or None. Ambiguous short names raise NameConflict with the qualified names."""
    item = find(item_index(kind, project), name)
    return item.path if item else None


def visible(index):
    """List every highest-layer option and the lower options it shadows."""
    for matches in index.values():
        top = matches[0].layer
        below = [i.full_name for i in matches if i.layer != top]
        yield from ((item, below) for item in matches if item.layer == top)


def documentation(target, project=None):
    pack_id, sep, relative = target.partition(":")
    kind, slash, rel = relative.partition("/")
    if not sep or not slash or kind not in WIRED or not rel.endswith(".md"):
        return None
    for ident, _, _, root in iter_roots(kind, project):
        if ident == pack_id and _plain_dir(root):
            path = _relative_file(root, rel)
            if path is not None:
                return path
    return None


def list_packs(project=None):
    """JSON-ready pack descriptions in layer order, including each pack's shadowed names."""
    project = project_root(project)
    core = Pack("builtin", CORE, {"id": BUILTIN, "pack_version": version.info()["core"] or "0.0.0",
                                  "tier": "verified", "kinds": list(WIRED)})
    rows, items = [], defaultdict(list)
    for pack in [*_discovered(project), core]:
        m = pack.manifest
        row = {"id": pack.id, "version": m["pack_version"], "tier": m["tier"], "layer": pack.layer,
               "dir": pack.dir.as_posix(), "kinds": m["kinds"], "counts": {}, "overrides": [], "conflicts": []}
        rows.append(row)
        for kind in m["kinds"]:
            root = _builtin_root(kind) if pack is core else pack.dir / kind
            names = list(item_paths(kind, root))
            row["counts"][kind] = len(names)
            if kind in WIRED:
                for name, _ in names:
                    items[kind, name].append(row)
    for (kind, name), options in sorted(items.items()):
        top = options[0]["layer"]
        for row in options:
            if row["layer"] != top:
                break
            below = [{"name": f"{x['id']}:{name}", "layer": x["layer"]} for x in options if x["layer"] != top]
            peers = [f"{x['id']}:{name}" for x in options if x["layer"] == top and x is not row]
            if below:
                row["overrides"].append({"kind": kind, "name": name, "items": below})
            if peers:
                row["conflicts"].append({"kind": kind, "name": name, "items": peers})
    return rows


def _files(folder):
    bad, files = [], []
    for f in files_under(folder):
        rel = f.relative_to(folder).as_posix()
        if ovh_filelock.is_reparse_or_symlink(f):
            bad.append(f"{rel}: symbolic links and junctions are not allowed in a pack")
        else:
            st = f.stat()
            if not stat.S_ISREG(st.st_mode):
                bad.append(f"{rel}: expected a regular file")
            elif st.st_size > MAX_BYTES:
                bad.append(f"{rel}: {st.st_size} bytes, over 8 MB")
            else:
                files.append(f)
    return files, bad


def check(folder):
    """Check a local pack and return its manifest and file count. Raises PackError on failure."""
    from pack_check import content_problems

    if not _plain_dir(folder):
        raise PackError("not_found", f"{folder.as_posix()}: expected a local folder")
    m = _read_manifest(folder)
    files, bad = _files(folder)
    if not bad:
        bad = content_problems(folder, m, files)
    if bad:
        raise PackError("invalid", "\n".join(bad))
    return m, len(files)


def _copy_files(folder, stage):
    files, bad = _files(folder)
    if bad:
        raise PackError("invalid", "\n".join(bad))
    stage.mkdir()
    for path in files:
        target = stage / path.relative_to(folder)
        target.parent.mkdir(parents=True, exist_ok=True)
        # The source can change after validation, so open without following links and check the staged copy again.
        with os.fdopen(ovh_filelock.open_nofollow(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0), root=folder), "rb") as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
                raise PackError("invalid", f"{path.as_posix()}: expected a regular file")
            data = f.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise PackError("invalid", f"{path.as_posix()}: over 8 MB")
        target.write_bytes(data)


def _hold(root):
    lock = root / ".packs.lock"
    if ovh_filelock.is_reparse_or_symlink(lock):
        raise PackError("refused", f"{lock.as_posix()}: expected a regular lock file")
    return ovh_filelock.hold(lock)


def _add(folder, link, force):
    m, _ = check(folder)
    folder = folder.resolve()
    root = packs_root()
    ident, ver = m["id"], m["pack_version"]
    ns, slug = ident[1:].split("/")
    dest = root / ns / f"{slug}@{ver}"
    if not link and (dest.is_relative_to(folder) or folder.is_relative_to(dest)):
        raise PackError("refused", "the source and installed pack folders must be separate")
    with _hold(root):
        if link:
            links = _links(root)
            if ident in links and not force:
                raise PackError("exists", f"{ident} is already linked (use --force to replace the link)")
            links[ident] = folder
            _write_links(root, links)
            return ident, ver, "linked", folder
        if ovh_filelock.is_reparse_or_symlink(dest.parent) or ovh_filelock.is_reparse_or_symlink(dest):
            raise PackError("refused", f"{dest.as_posix()}: expected an ordinary install path")
        if dest.exists() and (not dest.is_dir() or not force):
            raise PackError("exists", f"{dest.as_posix()} already exists (use --force to replace an installed folder)")
        dest.parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".pack-", dir=dest.parent) as work:
            stage, previous = Path(work) / "new", Path(work) / "previous"
            _copy_files(folder, stage)
            snapshot, _ = check(stage)
            if (snapshot["id"], snapshot["pack_version"]) != (ident, ver):
                raise PackError("invalid", "pack ID or version changed while copying")
            if dest.exists():
                os.replace(dest, previous)
            try:
                os.replace(stage, dest)
            except BaseException:
                if previous.exists():
                    os.replace(previous, dest)
                raise
        return ident, ver, "installed", dest


def _remove(ident):
    if not ID.fullmatch(ident) or ident == BUILTIN:
        raise PackError("usage", f"expected a removable pack ID (@namespace/slug), got {ident!r}", 2)
    root = packs_root()
    if root.is_dir():
        with _hold(root):
            links = _links(root)
            if ident in links:
                path = links.pop(ident)
                _write_links(root, links)
                return "linked", path
            found = max(_install_paths(root, only=ident), key=lambda entry: _semver_key(entry[1]), default=None)
            if found:
                path = found[2]
                shutil.rmtree(path)
                return "installed", path
    raise PackError("not_found", f"no linked or installed pack {ident}")


def _result(a, record, line):
    if a.json:
        print(json.dumps({"version": 1, "tool": f"{PROG} {a.command}", **record}, ensure_ascii=False, indent=1))
    else:
        print(line)
    return 0


def _run(a):
    if a.command == "list":
        project = project_root(a.project)
        if a.project and not project.is_dir():
            raise PackError("no_project", f"no project folder {project.as_posix()}", 2)
        rows = [p for p in list_packs(project) if a.kind is None or a.kind in p["kinds"]]
        if a.kind:
            for row in rows:
                for key in ("overrides", "conflicts"):
                    row[key] = [item for item in row[key] if item["kind"] == a.kind]
        lines = []
        for p in rows:
            counts = ", ".join(f"{k} {n}" for k, n in p["counts"].items())
            lines.append(f"{p['id']} {p['version']} · {p['tier']} · {p['layer']} · {counts} · {p['dir']}")
            for item in p["overrides"]:
                others = ", ".join(f"{q['name']} ({q['layer']})" for q in item["items"])
                lines.append(f"  {item['kind']}/{item['name']} overrides {others}")
            for item in p["conflicts"]:
                lines.append(f"  {item['kind']}/{item['name']} also in {', '.join(item['items'])}")
        return _result(a, {"packs_root": packs_root().as_posix(), "project": project.as_posix() if project else None,
                           "kind": a.kind, "packs": rows}, "\n".join(lines) or "no matching packs")
    if a.command == "remove":
        layer, path = _remove(a.id)
        return _result(a, {"id": a.id, "layer": layer, "dir": path.as_posix()},
                       f"{'unlinked' if layer == 'linked' else 'removed'} {a.id} · {path.as_posix()}")
    folder = Path(a.dir).expanduser().absolute()
    if a.command == "add":
        ident, ver, layer, path = _add(folder, a.link, a.force)
        return _result(a, {"id": ident, "pack_version": ver, "layer": layer, "dir": path.as_posix()},
                       f"{layer} {ident} {ver} · {path.as_posix()}")
    m, count = check(folder)
    return _result(a, {"dir": folder.resolve().as_posix(), "id": m["id"], "pack_version": m["pack_version"],
                       "tier": m["tier"], "kinds": m["kinds"], "files": count, "verdict": "pass"},
                   f"{m['id']} {m['pack_version']} passes ({count} files)")


def main(argv):
    parser = argparse.ArgumentParser(prog="ovh pack", description="Manage local content packs (docs/packs.md).")
    subs = parser.add_subparsers(dest="command", required=True)
    ls = subs.add_parser("list", help="list packs, their item counts, and overrides")
    ls.add_argument("--kind", choices=KINDS)
    ls.add_argument("--project", metavar="DIR")
    add = subs.add_parser("add", help="check, then install a copy or link a local folder")
    add.add_argument("dir", metavar="DIR")
    add.add_argument("--link", action="store_true")
    add.add_argument("--force", action="store_true")
    remove = subs.add_parser("remove", help="detach a link or remove the active installed version")
    remove.add_argument("id")
    chk = subs.add_parser("check", help="validate a local pack")
    chk.add_argument("dir", metavar="DIR")
    for p in (ls, add, remove, chk):
        p.add_argument("--json", action="store_true", help="write a machine-readable result or error")
    a = parser.parse_args(argv)
    try:
        return _run(a)
    except PackError as e:
        return jsonerr.fail(e.code, f"ovh pack {a.command}: {e}", rc=e.rc)
    except (OSError, RuntimeError, subprocess.SubprocessError) as e:
        return jsonerr.fail("failed", f"ovh pack {a.command}: {e}", rc=1)


if __name__ == "__main__":
    sys.exit(jsonerr.guard(lambda: main(sys.argv[1:])))
