"""Pack precedence, local storage, validation, and discovery through the native Python entry point."""
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import redirect_stderr
from pathlib import Path, PureWindowsPath
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
import pack_roots  # noqa: E402
import packs  # noqa: E402
import packs_lock  # noqa: E402
import procutil  # noqa: E402
import schemalite  # noqa: E402

BASE_STYLE = "swiss-grid-type"
STYLE = "pack-portable-style"
COMPONENT = "pack-portable-component"
RECIPE = "pack-portable-recipe"
PACK = "@examples/portable"
UNSUPPORTED_INTERFACE = packs._compatibility()[1] + 1


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def manifest(folder, pack_id=PACK, kinds=("taste",), license_id="CC0-1.0", **fields):
    doc = {"version": 1, "id": pack_id, "name": "Portable pack", "pack_version": "1.0.0",
           "tier": "community", "kinds": list(kinds), "license": license_id,
           "requires": {"format": 1, "interface": 2}, "network_at_render": False, **fields}
    write(folder / "pack.json", json.dumps(doc))
    return folder


def style(folder, name=STYLE, *, directory="styles"):
    path = folder / directory / name
    tokens = schemalite.load(ROOT / "styles" / BASE_STYLE / "tokens.json")
    tokens.pop("swatch", None)
    tokens.update(slug=name, name={"zh": "便携风格", "en": "Portable pack style"})
    write(path / "tokens.json", json.dumps(tokens, ensure_ascii=False))
    write(path / "STYLE.md", f"# 便携风格 · {name}\n\n## 画面\n\nGrid lines trace a moving square.\n")
    write(path / "swatch.js", "export function renderAt(t) { return t; }\n")
    return path


def component(folder, *, directory="components"):
    path = folder / directory / COMPONENT
    slots = {"version": 1, "name": COMPONENT, "summary": "Scales a square along the diagonal.", "painters": ["canvas"],
             "slots": [{"name": "scale", "type": "number", "default": 1, "text": "Square scale."}]}
    write(path / "slots.json", json.dumps(slots))
    write(path / "component.js", 'import { clamp } from "../lib/core.js";\n'
          "export const defaults = { scale: 1 };\n"
          "export function state(t) { return clamp(t, 0, 1); }\n"
          "export function canvas() {}\n")
    write(path / "sample" / "swatch.js", "export function renderAt(t) { return t; }\n")
    write(path / "sample" / "tokens.json", "{}")
    return path / "component.js"


def run(*args, rc=0, cwd=ROOT, entry="cli"):
    launch = [os.environ.get("VH_BASH", "bash"), str(ROOT / "bin/vh")] if entry == "vh" else [sys.executable, str(ROOT / "tools" / f"{entry}.py")]
    r = subprocess.run([*launch, *map(str, args)], cwd=cwd, capture_output=True,
                       encoding="utf-8", timeout=60, stdin=subprocess.DEVNULL)
    assert r.returncode == rc, f"{args}: exit {r.returncode}, wanted {rc}\n{r.stdout}\n{r.stderr}"
    return r


def record(*args, **kw):
    return json.loads(run(*args, "--json", **kw).stdout)


def pack_record(*args, **kw):
    return record("pack", *args, **kw)


def bad_check(path, message):
    doc = pack_record("check", path, rc=1)
    assert not schemalite.problems(schemalite.load(ROOT / "tools/schemas/output/error.schema.json"), doc), doc
    assert message in doc["error"]["message"], doc


def directory_link(path, target):
    if os.name == "nt":
        result = subprocess.run([procutil.win_system_exe("cmd.exe"), "/c", "mklink", "/J", str(path), str(target)],
                                capture_output=True, text=True, timeout=10)
        assert result.returncode == 0, result.stderr
    else:
        path.symlink_to(target)


def check_scaffolds(tmp):
    schema = schemalite.load(ROOT / "tools/schemas/output/pack-init.schema.json")
    node = shutil.which("node")

    def expected_starters(slug):
        return {
            "taste": ["taste/notes.md"],
            "domains": ["domains/guidelines.md"],
            "types": [f"types/{slug}/type.json", f"types/{slug}/TYPE.md"],
            "styles": [f"styles/{slug}/tokens.json", f"styles/{slug}/STYLE.md", f"styles/{slug}/swatch.js"],
            "recipes": [f"recipes/{slug}.md"],
            "components": [f"components/{slug}/{f}" for f in ("slots.json", "component.js", "sample/swatch.js", "sample/tokens.json")],
            "sounds": ["sounds/index.json"],
        }

    def check_and_link(folder, result, slug, kinds, license_id, interface, name=None):
        assert not schemalite.problems(schema, result) and not schemalite.undeclared(schema, result), result
        m = pack_roots.read_manifest(folder)
        assert result["dir"] == folder.as_posix() and result["tool"] == "pack init", result
        for key in ("id", "name", "pack_version", "tier", "kinds", "license", "requires"):
            assert m[key] == result[key], (key, m, result)
        assert m["name"] == (name or slug.replace("-", " ").title()), m
        assert m["kinds"] == kinds and m["license"] == license_id and m["tier"] == "draft", m
        assert m["requires"] == {"format": 1, "interface": interface} and not m["network_at_render"], m
        expected = expected_starters(slug)
        files = {"pack.json", *(rel for kind in kinds for rel in expected[kind])}
        if license_id not in ("CC0-1.0", "PRIVATE", "Unlicense"):
            assert m["credits"] == "CREDITS.md" and license_id in (folder / "CREDITS.md").read_text(encoding="utf-8")
            files.add("CREDITS.md")
        else:
            assert "credits" not in m, m
        assert sorted(files) == result["files"], result
        assert {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()} == files
        assert not (folder / ".pack-init").exists()
        for path in sorted(files):
            if path.endswith(".js"):
                js = subprocess.run([node, "--input-type=module", "--check"], input=(folder / path).read_bytes(),
                                    capture_output=True, timeout=10)
                assert js.returncode == 0, (path, js.stderr)
        checked = pack_record("check", folder)
        assert checked["verdict"] == "pass" and checked["files"] == len(files), checked
        linked = pack_record("add", folder, "--link")
        assert linked["layer"] == "linked" and linked["dir"] == result["dir"] and linked["id"] == m["id"], linked

    cases = {"taste": ("PRIVATE", 2), "domains": ("PRIVATE", 8), "types": ("PRIVATE", 3),
             "styles": ("CC0-1.0", 9), "recipes": ("CC0-1.0", 9), "components": ("CC0-1.0", 2),
             "sounds": ("CC0-1.0", 6)}
    for kind, (license_id, interface) in cases.items():
        slug = f"starter-{kind}"
        folder = tmp / slug
        result = pack_record("init", folder, "--id", f"@examples/{slug}", "--kind", kind)
        check_and_link(folder, result, slug, [kind], license_id, interface)

    combo = tmp / "starter with 空格"
    name = '图解 "笔记" #1'
    kinds = ["types", "styles", "recipes", "taste", "components", "domains", "sounds"]
    result = pack_record("init", combo, "--id", "@examples/starter-all", "--kind", "types,styles,recipes",
                         "--kind", "taste, types, components", "--kind", "domains,sounds", "--name", name, "--license", "MIT")
    check_and_link(combo, result, "starter-all", kinds, "MIT", 9, name)
    style_ref = "@examples/starter-all:starter-all"
    style = record("style", "check", style_ref, "--meta")["styles"][0]
    assert style["pack"] == result["id"], style
    assert any(s["slug"] == "starter-all" and s["tags"]["tone"] == "trust" and s["pack"] == result["id"]
               for s in record("style", "list", "--tone", "trust")["styles"])
    assert "✓" in run("recipes", "check", style_ref).stdout
    assert "逐步显现" in run("recipes", "show", style_ref).stdout

    notes = tmp / "notes"
    result = pack_record("init", notes, "--id", "@examples/notes", "--kind", "taste,types,domains")
    check_and_link(notes, result, "notes", ["taste", "types", "domains"], "PRIVATE", 8)
    reserved = tmp / "reserved"
    result = pack_record("init", reserved, "--id", "@examples/--01--", "--kind", "types,recipes", "--license", "Unlicense")
    check_and_link(reserved, result, "01-starter", ["types", "recipes"], "Unlicense", 9, "01")


def check_scaffold_refusals(tmp):
    folder = tmp / "scaffold errs"
    folder.mkdir()
    ident = "@examples/default-pack"
    init = ("init", folder, "--id", ident)
    said = run("pack", *init).stdout
    assert all(word in said for word in (ident, "taste", folder.as_posix(), "pack.json", "taste/notes.md",
                                         "bin/vh pack check", "bin/vh pack add", "--link")), said
    assert pack_roots.read_manifest(folder)["license"] == "PRIVATE"
    keep = write(folder / "keep.txt", "personal note")
    starter = write(folder / "taste" / "notes.md", "custom draft")
    before = (folder / "pack.json").read_bytes()
    error = pack_record(*init, rc=1)["error"]
    assert error["code"] == "exists" and "--force" in error["message"], error
    assert starter.read_text(encoding="utf-8") == "custom draft" and (folder / "pack.json").read_bytes() == before
    force = pack_record(*init, "--force")
    assert force["name"] == "Default Pack" and force["files"] == ["pack.json", "taste/notes.md"], force
    assert starter.read_text(encoding="utf-8") != "custom draft" and keep.read_text(encoding="utf-8") == "personal note"
    assert pack_record("check", folder)["verdict"] == "pass"
    pack_record("add", folder, "--link")
    # If an existing extra makes the new manifest invalid, the old pack is restored.
    extra = write(folder / "sounds" / "unlisted.wav", "Unlisted existing file")
    error = pack_record(*init, "--force", "--kind", "sounds", rc=1)["error"]
    assert error["code"] == "invalid" and "not listed in the sounds index" in error["message"], error
    assert (folder / "pack.json").read_bytes() == before and not extra.with_name("index.json").exists()
    assert extra.read_text(encoding="utf-8") == "Unlisted existing file" and not (folder / ".pack-init").exists()

    outside = write(tmp / "outside scaffold", "Unchanged")
    directory_link(folder / "domains", outside.parent)
    error = pack_record(*init, "--force", "--kind", "domains,taste", rc=1)["error"]
    assert error["code"] == "exists" and "ordinary folder" in error["message"], error
    assert outside.read_text(encoding="utf-8") == "Unchanged" and not (outside.parent / "guidelines.md").exists()
    assert (folder / "pack.json").read_bytes() == before and not (folder / ".pack-init").exists()

    missing = tmp / "unwritten" / "pack"
    invalid = [
        ("--id", ident[1:]), ("--id", "@Upper/name"), ("--id", "@scope/a_b"), ("--id", "@core/new"),
        ("--kind", "taste,wrong"), ("--kind", "providers"), ("--kind", "taste,"),
        ("--license", "CC-BY-NC-4.0"), ("--license", "CC-BY-ND-4.0"), ("--license", "Made-Up"),
        ("--kind", "recipes", "--license", "PRIVATE"), ("--name", "   "),
    ]
    invalid += [("--kind", kind, "--license", "GPL-3.0-only") for kind in ("styles", "components", "sounds")]
    invalid += [("--kind", kind, "--license", "PRIVATE") for kind in ("styles", "components", "sounds")]
    for args in invalid:
        opts = args if args[0] == "--id" else ("--id", ident, *args)
        error = pack_record("init", missing, *opts, rc=2)["error"]
        assert error["code"] == "usage" and not missing.parent.exists(), (args, error)

    # Passing a symlinked directory directly as `pack init` target is refused.
    real_target = tmp / "real target"
    real_target.mkdir()
    link_target = tmp / "linked target"
    directory_link(link_target, real_target)
    error = pack_record("init", link_target, "--id", "@examples/link-target", rc=1)["error"]
    assert error["code"] == "exists" and not (real_target / "pack.json").exists(), error

    # Checking a recipe pack through a symlinked parent (like /tmp on macOS) still enforces folder & id rules.
    real_parent = tmp / "real recipe parent"
    recipe_pack = real_parent / "rpack"
    pack_record("init", recipe_pack, "--id", "@examples/rpack", "--kind", "recipes")
    link_parent = tmp / "linked recipe parent"
    directory_link(link_parent, real_parent)
    assert pack_record("check", link_parent / "rpack")["verdict"] == "pass"
    card = recipe_pack / "recipes" / "rpack.md"
    misplaced = recipe_pack / "recipes" / "wrong" / "rpack.md"
    misplaced.parent.mkdir()
    shutil.move(str(card), str(misplaced))
    bad_check(link_parent / "rpack", "lives in wrong/")


def check_layers(tmp):
    store = pack_roots.packs_root()
    project = tmp / "a project"
    local = manifest(project / ".ovh/packs/examples/local", "@examples/local", ["styles"])
    linked = manifest(tmp / "link with 空格", "@examples/linked", ["styles"])
    installed = manifest(tmp / "install me", "@examples/installed", ["styles"], pack_version="2.9.0")
    for folder in (local, linked, installed):
        style(folder, BASE_STYLE)
    binary = b"test\r\n\x1a\x00\xff"
    (installed / "styles" / "sample.bin").write_bytes(binary)
    first = pack_record("add", installed)
    assert (Path(first["dir"]) / "styles" / "sample.bin").read_bytes() == binary
    assert pack_record("add", installed, rc=1)["error"]["code"] == "exists"
    assert pack_record("add", installed, "--force") == first
    for ver in ("2.10.0-rc.2", "2.10.0-rc.10", "2.10.0"):
        manifest(installed, "@examples/installed", ["styles"], pack_version=ver)
        pack_record("add", installed)
    result = pack_record("add", linked, "--link")
    assert result["dir"] == linked.resolve().as_posix(), result
    links = schemalite.load(store / "links.json")
    assert links == {"version": 1, "links": {"@examples/linked": linked.resolve().as_posix()}}
    assert not any(p.is_symlink() for p in store.rglob("*")), "the link should only be in JSON"
    order = list(pack_roots.iter_roots("styles", project))
    assert [r[:3] for r in order] == [("@examples/local", "community", "project"), ("@examples/linked", "community", "linked"),
                                     ("@examples/installed", "community", "installed"), ("@core/builtin", "verified", "builtin")], order
    assert order[2][3].parent.name == "installed@2.10.0", order
    assert pack_roots.resolve("styles", BASE_STYLE, project).parent == local.resolve() / "styles"
    assert pack_roots.resolve("styles", BASE_STYLE).parent == linked.resolve() / "styles"
    assert pack_roots.resolve("styles", f"@examples/installed:{BASE_STYLE}").parent.parent.name == "installed@2.10.0"
    assert pack_roots.resolve("styles", f"@core/builtin:{BASE_STYLE}") == ROOT / "styles" / BASE_STYLE
    result = pack_record("list", "--kind", "styles", "--project", project)
    local_row = result["packs"][0]
    assert local_row["counts"] == {"styles": 1}, local_row
    assert [o["layer"] for o in local_row["overrides"][0]["items"]] == ["linked", "installed", "builtin"], local_row
    colliding = manifest(tmp / "another source", "@others/extra", ["styles"])
    style(colliding, BASE_STYLE)
    pack_record("add", colliding, "--link")
    try:
        pack_roots.resolve("styles", BASE_STYLE)
    except pack_roots.NameConflict as exc:
        assert f"@others/extra:{BASE_STYLE}" in str(exc) and f"@examples/linked:{BASE_STYLE}" in str(exc), exc
    else:
        raise AssertionError("a same-layer collision resolved as a short name")
    assert pack_roots.resolve("styles", f"@others/extra:{BASE_STYLE}").parent.parent == colliding.resolve()
    assert pack_record("list")["packs"][0]["conflicts"]
    assert pack_record("remove", "@others/extra")["installed_remaining"] is False
    pack_record("remove", "@examples/linked")
    assert (linked / "pack.json").is_file() and (linked / "styles" / BASE_STYLE / "swatch.js").is_file()
    assert pack_roots.resolve("styles", BASE_STYLE).parent.parent.name == "installed@2.10.0"

    pack_record("add", installed, "--link")
    unlinked = pack_record("remove", "@examples/installed")
    assert unlinked["layer"] == "linked" and unlinked["dirs"] == [installed.as_posix()], unlinked
    assert unlinked["installed_remaining"] is True and (installed / "pack.json").is_file(), unlinked
    assert pack_roots.resolve("styles", BASE_STYLE).parent.parent.name == "installed@2.10.0"

    dirs = [store / "examples" / f"installed@{ver}" for ver in ("2.10.0", "2.10.0-rc.10", "2.10.0-rc.2", "2.9.0")]
    write(dirs[-1] / "pack.json", "{}")
    removed = pack_record("remove", "@examples/installed")
    assert removed["layer"] == "installed" and removed["installed_remaining"] is False, removed
    assert removed["dirs"] == [d.as_posix() for d in dirs] and removed["dir"] == dirs[0].as_posix(), removed
    assert not any(d.exists() for d in dirs)
    assert pack_roots.resolve("styles", BASE_STYLE) == ROOT / "styles" / BASE_STYLE


def check_problem_reporting(tmp):
    store = pack_roots.packs_root()
    installed = store / "examples" / "portable@1.0.0"
    manifest(installed, kinds=["styles"], requires={"format": 7, "interface": UNSUPPORTED_INTERFACE})
    target = style(installed)
    newer = store / "examples" / "portable@2.0.0"
    write(newer / "pack.json", "{}")
    missing = tmp / "missing"
    broken = tmp / "broken"
    write(broken / "pack.json", "{broken")
    link_map = store / "links.json"
    packs._write_links(store, {"@examples/missing": missing, "@examples/broken": broken})

    listed = pack_record("list", "--kind", "styles")
    schema = schemalite.load(ROOT / "tools/schemas/output/pack-list.schema.json")
    assert not schemalite.problems(schema, listed), listed
    assert not schemalite.undeclared(schema, listed), listed
    rows = {r["dir"]: r for r in listed["packs"]}
    for folder, ident, layer, message in (
            (missing, "@examples/missing", "linked", "ordinary pack folder"),
            (broken, "@examples/broken", "linked", "JSON manifest"),
            (newer, PACK, "installed", "pack.json"),
            (installed, PACK, "installed", "requires project format 7")):
        row = rows[folder.as_posix()]
        assert (row["id"], row["layer"]) == (ident, layer) and any(message in p for p in row["problems"]), row
    lines = run("pack", "list").stdout.splitlines()
    assert any("@examples/missing" in line and "ordinary pack folder" in line for line in lines)
    assert pack_roots.resolve("styles", STYLE) == target
    bad_check(installed, "requires project format 7")
    bad_check(installed, f"requires interface {UNSUPPORTED_INTERFACE}")
    assert pack_record("add", installed, "--link", rc=1)["error"]["code"] == "invalid"

    malformed = "{bad link map"
    write(link_map, malformed)
    warning = io.StringIO()
    with redirect_stderr(warning):
        assert pack_roots.resolve("styles", STYLE) == target
        assert pack_roots.resolve("styles", BASE_STYLE) == ROOT / "styles" / BASE_STYLE
    assert len(warning.getvalue().splitlines()) == 1 and link_map.as_posix() in warning.getvalue()
    listed = pack_record("list")
    assert any(link_map.as_posix() in p for p in listed["problems"]), listed
    assert not schemalite.problems(schema, listed), listed
    assert all(r["layer"] != "linked" for r in listed["packs"]), listed
    assert link_map.as_posix() in run("pack", "list").stdout
    compatible = manifest(tmp / "compatible")
    for args in (("add", compatible, "--link"), ("add", compatible), ("remove", PACK)):
        error = pack_record(*args, rc=1)["error"]
        assert error["code"] == "invalid" and link_map.as_posix() in error["message"], error
    assert link_map.read_text(encoding="utf-8") == malformed and installed.is_dir()


def check_rules(tmp):
    folder = manifest(tmp / "checks", kinds=["taste"], license_id="PRIVATE")
    write(folder / "taste" / "note.md", "# Private taste\n")
    assert pack_record("check", folder)["verdict"] == "pass"
    manifest(folder, kinds=["taste", "types"], license_id="PRIVATE")
    assert pack_record("check", folder)["verdict"] == "pass"
    for kind in ("styles", "components", "sounds", "recipes", "providers"):
        manifest(folder, kinds=["taste", kind], license_id="PRIVATE")
        bad_check(folder, "PRIVATE packs may only declare taste, types and domains")
    manifest(folder, kinds=["taste"], license_id="CC-BY-NC-4.0")
    bad_check(folder, "NC and ND")
    manifest(folder, kinds=["taste"], license_id="CC-BY-ND-4.0")
    bad_check(folder, "NC and ND")
    manifest(folder, kinds=["taste"], requires={"format": 1, "interface": UNSUPPORTED_INTERFACE})
    bad_check(folder, f"requires interface {UNSUPPORTED_INTERFACE}")
    manifest(folder, kinds=["taste"], license_id="made-up-license")
    bad_check(folder, "SPDX")
    manifest(folder, kinds=["taste"], license_id="MIT")
    bad_check(folder, "CREDITS.md")
    manifest(folder, kinds=["taste"], license_id="MIT", credits="legal/CREDITS.md")
    write(folder / "legal" / "CREDITS.md", "# Credits\n")
    assert pack_record("check", folder)["verdict"] == "pass"
    manifest(folder, kinds=["sounds"], license_id="GPL-3.0-only")
    bad_check(folder, "styles, components and sounds")
    manifest(folder, kinds=["types", "domains", "providers"])
    write(folder / "providers" / "future.py", "# Accepted as an inert file in this interface.\n")
    assert pack_record("check", folder)["verdict"] == "pass"

    manifest(folder, kinds=["components"], layout={"components": "code/widgets"})
    code = component(folder, directory="code/widgets")
    good = code.read_text(encoding="utf-8")
    write(code, good + "const key = process.env." + "GEMINI_API_KEY;\n")
    bad_check(folder, "direct read of an API key")
    write(code, good + "const r = Math.random();\n")
    bad_check(folder, "Math.random")
    assert pack_record("add", folder, "--link", rc=1)["error"]["code"] == "invalid"
    write(code, good)
    big = code.parent / "big.bin"
    with big.open("wb") as f:
        f.truncate(8_000_001)
    bad_check(folder, "over 8 MB")
    big.unlink()
    slots = code.with_name("slots.json")
    data = schemalite.load(slots)
    data["slots"][0]["default"] = 2
    write(slots, json.dumps(data))
    bad_check(folder, "scale's default")
    assert pack_record("list", "--kind", "unknown", rc=2)["error"]["code"] == "usage"

    store = tmp / "windows-path-format"
    with packs._hold(store):
        packs._write_links(store, {PACK: PureWindowsPath(r"C:\Users\OVH User\linked pack")})
    assert schemalite.load(store / "links.json")["links"][PACK] == "C:/Users/OVH User/linked pack"


def check_declared_contents(tmp):
    folder = manifest(tmp / "working folder", license_id="MIT", credits="legal/CREDITS.md")
    write(folder / "legal" / "CREDITS.md", "# Credits\n")
    write(folder / "taste" / "notes.md", "# Working notes\n")
    contents = {path: (folder / path).read_bytes() for path in ("pack.json", "legal/CREDITS.md", "taste/notes.md")}
    baseline = packs_lock.digest(folder)

    write(folder / "legal" / "draft.md", "# Extra file next to the credits\n")
    write(folder / "CREDITS.md", "# Unused credits file\n")
    write(folder / "projects" / "film.js", "const key = process.env." + "GEMINI_API_KEY;\n")
    with (folder / "projects" / "big.mp4").open("wb") as f:
        f.truncate(pack_roots.MAX_BYTES + 1)
    outside = write(tmp / "outside pack" / "secret.md", "# Outside the pack\n").parent
    directory_link(folder / "projects" / "shared", outside)
    write(folder / "styles" / "ignored.md", "# Undeclared style\n")

    assert pack_record("check", folder)["files"] == len(contents)
    assert packs_lock.digest(folder) == baseline
    pack_record("add", folder, "--link")
    assert pack_roots.documentation(f"{PACK}:taste/notes.md") == folder / "taste" / "notes.md"
    assert pack_roots.documentation(f"{PACK}:styles/ignored.md") is None
    installed = Path(pack_record("add", folder)["dir"])
    assert {p.relative_to(installed).as_posix() for p in installed.rglob("*")} == {*contents, "legal", "taste"}
    assert {path: (installed / path).read_bytes() for path in contents} == contents
    assert packs_lock.digest(installed) == baseline

    directory_link(folder / "taste" / "shared", outside)
    bad_check(folder, "symbolic links and junctions")
    try:
        packs_lock.digest(folder)
    except (OSError, ValueError):
        pass
    else:
        raise AssertionError("pack digest accepted a link inside a declared folder")
    pack_record("remove", PACK)
    pack_record("remove", PACK)


def check_layout(tmp):
    kinds = ["taste", "types", "domains"]
    layout = {"taste": "styles", "types": "guide/videos", "domains": "guide/domains"}
    folder = manifest(tmp / "custom layout", kinds=kinds, license_id="PRIVATE", layout=layout)
    write(folder / "styles" / "notes.md", "# Layout taste\n\n## Spacing\n\nLeave room around the title.\n")
    write(folder / "taste" / "ignored.md", "# Default folder is ignored\n")
    kind = folder / "guide" / "videos" / "demo-explainer"
    shutil.copyfile(ROOT / "tools/schemas/fixtures/types.good-pack.json", write(kind / "type.json", ""))
    write(kind / "TYPE.md", "# Demo explainer\n")
    empty = folder / "guide" / "domains"
    empty.mkdir()

    assert pack_record("check", folder)["files"] == 4
    pack_record("add", folder, "--link")
    listed = next(row for row in pack_record("list")["packs"] if row["id"] == PACK)
    assert listed["counts"] == {"taste": 1, "types": 1, "domains": 0} and not listed["problems"], listed
    ref = f"{PACK}:taste/notes.md"
    assert any(hit["file"] == ref for hit in record("know", "Layout taste", "--kind", "doc")["hits"])
    assert record("know", "--show", ref + "#Spacing")["text"] == "## Spacing\n\nLeave room around the title.\n"
    for target in (f"{PACK}:styles/notes.md", f"{PACK}:taste/ignored.md"):
        run("know", "--show", target, rc=1)
    type_ref = f"{PACK}:types/demo-explainer/TYPE.md"
    entry = next(row for row in record("types") if row["reference"] == type_ref)
    assert entry["path"] == (kind / "TYPE.md").as_posix()
    assert record("know", "--show", type_ref)["sections"][0]["section"] == "Demo explainer"
    installed = Path(pack_record("add", folder)["dir"])
    assert (installed / empty.relative_to(folder)).is_dir() and not (installed / "taste").exists()
    assert packs_lock.digest(installed) == packs_lock.digest(folder)
    pack_record("remove", PACK)
    assert record("know", "--show", ref)["sections"][0]["section"] == "Layout taste"
    pack_record("remove", PACK)

    (folder / "types").mkdir()
    for invalid, message in (
            ({"taste": "styles/../taste"}, "layout.taste"),
            ({"taste": "/styles"}, "layout.taste"),
            ({"taste": "C:/styles"}, "layout.taste"),
            ({"taste": r"guide\styles"}, "layout.taste"),
            ({"taste": "guide//styles"}, "layout.taste"),
            ({"taste": "styles/"}, "layout.taste"),
            ({"taste": ""}, "layout.taste"),
            ({"taste": "."}, "layout.taste"),
            ({"taste": "types"}, "use the same folder"),
            ({"taste": "styles", "types": "./styles"}, "use the same folder"),
            ({"taste": "missing"}, "expected an existing folder"),
            ({"unknown": 42}, "unknown kind")):
        manifest(folder, kinds=kinds, layout=invalid)
        bad_check(folder, message)
    directory_link(folder / "redirect", kind.parent.parent)
    manifest(folder, kinds=["taste"], layout={"taste": "redirect/videos"})
    bad_check(folder, "without symbolic links or junctions")
    manifest(folder, kinds=["taste"], layout={"taste": "styles", "types": "missing"})
    assert pack_record("check", folder)["files"] == 2


def check_entry_points(tmp):
    recipe_dir = "library/cards"
    folder = manifest(tmp / "end to end", kinds=["styles", "components", "recipes", "taste"], layout={"recipes": recipe_dir})
    tokens_file = style(folder) / "tokens.json"
    tokens = schemalite.load(tokens_file)
    del tokens["tags"]["tone"]
    write(tokens_file, json.dumps(tokens, ensure_ascii=False))
    js = component(folder)
    template = (ROOT / "recipes" / "_TEMPLATE.md").read_text(encoding="utf-8")
    card = re.sub(r"```js\n.*?```", "Draw the mark from the frame time.", template, flags=re.S).replace("my-recipe", RECIPE)
    write(folder / recipe_dir / "ui" / f"{RECIPE}.md", card)
    write(folder / "taste" / "notes.md", "# Portable Taste\n\n## Spacing\n\nLeave space above the mark.\n\n## Rhythm\n\nHold before the cut.\n")
    pack_record("add", folder, "--link")
    sd = record("style", "list")["styles"]
    cd = record("components", "list")["components"]
    kd = record("know", "--index")["units"]
    assert any(s["slug"] == STYLE and s["pack"] == PACK and s["tier"] == "community" and "tone" not in s["tags"] for s in sd)
    assert not any(s["pack"] == PACK for s in record("style", "list", "--tone", "trust")["styles"])
    for invalid in ("nope", None):
        tokens["tags"]["tone"] = invalid
        write(tokens_file, json.dumps(tokens, ensure_ascii=False))
        bad_check(folder, f"tags.tone {invalid!r}")
        assert f"tags.tone {invalid!r}" in run("style", "check", f"{PACK}:{STYLE}", "--meta", rc=1).stdout
    del tokens["tags"]["tone"]
    write(tokens_file, json.dumps(tokens, ensure_ascii=False))
    assert any(c["name"] == COMPONENT and c["pack"] == PACK for c in cd)
    assert {u["kind"] for u in kd if u["pack"] == PACK} == {"style", "component", "recipe", "doc"}
    assert any(u["file"] == f"{PACK}:recipes/ui/{RECIPE}.md" for u in kd)
    assert any(h["pack"] == PACK for h in record("know", "Portable Taste", "--kind", "doc")["hits"])
    assert any(r["id"] == RECIPE and r["pack"] == PACK for r in record("recipes", "list"))
    assert run("recipes", "show", f"{PACK}:{RECIPE}").stdout == card
    assert "✓" in run("recipes", "check", f"{PACK}:{RECIPE}").stdout
    doc = record("know", "--show", f"{PACK}:taste/notes.md#Spacing")
    assert doc["text"] == "## Spacing\n\nLeave space above the mark.\n", doc
    assert record("know", "--show", "playbook/01-pipeline.md#..规格")["line"] == 1
    run("know", "--show", f"{PACK}:taste/../CREDITS.md#Spacing", rc=1)
    assert record("style", "check", f"{PACK}:{STYLE}", "--meta")["styles"][0]["pack"] == PACK
    spec = json.loads(run("spec", f"{PACK}:{STYLE}", entry="styles").stdout)
    assert spec["spec"] == 1 and spec["duration"] == 5, spec
    project = tmp / "component destination"
    project.mkdir()
    # A sample outside the copy is checked by pack check. Component add only checks the files it will copy.
    write(js.parent / "sample" / "swatch.js", "const clock = Date.now();\n")
    bad_check(folder, "Date.now")
    run("components", "add", project, f"{PACK}:{COMPONENT}")
    copied = project / "components" / COMPONENT / "component.js"
    original = js.read_text(encoding="utf-8")
    assert copied.read_bytes() == js.read_bytes()
    assert (project / "components" / "lib" / "core.js").is_file()
    for line, problem in (("const clock = Date.now();", "Date.now"),
                          ("const key = process.env." + "MINIMAX_TOKEN_PLAN_KEY;", "direct read of an API key")):
        write(js, original + line + "\n")
        result = run("components", "add", project, f"{PACK}:{COMPONENT}", rc=1)
        assert problem in result.stderr and copied.read_text(encoding="utf-8") == original, result.stderr
    pack_record("remove", PACK)
    assert (folder / "pack.json").is_file()
    assert not any(s["slug"] == STYLE for s in record("style", "list")["styles"])
    assert not any(c["name"] == COMPONENT for c in record("components", "list")["components"])
    assert not any(u["pack"] == PACK for u in record("know", "--index")["units"])


def check_project_lock(tmp):
    layout = {"styles": "design/presets", "components": "design/widgets", "types": "guide/films"}
    folder = manifest(tmp / "locked pack", kinds=list(layout), layout=layout)
    preset = style(folder, directory=layout["styles"])
    other = style(folder, "another-style", directory=layout["styles"])
    component(folder, directory=layout["components"])
    kind = folder / layout["types"] / "demo-explainer"
    shutil.copyfile(ROOT / "tools/schemas/fixtures/types.good-pack.json", write(kind / "type.json", ""))
    write(kind / "TYPE.md", "# Demo explainer\n")
    binary = preset.parent / "bytes.bin"
    binary.write_bytes(b"one\r\n\x00\xff")
    digest = packs_lock.digest(folder)
    assert packs_lock.digest(folder / "design" / "..") == digest
    assert packs_lock.digest(shutil.copytree(folder, tmp / "another location")) == digest
    binary.write_bytes(b"One\r\n\x00\xff")
    assert packs_lock.digest(folder) != digest
    binary.write_bytes(b"one\n\x00\xff")
    assert packs_lock.digest(folder) != digest
    binary.write_bytes(b"one\r\n\x00\xff")
    assert packs_lock.digest(folder) == digest
    pack_record("add", folder, "--link")

    lock_schema = schemalite.load(ROOT / "tools/schemas/packs-lock.schema.json")
    verify_schema = schemalite.load(ROOT / "tools/schemas/output/pack-verify.schema.json")
    entries = ["cli", "vh"] if os.name != "nt" else ["cli"]
    for entry in entries:
        made = record("new", f"{PACK}:demo-explainer", entry, "--style", STYLE, "--engine", "canvas-film",
                      "--dir", tmp / "locked projects", entry=entry)
        project = Path(made["project"])
        lock = project / packs_lock.LOCK
        first = schemalite.load(lock)
        assert not schemalite.problems(lock_schema, first), first
        assert first == {"version": 1, "engines": {}, "packs": [{"id": PACK, "pack_version": "1.0.0", "tier": "community",
                         "layer": "linked", "sha256": digest, "used_for": [f"styles:{STYLE}", "types:demo-explainer"]}]}, first
        assert (project / "style-refs" / STYLE / "STYLE.md").read_bytes() == (preset / "STYLE.md").read_bytes()
        run("style", "apply", f"{PACK}:another-style", project, entry=entry)
        run("components", "add", project, f"{PACK}:{COMPONENT}", entry=entry)
        assert (project / "style-refs/another-style/STYLE.md").read_bytes() == (other / "STYLE.md").read_bytes()
        after = schemalite.load(lock)
        assert after["packs"] == [dict(first["packs"][0], used_for=[f"components:{COMPONENT}", "styles:another-style",
                                                                  f"styles:{STYLE}", "types:demo-explainer"])], after
        assert pack_record("verify", project, entry=entry)["verdict"] == "pass"

    binary.write_bytes(b"One\r\n\x00\xff")
    changed = pack_record("verify", project, rc=1)
    assert not schemalite.problems(verify_schema, changed) and not schemalite.undeclared(verify_schema, changed), changed
    assert [d["code"] for d in changed["packs"][0]["differences"]] == ["digest_changed"], changed
    assert "digest changed" in run("pack", "verify", project, rc=1).stdout
    assert record("status", project)["pack_lock_warning"].count("pack verify") == 1
    assert "pack verify" in run("doctor", project).stdout  # the engine comparison still exits zero
    assert schemalite.load(lock) == after
    binary.write_bytes(b"one\r\n\x00\xff")
    assert pack_record("verify", project)["verdict"] == "pass"
    assert "pack_lock_warning" not in record("status", project)
    pack_record("remove", PACK)
    assert pack_record("verify", project, rc=1)["packs"][0]["differences"][0]["code"] == "missing"

    plain = Path(record("new", "math", "plain", "--style", BASE_STYLE, "--dir", tmp / "plain projects")["project"])
    assert not (plain / packs_lock.LOCK).exists() and not (plain / packs_lock.GUARD).exists()
    assert pack_record("verify", plain)["lock"] is None
    assert pack_record("verify", tmp / "missing project", rc=2)["error"]["code"] == "no_project"


def check_installed_pin(tmp):
    layout = {"styles": "design/presets"}
    folder = manifest(tmp / "install for lock", kinds=["styles"], layout=layout)
    style(folder, directory=layout["styles"])
    first = pack_record("add", folder)["dir"]
    project = Path(record("new", "math", "pin", "--style", STYLE, "--dir", tmp / "pinned projects")["project"])
    manifest(folder, kinds=["styles"], pack_version="2.0.0", layout=layout)
    second = pack_record("add", folder)["dir"]
    assert pack_roots.resolve("styles", STYLE) == Path(second) / layout["styles"] / STYLE
    assert pack_roots.resolve("styles", STYLE, project) == Path(first) / layout["styles"] / STYLE
    local = manifest(project / ".ovh/packs/examples/portable", kinds=["styles"])
    style(local, "other-style")
    run("style", "apply", STYLE, project)
    assert pack_record("verify", project)["verdict"] == "pass"

    pack_record("add", folder, "--link")
    changed = pack_record("verify", project, rc=1)["packs"][0]
    assert changed["resolved"]["layer"] == "linked", changed
    assert {d["code"] for d in changed["differences"]} == {"shadowed", "version_changed", "digest_changed"}, changed
    pack_record("remove", PACK)
    shutil.rmtree(first)
    changed = pack_record("verify", project, rc=1)["packs"][0]
    assert changed["resolved"]["pack_version"] == "2.0.0", changed
    assert {d["code"] for d in changed["differences"]} == {"version_changed", "digest_changed"}, changed


def check_domains(tmp):
    ident, name = "@examples/domain-notes", "sub/file.md"
    requires = {"format": 1, "interface": 8}
    linked = manifest(tmp / "domain notes", ident, ["domains"], license_id="CC-BY-4.0", requires=requires)
    write(linked / "CREDITS.md", "# Credits\n")
    content = "# Frostwindow method\n\n## Evidence\n\nTrace the reading to its measurement.\n"
    doc = write(linked / "domains" / name, content)
    assert pack_record("check", linked)["verdict"] == "pass"
    write(doc, content + "Use process.env." + "GEMINI_API_KEY here.\n")
    bad_check(linked, f"domains/{name}:6: direct read of an API key")
    doc.write_bytes(b"\xff")
    bad_check(linked, f"domains/{name}: expected UTF-8 source")
    write(doc, content)
    assert pack_record("add", linked, "--link")["dir"] == linked.as_posix()
    listing = pack_record("list", "--kind", "domains")["packs"]
    row = next(row for row in listing if row["id"] == ident)
    assert row["counts"] == {"domains": 1} and row["layer"] == "linked", row
    ref = f"{ident}:domains/{name}"
    hits = record("know", "Frostwindow method", "--kind", "doc")["hits"]
    assert any(h["file"] == ref and h["pack"] == ident for h in hits), hits
    section = record("know", "--show", ref + "#Evidence")
    assert section["file"] == ref and "Trace the reading" in section["text"], section

    project = tmp / "domain project"
    write(project / "BRIEF.md", "# BRIEF\n")
    use = f"domains:{name}"
    item = pack_roots.find(pack_roots.item_index("domains", project), f"{ident}:{name}")
    with packs_lock.record(project, uses={use: item}):
        pass
    original = pack_record("verify", project)
    assert original["verdict"] == "pass" and original["packs"][0]["resolved"]["sha256"] == packs_lock.digest(linked), original
    write(doc, content + "Use two measurements.\n")
    changed = pack_record("verify", project, rc=1)["packs"][0]
    assert [d["code"] for d in changed["differences"]] == ["digest_changed"], changed
    write(doc, content)

    layout = {"domains": "guides/notes"}
    local = manifest(project / ".ovh/packs/examples/domain-notes", ident, ["domains"], license_id="PRIVATE",
                     layout=layout, requires=requires)
    write(local / layout["domains"] / "another.md", "# A local document\n")
    assert pack_record("check", local)["verdict"] == "pass"
    assert pack_record("verify", project)["verdict"] == "pass"  # the linked file still resolves
    write(local / layout["domains"] / name, "# Frostwindow method\n\n## Evidence\n\nCompare twice at the test bench.\n")
    listed = pack_record("list", "--kind", "domains", "--project", project)["packs"]
    top = next(row for row in listed if row["id"] == ident and row["layer"] == "project")
    assert top["counts"] == {"domains": 2} and top["overrides"] == [
        {"kind": "domains", "name": name, "items": [{"name": f"{ident}:{name}", "layer": "linked"}]}], top
    hits = record("know", "Frostwindow method", "--kind", "doc", cwd=project)["hits"]
    assert any(h["file"] == ref and h.get("overrides") == [f"{ident}:{name}"] for h in hits), hits
    section = record("know", "--show", ref + "#Evidence", cwd=project)
    assert "Compare twice" in section["text"], section
    shadowed = pack_record("verify", project, rc=1)["packs"][0]
    assert shadowed["resolved"]["layer"] == "project", shadowed
    assert {d["code"] for d in shadowed["differences"]} == {"shadowed", "digest_changed"}, shadowed

    # Same-layer collision for two linked domain packs providing the same relative file.
    other_ident = "@others/domain-extra"
    colliding = manifest(tmp / "domain collision", other_ident, ["domains"], license_id="CC0-1.0", requires=requires)
    write(colliding / "domains" / name, "# Competing domain note\n")
    pack_record("add", colliding, "--link")
    try:
        pack_roots.resolve("domains", name)
    except pack_roots.NameConflict as exc:
        assert f"{ident}:{name}" in str(exc) and f"{other_ident}:{name}" in str(exc), exc
    else:
        raise AssertionError("same-layer domain collision resolved as a short name")
    assert pack_roots.resolve("domains", f"{other_ident}:{name}") == (colliding / "domains" / name).resolve()
    linked_rows = [row for row in pack_record("list", "--kind", "domains")["packs"] if row["layer"] == "linked"]
    assert any(row["conflicts"] for row in linked_rows), linked_rows
    pack_record("remove", other_ident)
    pack_record("remove", ident)


def main():
    assert shutil.which("node"), "the component check uses Node"
    with tempfile.TemporaryDirectory(prefix="ovh packs ") as d:
        tmp = Path(d).resolve()
        with patch.dict(os.environ, {"OVH_PACKS_DIR": str(tmp / "store"), "XDG_CONFIG_HOME": str(tmp / "config"),
                                     "OVH_ENGINE_CACHE": str(tmp / "engines"), "OVH_KEYSTORE": "none", "PYTHONUTF8": "1"}):
            check_layers(tmp)
            check_rules(tmp)
            check_declared_contents(tmp)
            check_layout(tmp)
            check_entry_points(tmp)
            with patch.dict(os.environ, {"OVH_PACKS_DIR": str(tmp / "diagnostics")}):
                check_problem_reporting(tmp)
            check_project_lock(tmp)
            check_installed_pin(tmp)
            check_domains(tmp)
            check_scaffolds(tmp)
            check_scaffold_refusals(tmp)
    print("pack resolution, validation, project locks, domain docs, external styles and pack init for all seven kinds")


if __name__ == "__main__":
    main()
