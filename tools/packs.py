"""The pack command: scaffold, inspect, validate, install, link, and remove local content packs."""
import argparse, json, os, re, shlex, shutil, stat, subprocess, sys, tempfile
from collections import defaultdict
from contextlib import ExitStack, suppress
from functools import lru_cache
from pathlib import Path, PurePosixPath

import jsonerr
import ovh_filelock
import pack_roots
import pack_scaffold
import version
import video_types

HERE = Path(__file__).resolve().parent
PRIVATE_KINDS = {"taste", "types", "domains"}
INIT_NO_CREDITS = {"CC0-1.0", "Unlicense", "PRIVATE"}
NO_CREDITS = INIT_NO_CREDITS | {"0BSD", "MIT-0", "WTFPL"}
# A scaffolded style uses tone and a scaffolded recipe lives at the recipes root, both supported since interface 9.
INIT_INTERFACES = {"types": 3, "sounds": 6, "domains": 8, "styles": 9, "recipes": 9}
PROG = "pack"


class PackError(ValueError):
    def __init__(self, code, message, rc=1):
        super().__init__(message)
        self.code, self.rc = code, rc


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
        return ([] if set(m["kinds"]) <= PRIVATE_KINDS
                else ["PRIVATE packs may only declare taste, types and domains"])
    if re.search(r"(?:^|-)(?:NC|ND|noncommercial|noderivatives)(?:-|$)", lic, re.I):
        return [f"{lic}: NC and ND licences are not allowed"]
    if lic not in _spdx_ids():
        return [f"{lic}: expected an SPDX licence identifier"]
    if {"styles", "components", "sounds"}.intersection(m["kinds"]) and lic not in pack_roots.OPEN_LICENSES:
        return [f"{lic}: styles, components and sounds need one of {', '.join(sorted(pack_roots.OPEN_LICENSES))}"]
    return []


def _manifest_problems(folder, m):
    fmt, iface = _compatibility()
    need = m["requires"]
    bad = []
    if need["format"] != fmt:
        bad.append(f"pack requires project format {need['format']}, this Core has {fmt}")
    if iface is None or not 0 <= need["interface"] <= iface:
        bad.append(f"pack requires interface {need['interface']}, this Core has {iface}")
    bad += _licence_problems(m)
    credits = m.get("credits", "CREDITS.md")
    if ("credits" in m or m["license"] not in NO_CREDITS) and (
            PurePosixPath(credits).name != "CREDITS.md" or not pack_roots.relative_file(folder, credits)):
        bad.append("pack.json: expected CREDITS.md at the pack-relative credits path")
    return bad


def list_packs(project=None):
    """Pack descriptions in layer order, plus problems with the store's link map."""
    project = pack_roots.project_root(project)
    root = pack_roots.packs_root()
    problems = []
    try:
        links = pack_roots.read_links(root)
    except ValueError as e:
        links = {}
        problems.append(str(e))
    core = pack_roots.Pack(pack_roots.BUILTIN, "builtin", pack_roots.CORE, version.info()["core"] or "0.0.0",
                           {"tier": "verified", "kinds": list(pack_roots.BUILTIN_KINDS)})
    rows, items = [], defaultdict(list)
    for pack, active in [*pack_roots.discover(project, root, links), (core, True)]:
        m = pack.manifest or {}
        bad = list(pack.problems)
        if m and pack is not core:
            bad += _manifest_problems(pack.dir, m)
        if not active and not bad:
            continue
        row = {"id": pack.id, "version": pack.version, "tier": m.get("tier"), "layer": pack.layer,
               "dir": pack.dir.as_posix(), "kinds": m.get("kinds", []), "counts": {}, "overrides": [],
               "conflicts": [], "problems": bad}
        rows.append(row)
        for kind in row["kinds"]:
            source = pack_roots.builtin_root(kind) if pack is core else pack_roots.kind_root(pack.dir, m, kind)
            if kind == "types" and pack is not core:
                names = [(entry["id"], doc) for entry, doc in video_types.pack_types(source, bad)]
            elif kind == "sounds":
                names = [(sound["id"], path) for sound, path in pack_roots.sound_items(source, bad)]
            else:
                names = list(pack_roots.item_paths(kind, source, builtin=pack is core))
            row["counts"][kind] = len(names)
            if active and kind in pack_roots.WIRED:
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
    return rows, problems


def _files(folder, manifest):
    bad, files = [], []
    for rel, f in sorted(pack_roots.pack_files(folder, manifest).items()):
        if ovh_filelock.is_reparse_or_symlink(f):
            bad.append(f"{rel}: symbolic links and junctions are not allowed in a pack")
        else:
            st = f.stat()
            if not stat.S_ISREG(st.st_mode):
                bad.append(f"{rel}: expected a regular file")
            elif st.st_size > pack_roots.MAX_BYTES:
                bad.append(f"{rel}: {st.st_size} bytes, over 8 MB")
            else:
                files.append(f)
    return files, bad


def check(folder):
    """Check a local pack and return its manifest and file count. Raises PackError on failure."""
    import pack_check

    if not pack_roots.plain_dir(folder):
        raise PackError("not_found", f"{folder.as_posix()}: expected a local folder")
    folder = folder.resolve()
    m = pack_roots.read_manifest(folder)
    bad = _manifest_problems(folder, m)
    if bad:
        raise PackError("invalid", "\n".join(bad))
    files, bad = _files(folder, m)
    if not bad:
        bad = pack_check.content_problems(folder, m, files)
    if bad:
        raise PackError("invalid", "\n".join(bad))
    return m, len(files)


def _install_scaffold(folder, work, files, force):
    """Replace individual starter files and restore the old tree if writing or validation fails."""
    with ExitStack() as restore:
        staged = work / "file"
        for i, (name, content) in enumerate(files.items()):
            target = folder / name
            parent = folder
            for part in Path(name).parts[:-1]:
                parent /= part
                if not os.path.lexists(parent):
                    parent.mkdir()
                    restore.callback(parent.rmdir)
                elif not pack_roots.plain_dir(parent):
                    raise PackError("exists", f"{parent.as_posix()}: expected an ordinary folder")
            staged.write_text(content, encoding="utf-8", newline="\n")
            previous = None
            if os.path.lexists(target):
                if not force or ovh_filelock.is_reparse_or_symlink(target) or not target.is_file():
                    raise PackError("exists", f"{target.as_posix()}: cannot replace this path")
                previous = work / str(i)
                shutil.copy2(target, previous, follow_symlinks=False)
            staged.replace(target)
            if previous is None:
                restore.callback(target.unlink, missing_ok=True)
            else:
                restore.callback(previous.replace, target)
        check(folder)
        restore.pop_all()


def _write_scaffold(folder, files, force):
    exists = PackError("exists", f"{folder.as_posix()} is not empty (use --force to replace starter files)")
    if ovh_filelock.is_reparse_or_symlink(folder):
        raise PackError("exists", f"{folder.as_posix()}: expected an ordinary folder")
    folder = folder.resolve()
    created = False
    try:
        folder.mkdir(parents=True)
        created = True
    except FileExistsError:
        if not pack_roots.plain_dir(folder):
            raise PackError("exists", f"{folder.as_posix()}: expected an ordinary folder") from None
        if not force and any(folder.iterdir()):
            raise exists from None
    try:
        # Reserve the target for one initializer at a time and keep staged files on the target filesystem.
        work = folder / ".pack-init"
        try:
            work.mkdir(mode=0o700)
        except FileExistsError:
            raise PackError("exists", f"{work.as_posix()} already exists") from None
        try:
            if not force and any(p != work for p in folder.iterdir()):
                raise exists
            _install_scaffold(folder, work, files, force)
        finally:
            shutil.rmtree(work)
    except BaseException:
        if created:
            with suppress(OSError):
                folder.rmdir()
        raise
    return folder


def _starter_slug(name, kinds):
    # Pack IDs allow repeated hyphens and names that cannot be used as type, recipe or component paths.
    slug = re.sub(r"-+", "-", name).strip("-")[:64].rstrip("-") or "starter"
    reserved_type = "types" in kinds and slug in {t["num"] for t in video_types.core_types()}
    reserved_component = "components" in kinds and slug == "lib"
    if reserved_type or reserved_component or re.fullmatch(r"con|prn|aux|nul|com[1-9]|lpt[1-9]", slug):
        return f"{slug}-starter"
    return slug


def _init(a, folder):
    ident = a.id
    if not pack_roots.ID.fullmatch(ident) or ident.startswith("@core/"):
        raise PackError("usage", f"--id {ident!r}: expected @scope/name with a scope other than @core", 2)
    name = ident.split("/", 1)[1]
    kinds = list(dict.fromkeys(word.strip() for group in a.kind or ["taste"] for word in group.split(",")))
    unknown = [kind for kind in kinds if kind not in pack_roots.WIRED]
    if unknown:
        available = ", ".join(pack_roots.WIRED)
        raise PackError("usage", f"--kind {unknown[0]!r}: choose from {available}", 2)
    title = a.name.strip() if a.name is not None else (" ".join(name.replace("-", " ").split()).title() or "Starter Pack")
    if not title or len(title.splitlines()) != 1 or re.search(r"[\x00-\x1f\x7f\ud800-\udfff]|<!--|-->", title):
        raise PackError("usage", "--name needs a non-empty line of text", 2)
    license_id = a.license if a.license is not None else ("PRIVATE" if set(kinds) <= PRIVATE_KINDS else "CC0-1.0")
    manifest = {"version": 1, "id": ident, "name": title, "pack_version": "0.1.0", "tier": "draft",
                "kinds": kinds, "license": license_id, "network_at_render": False,
                "requires": {"format": _compatibility()[0], "interface": max(INIT_INTERFACES.get(k, 2) for k in kinds)}}
    if problems := _licence_problems(manifest):
        raise PackError("usage", problems[0], 2)
    files = {}
    if license_id not in INIT_NO_CREDITS:
        manifest["credits"] = "CREDITS.md"
        files["CREDITS.md"] = (f"# Credits\n\nLicense: {license_id}\n\n"
                               "Starter files generated by OpenVideoHarness. Record the authors, sources, "
                               "and required notices for any material you add.\n")
    slug = _starter_slug(name, kinds)
    if a.source is not None:
        if kinds != ["types"]:
            raise PackError("usage", "--from makes a type of a film: use it with --kind types alone", 2)
        import type_from_film
        from projects import Usage, project_dir

        try:
            files.update(type_from_film.files(project_dir(a.source), slug, title, a.name is not None))
        except (Usage, ValueError) as exc:
            raise PackError("no_project", str(exc), 2) from None
    else:
        for kind in kinds:
            files.update(pack_scaffold.files_for(kind, slug, title))
    files["pack.json"] = pack_scaffold.json_text(manifest)
    folder = _write_scaffold(folder, files, a.force)
    path, paths = folder.as_posix(), sorted(files)
    quoted = shlex.quote(path)
    line = "\n".join([f"initialized {ident} · {', '.join(kinds)} · {path}",
                      *(f"  {rel}" for rel in paths),
                      f"  bin/vh pack check {quoted}", f"  bin/vh pack add {quoted} --link"])
    return _result(a, {"dir": path, "id": ident, "name": title, "pack_version": manifest["pack_version"],
                       "tier": manifest["tier"], "kinds": kinds, "license": license_id, "requires": manifest["requires"],
                       "files": paths}, line)


def _copy_files(folder, stage, manifest):
    files, bad = _files(folder, manifest)
    if bad:
        raise PackError("invalid", "\n".join(bad))
    stage.mkdir()
    for kind in manifest["kinds"]:
        root = pack_roots.kind_root(folder, manifest, kind)
        if pack_roots.plain_dir(root):
            (stage / root.relative_to(folder)).mkdir(parents=True, exist_ok=True)
    for path in files:
        target = stage / path.relative_to(folder)
        target.parent.mkdir(parents=True, exist_ok=True)
        # The source can change after validation, so open without following links and check the staged copy again.
        target.write_bytes(pack_roots.read_file(path, root=folder))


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


def _hold(root):
    lock = root / ".packs.lock"
    if ovh_filelock.is_reparse_or_symlink(lock):
        raise PackError("refused", f"{lock.as_posix()}: expected a regular lock file")
    return ovh_filelock.hold(lock)


def _add(folder, link, force):
    m, _ = check(folder)
    folder = folder.resolve()
    root = pack_roots.packs_root()
    ident, ver = m["id"], m["pack_version"]
    ns, slug = ident[1:].split("/")
    dest = root / ns / f"{slug}@{ver}"
    if not link and (dest.is_relative_to(folder) or folder.is_relative_to(dest)):
        raise PackError("refused", "the source and installed pack folders must be separate")
    with _hold(root):
        links = pack_roots.read_links(root)
        if link:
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
            _copy_files(folder, stage, m)
            snapshot, _ = check(stage)
            if snapshot != m:
                raise PackError("invalid", "pack.json changed while copying")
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
    if not pack_roots.ID.fullmatch(ident) or ident == pack_roots.BUILTIN:
        raise PackError("usage", f"expected a removable pack ID (@namespace/slug), got {ident!r}", 2)
    root = pack_roots.packs_root()
    if root.is_dir():
        with _hold(root):
            links = pack_roots.read_links(root)
            paths = [path for _, _, path in pack_roots.install_paths(root, only=ident)]
            if ident in links:
                path = links.pop(ident)
                _write_links(root, links)
                return "linked", [path], bool(paths)
            if paths:
                # Remove the newest last so a failed removal cannot bring an older version back into use.
                for path in reversed(paths):
                    shutil.rmtree(path)
                return "installed", paths, False
    if pack_roots.plain_dir(pack_roots.bundled_root() / ident[1:]):
        raise PackError("refused", f"{ident} is bundled with Core and is read-only")
    raise PackError("not_found", f"no linked or installed pack {ident}")


def _result(a, record, line, rc=0):
    if a.json:
        print(json.dumps({"version": 1, "tool": f"{PROG} {a.command}", **record}, ensure_ascii=False, indent=1))
    else:
        print(line)
    return rc


def _verify(a):
    import packs_lock
    from projects import project_dir, Usage

    try:
        project = project_dir(a.project)
    except (Usage, RuntimeError, ValueError) as e:
        raise PackError("no_project", str(e), 2) from None
    if not ((project / "BRIEF.md").is_file() or os.path.lexists(project / packs_lock.LOCK)):
        raise PackError("no_project", f"{project.as_posix()} is not a project folder", 2)
    report = packs_lock.verify(project)
    lines = [f"pack verify: {project.as_posix()} · " + (report["verdict"] if report["lock"] else "no .ovh/packs.lock")]
    rows = [(f"{row['id']} {row['locked']['pack_version']} ({', '.join(row['used_for'])})", row["differences"])
            for row in report["packs"]]
    if hf := report["engines"].get("hyperframes"):
        rows.append((f"HyperFrames {hf['locked']['version']} ({hf['locked']['mode']})", hf["differences"]))
    for label, differences in rows:
        lines.append(f"  {label} · {'differs' if differences else 'matches'}")
        for issue in differences:
            lines.append(f"    {issue['message']} Run {issue['fix']}")
    for issue in report["problems"]:
        lines.append(f"  {issue['message']} Run {issue['fix']}")
    return _result(a, report, "\n".join(lines), int(report["verdict"] == "fail"))


def _run(a):
    if a.command == "verify":
        return _verify(a)
    if a.command == "list":
        project = pack_roots.project_root(a.project)
        if a.project and not project.is_dir():
            raise PackError("no_project", f"no project folder {project.as_posix()}", 2)
        rows, problems = list_packs(project)
        if a.kind:
            rows = [p for p in rows if a.kind in p["kinds"] or (not p["kinds"] and p["problems"])]
            for row in rows:
                for key in ("overrides", "conflicts"):
                    row[key] = [item for item in row[key] if item["kind"] == a.kind]
        lines = [f"linked · {problem}" for problem in problems]
        for p in rows:
            counts = ", ".join(f"{k} {n}" for k, n in p["counts"].items())
            label = " ".join(part for part in (p["id"], p["version"]) if part)
            details = [label, p["tier"], p["layer"], counts, p["dir"], *p["problems"]]
            lines.append(" · ".join(part for part in details if part))
            for item in p["overrides"]:
                others = ", ".join(f"{q['name']} ({q['layer']})" for q in item["items"])
                lines.append(f"  {item['kind']}/{item['name']} overrides {others}")
            for item in p["conflicts"]:
                lines.append(f"  {item['kind']}/{item['name']} also in {', '.join(item['items'])}")
        return _result(a, {"packs_root": pack_roots.packs_root().as_posix(), "project": project.as_posix() if project else None,
                           "kind": a.kind, "packs": rows, "problems": problems}, "\n".join(lines) or "no matching packs")
    if a.command == "remove":
        layer, paths, installed_remaining = _remove(a.id)
        dirs = [path.as_posix() for path in paths]
        if layer == "linked":
            remaining = "installed copies remain" if installed_remaining else "no installed copies remain"
            line = f"unlinked {a.id} · {dirs[0]} · {remaining}"
        else:
            line = f"removed {a.id} · " + " · ".join(dirs)
        return _result(a, {"id": a.id, "layer": layer, "dir": dirs[0], "dirs": dirs,
                           "installed_remaining": installed_remaining}, line)
    folder = Path(a.dir).expanduser().absolute()
    if a.command == "init":
        return _init(a, folder)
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
    ls = subs.add_parser("list", help="list packs, their item counts, overrides, and problems")
    ls.add_argument("--kind", choices=pack_roots.KINDS)
    ls.add_argument("--project", metavar="DIR")
    init = subs.add_parser("init", help="create a manifest and valid starter files for a local pack")
    init.add_argument("dir", metavar="DIR")
    init.add_argument("--id", required=True, metavar="@scope/name")
    init.add_argument("--kind", action="append", metavar="KIND[,KIND...]",
                      help=f"repeat or separate with commas (default: taste). Kinds: {', '.join(pack_roots.WIRED)}")
    init.add_argument("--name", metavar="TITLE", help="pack title (default: derived from the ID)")
    init.add_argument("--license", help="SPDX license ID or PRIVATE (default depends on kinds)")
    init.add_argument("--from", dest="source", metavar="PROJECT",
                      help="with --kind types: start the type from a film you made (its spec, skeleton, looks and lessons)")
    init.add_argument("--force", action="store_true", help="allow replacing starter files in a non-empty directory")
    add = subs.add_parser("add", help="check, then install a copy or link a local folder")
    add.add_argument("dir", metavar="DIR")
    add.add_argument("--link", action="store_true")
    add.add_argument("--force", action="store_true")
    remove = subs.add_parser("remove", help="detach a link or uninstall all installed versions of the ID")
    remove.add_argument("id")
    chk = subs.add_parser("check", help="validate a local pack")
    chk.add_argument("dir", metavar="DIR")
    verify = subs.add_parser("verify", help="compare a project's lock with the packs and engine that resolve now")
    verify.add_argument("project", metavar="PROJECT")
    for p in (ls, init, add, remove, chk, verify):
        p.add_argument("--json", action="store_true", help="write a machine-readable result or error")
    a = parser.parse_args(argv)
    try:
        return _run(a)
    except PackError as e:
        return jsonerr.fail(e.code, f"ovh pack {a.command}: {e}", rc=e.rc)
    except ValueError as e:
        return jsonerr.fail("invalid", f"ovh pack {a.command}: {e}", rc=1)
    except (OSError, RuntimeError, subprocess.SubprocessError) as e:
        return jsonerr.fail("failed", f"ovh pack {a.command}: {e}", rc=1)


if __name__ == "__main__":
    sys.exit(jsonerr.guard(lambda: main(sys.argv[1:])))
