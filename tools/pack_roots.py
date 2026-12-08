"""Read-only discovery and name resolution for local content packs."""
import json, os, re, stat, sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import NamedTuple, Optional

import ovh_filelock
import platform_env
import schemalite

HERE = Path(__file__).resolve().parent
CORE = HERE.parent
BUILTIN = "@core/builtin"
KINDS = ("styles", "components", "recipes", "types", "domains", "sounds", "providers", "taste")
BUILTIN_KINDS = ("styles", "components", "recipes", "types", "taste")
WIRED = (*BUILTIN_KINDS, "sounds", "domains")
OPEN_LICENSES = {"CC0-1.0", "CC-BY-4.0", "CC-BY-SA-4.0", "MIT", "Apache-2.0", "BSD-2-Clause",
                 "BSD-3-Clause", "OFL-1.1", "ISC"}
ID = re.compile(r"@[a-z0-9-]+/[a-z0-9-]+")
SOUND_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
MAX_BYTES = 8_000_000
LOCK_PATH = Path(".ovh/packs.lock")
_warned_links = False


class NameConflict(ValueError):
    """More than one pack has a short name in the first matching layer."""


class Pack(NamedTuple):
    id: str
    layer: str
    dir: Path
    version: Optional[str]
    manifest: Optional[dict]
    problems: tuple[str, ...] = ()


class Item(NamedTuple):
    pack: str
    tier: str
    layer: str
    root: Path
    name: str
    path: Path
    kind: str
    pack_dir: Path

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
        return f"{self.pack}:{self.kind}/{self.path.relative_to(self.root).as_posix()}"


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


def plain_dir(p):
    return not ovh_filelock.is_reparse_or_symlink(p) and p.is_dir()


def _plain_file(p):
    return not ovh_filelock.is_reparse_or_symlink(p) and p.is_file()


def _plain_parts(root, parts):
    for part in parts:
        root /= part
        if not plain_dir(root):
            return False
    return True


def relative_file(root, name):
    """A portable file path with no indirection between it and the pack root."""
    rel = PurePosixPath(name)
    if not rel.parts or rel.is_absolute() or PureWindowsPath(name).drive or "\\" in name or ":" in name or ".." in rel.parts:
        return None
    if not _plain_parts(root, rel.parts[:-1]):
        return None
    path = root / rel
    return path if _plain_file(path) else None


def read_file(path, *, root):
    """Read a bounded regular file without following links inside the pack."""
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(ovh_filelock.open_nofollow(path, flags, root=root), "rb") as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode):
            raise ValueError(f"{path.as_posix()}: expected a regular file")
        data = f.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError(f"{path.as_posix()}: over 8 MB")
    return data


@lru_cache(maxsize=None)
def _content_schema(name):
    return schemalite.load(HERE / "schemas" / name)


def read_lock(project):
    """Read a project's lock, or None if absent. An invalid lock supplies no pins."""
    path = project / LOCK_PATH
    try:
        data = read_file(path, root=project)
        record = json.loads(data.decode("utf-8"))
    except (FileNotFoundError, NotADirectoryError):
        return None
    except (ValueError, RecursionError) as e:
        raise ValueError(f"{path.as_posix()}: {e}") from None
    bad = schemalite.problems(_content_schema("packs-lock.schema.json"), record)
    if bad:
        raise ValueError(f"{path.as_posix()}: {bad[0]}")
    if any(not pack["used_for"] for pack in record["packs"]):
        raise ValueError(f"{path.as_posix()}: every pack must name a use")
    return record


def read_json(path, schema, definition, *, root=None):
    """Read one schema definition, with the pack's file constraints when it has a root."""
    try:
        data = read_file(path, root=root) if root is not None else path.read_bytes()
        value = json.loads(data.decode("utf-8"))
    except (UnicodeError, RecursionError, json.JSONDecodeError):
        raise ValueError("expected UTF-8 JSON") from None
    shape = {"$ref": f"#/$defs/{definition}", "$defs": _content_schema(schema)["$defs"]}
    bad = schemalite.problems(shape, value)
    if bad:
        raise ValueError("\n".join(bad))
    return value


@lru_cache(maxsize=1)
def builtin_types():
    root = builtin_root("types")
    catalog = read_json(root / "types.json", "types.schema.json", "catalog")
    if not catalog["types"]:
        raise ValueError("video-types/types.json: expected a nonempty types array")
    return catalog["types"]


def kind_root(folder, manifest, kind):
    return folder / PurePosixPath(manifest.get("layout", {}).get(kind, kind))


def _layout_problems(folder, manifest):
    layout = manifest.get("layout", {})
    if not layout:
        return []
    declared = set(manifest["kinds"])
    bad = [f"pack.json: layout has unknown kind {kind!r}" for kind in layout if kind not in KINDS]
    if bad:
        return bad
    paths, dirs = {}, {}
    base = folder.resolve()
    for kind in dict.fromkeys([*manifest["kinds"], *layout]):
        root = kind_root(folder, manifest, kind)
        parts = root.relative_to(folder).parts
        if not parts:
            bad.append(f"pack.json: layout.{kind}: expected a folder below the pack root")
            continue
        other = paths.setdefault(root, kind)
        if kind in declared and _plain_parts(folder, parts):
            resolved = root.resolve()
            if resolved == base or not resolved.is_relative_to(base):
                bad.append(f"pack.json: layout.{kind}: expected a folder below the pack root")
                continue
            # Case variants can name the same directory on a case-insensitive filesystem.
            st = root.stat()
            owner = dirs.setdefault((st.st_dev, st.st_ino), kind)
            other = owner if owner != kind else other
        elif kind in declared and kind in layout:
            bad.append(f"pack.json: layout.{kind}: expected an existing folder without symbolic links or junctions: {layout[kind]!r}")
        if other != kind:
            bad.append(f"pack.json: {other} and {kind} use the same folder: {root.relative_to(folder).as_posix()}")
    return bad


def manifest_snapshot(folder):
    """Read the validated manifest and its original bytes."""
    if not plain_dir(folder):
        raise ValueError(f"{folder.as_posix()}: expected an ordinary pack folder")
    f = folder / "pack.json"
    if not _plain_file(f):
        raise ValueError("pack.json: expected a regular file")
    data = read_file(f, root=folder)
    try:
        m = json.loads(data.decode("utf-8"))
        bad = schemalite.problems(_schema(), m)
    except (ValueError, RecursionError):
        raise ValueError("pack.json: expected a UTF-8 JSON manifest") from None
    if bad:
        raise ValueError("\n".join(f"pack.json: {problem}" for problem in bad))
    if not ID.fullmatch(m["id"]) or m["id"] == BUILTIN:
        bad.append(f"pack.json: invalid or reserved id {m['id']!r}")
    semver = _schema()["properties"]["pack_version"]["pattern"]
    if not re.fullmatch(semver, m["pack_version"]):
        bad.append("pack.json: pack_version must be a semantic version")
    if len(set(m["kinds"])) != len(m["kinds"]):
        bad.append("pack.json: kinds must be distinct")
    bad += _layout_problems(folder, m)
    if bad:
        raise ValueError("\n".join(bad))
    return m, data


def read_manifest(folder):
    return manifest_snapshot(folder)[0]


def _load(folder, layer, pack_id, installed_version=None):
    try:
        if not plain_dir(folder):
            raise ValueError("expected an ordinary pack folder")
        m = read_manifest(folder)
        if m["id"] != pack_id:
            raise ValueError(f"pack.json: expected id {pack_id!r}, found {m['id']!r}")
        if installed_version is not None and m["pack_version"] != installed_version:
            raise ValueError(f"pack.json: expected pack_version {installed_version!r}, found {m['pack_version']!r}")
    except (ValueError, OSError) as e:
        return Pack(pack_id, layer, folder, installed_version, None, tuple(str(e).splitlines()))
    return Pack(pack_id, layer, folder, m["pack_version"], m)


def _dirs(root):
    if plain_dir(root):
        yield from (d for d in sorted(root.iterdir()) if plain_dir(d))


def read_links(root):
    """Read the link map, raising ValueError if it needs repair."""
    path = root / "links.json"
    try:
        path.lstat()
        d = schemalite.load(path) if _plain_file(path) else None
        ver = d.get("version") if isinstance(d, dict) else None
        links = d.get("links") if ver == 1 and ver is not True else None
        if isinstance(links, dict) and all(ID.fullmatch(k) and k != BUILTIN and isinstance(v, str)
                                           and Path(v).is_absolute() for k, v in links.items()):
            return {k: Path(v) for k, v in links.items()}
    except (FileNotFoundError, NotADirectoryError):
        return {}
    except (OSError, ValueError, RecursionError):
        pass
    raise ValueError(f"{path.as_posix()}: expected a version 1 map of pack IDs to absolute folders. Fix this file.")


def _resolver_links(root):
    global _warned_links
    try:
        return read_links(root)
    except ValueError as e:
        if not _warned_links:
            _warned_links = True
            print("ovh packs: " + " ".join(str(e).splitlines()), file=sys.stderr)
        return {}


def _semver_key(word):
    # Compare numeric identifiers by length first so arbitrarily long SemVer numbers stay numeric.
    base, _, build = word.partition("+")
    nums, _, prerelease = base.partition("-")
    numeric = lambda n: (len(n), n)  # noqa: E731
    pre = tuple((0, numeric(n)) if n.isdigit() else (1, n) for n in prerelease.split("."))
    return tuple(map(numeric, nums.split("."))), not prerelease, pre, build


def install_paths(root, only=None):
    """Installed folders by ID, with versions newest first even when a manifest is broken."""
    semver = _schema()["properties"]["pack_version"]["pattern"]
    versions = defaultdict(list)
    for ns in _dirs(root):
        if only and ns.name != only[1:].split("/")[0]:
            continue
        for folder in _dirs(ns):
            slug, sep, ver = folder.name.rpartition("@")
            ident = f"@{ns.name}/{slug}"
            if sep and ID.fullmatch(ident) and re.fullmatch(semver, ver) and (not only or ident == only):
                versions[ident].append((ver, folder))
    for ident, folders in sorted(versions.items()):
        for ver, folder in sorted(folders, key=lambda pair: _semver_key(pair[0]), reverse=True):
            yield ident, ver, folder


def _directory_packs(root, layer):
    for ns in _dirs(root):
        for folder in _dirs(ns):
            ident = f"@{ns.name}/{folder.name}"
            if ID.fullmatch(ident):
                pack = _load(folder, layer, ident)
                yield pack, pack.manifest is not None


def bundled_root():
    return CORE / "packs"


def discover(project, root, links):
    """Yield (pack, active) in layer order, including broken and older installed packs."""
    if project is not None and plain_dir(project / ".ovh"):
        yield from _directory_packs(project / ".ovh" / "packs", "project")
    for ident, folder in sorted(links.items()):
        pack = _load(folder, "linked", ident)
        yield pack, pack.manifest is not None
    pins = defaultdict(set)
    if project is not None:
        try:
            lock = read_lock(project)
        except (OSError, ValueError):
            lock = None  # pack verify reports this; ordinary resolution can still proceed
        if lock:
            for pack in lock["packs"]:
                if pack["layer"] != "bundled":
                    pins[pack["id"]].add(pack["pack_version"])
    paths = install_paths(root)
    if pins:
        # Stable sort within each ID: keep SemVer order among pins and among the fallback versions.
        paths = sorted(paths, key=lambda p: (p[0], p[1] not in pins.get(p[0], ())))
    chosen = set()
    for ident, ver, folder in paths:
        pack = _load(folder, "installed", ident, ver)
        active = pack.manifest is not None and ident not in chosen
        if active:
            chosen.add(ident)
        yield pack, active
    yield from _directory_packs(bundled_root(), "bundled")


def builtin_root(kind):
    if kind == "styles":
        return Path(os.environ.get("OVH_STYLES_ROOT") or CORE).resolve() / kind
    if kind == "components":
        return Path(os.environ.get("OVH_COMPONENTS") or CORE / kind).resolve()
    if kind == "types":
        return CORE / "video-types"
    return CORE / kind


def iter_sources(kind, project=None):
    """(pack ID, tier, layer, kind directory, pack directory), in descending layer order."""
    if kind not in WIRED:
        return
    root = packs_root()
    for pack, active in discover(project_root(project), root, _resolver_links(root)):
        if active and kind in pack.manifest["kinds"]:
            source = kind_root(pack.dir, pack.manifest, kind)
            if plain_dir(source):
                yield pack.id, pack.manifest["tier"], pack.layer, source, pack.dir
    if kind in BUILTIN_KINDS:
        yield BUILTIN, "verified", "builtin", builtin_root(kind), CORE


def iter_roots(kind, project=None):
    """(pack ID, tier, layer, kind directory), in descending layer order."""
    for ident, tier, layer, root, _ in iter_sources(kind, project):
        yield ident, tier, layer, root


def not_a_recipe(path):
    """Library documentation and templates do not have recipe IDs."""
    return path.stem.isupper() or any(part.startswith("_") for part in path.parts)


def _walk_error(error):
    raise error


def files_under(root):
    """Walk a directory without descending into symlinks or junctions. Yield links for validation."""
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


def pack_files(folder, manifest):
    """The files declared by the manifest, including any links for validation."""
    paths = {"pack.json": folder / "pack.json"}
    credits = folder / "CREDITS.md"
    if "credits" in manifest:
        credits = relative_file(folder, manifest["credits"])
        if credits is None or credits.name != "CREDITS.md":
            raise ValueError("pack.json: expected CREDITS.md at the pack-relative credits path")
    if os.path.lexists(credits) and not plain_dir(credits):
        paths[credits.relative_to(folder).as_posix()] = credits
    licenses = folder / "LICENSES"
    if ovh_filelock.is_reparse_or_symlink(licenses):
        paths["LICENSES"] = licenses
    elif plain_dir(licenses):
        paths.update((f.relative_to(folder).as_posix(), f) for f in files_under(licenses))
    for kind in manifest["kinds"]:
        root = kind_root(folder, manifest, kind)
        if ovh_filelock.is_reparse_or_symlink(root):
            paths[root.relative_to(folder).as_posix()] = root
        elif _plain_parts(folder, root.relative_to(folder).parts):
            paths.update((f.relative_to(folder).as_posix(), f) for f in files_under(root))
        elif kind in manifest.get("layout", {}):
            raise ValueError(f"{root.as_posix()}: mapped {kind} folder changed while reading the pack")
    return paths


def sound_items(root, problems=None):
    """Read the declared recordings and their paths, without probing or decoding audio."""
    path = root / "index.json"
    bad = [] if problems is None else problems
    try:
        rows = read_json(path, "sounds-index.schema.json", "index", root=root)["sounds"]
    except (OSError, ValueError) as e:
        bad.extend(f"{path.as_posix()}: {line}" for line in str(e).splitlines())
        return
    seen = set()
    for row in rows:
        ident, file = row["id"], row["file"]
        audio = relative_file(root, file) if file != "index.json" and PurePosixPath(file).as_posix() == file else None
        if not SOUND_ID.fullmatch(ident):
            issue = "expected a lower-case sound slug"
        elif ident in seen:
            issue = "duplicate sound ID"
        elif audio is None:
            issue = f"expected a regular sound file at {file!r} within the sounds folder"
        elif not (0 < row["duration"] < float("inf") and 0 <= row["hit"] <= row["duration"]):
            issue = "expected a positive duration and a hit between zero and duration"
        elif row["license"] not in OPEN_LICENSES:
            issue = f"{row['license']}: sound license must be one of {', '.join(sorted(OPEN_LICENSES))}"
        else:
            yield row, audio
            issue = None
        seen.add(ident)
        if issue:
            bad.append(f"{path.as_posix()}: {ident}: {issue}")


def item_paths(kind, root, *, builtin=False):
    """The declared kind's name/path pairs, using the same layout for Core and packs."""
    if kind == "styles":
        for d in _dirs(root):
            if not d.name.startswith(("_", ".")) and (_plain_file(d / "STYLE.md") or _plain_file(d / "tokens.json")):
                yield d.name, d
    elif kind == "components":
        for d in _dirs(root):
            if _plain_file(d / "slots.json"):
                yield d.name, d
    elif kind == "types":
        if builtin:
            for entry in builtin_types():
                yield entry["id"], CORE / entry["doc"]
        else:
            for d in _dirs(root):
                if not d.name.startswith(("_", ".")):
                    yield d.name, d / "TYPE.md"
    elif kind in ("recipes", "taste", "domains"):
        if plain_dir(root):
            for f in sorted(files_under(root)):
                if f.suffix != ".md" or not _plain_file(f):
                    continue
                rel = f.relative_to(root)
                if kind in ("taste", "domains"):
                    yield rel.as_posix(), f
                elif not not_a_recipe(rel):
                    yield f.stem, f
    elif kind == "sounds":
        for sound, path in sound_items(root):
            yield sound["id"], path
    elif plain_dir(root):
        for p in sorted(root.iterdir()):
            if not p.name.startswith(("_", ".")) and (_plain_file(p) or plain_dir(p)):
                yield p.name, p


def item_index(kind, project=None):
    index = defaultdict(list)
    for pack_id, tier, layer, root, folder in iter_sources(kind, project):
        for name, path in item_paths(kind, root, builtin=pack_id == BUILTIN):
            index[name].append(Item(pack_id, tier, layer, root, name, path, kind, folder))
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
        if ident == pack_id and plain_dir(root):
            path = relative_file(root, rel)
            if path is not None:
                return path
    return None
