"""Bundled pack precedence and sound index validation through the native CLI."""
import ast
import json
import os
import shutil
import tempfile
import wave
from pathlib import Path
from unittest.mock import patch

from packs_portable import BASE_STYLE, ROOT, bad_check, manifest, pack_record, pack_roots, packs_lock, schemalite, style, write
from audio import hit, sound_packs

PACK = "@ovh/cc0-starter-sounds"
OFFICIAL = ROOT / "packs" / "ovh" / "cc0-starter-sounds"


def check_layers(tmp):
    ident = "@example/stack"
    project = tmp / "project"
    store = pack_roots.packs_root()
    core = tmp / "core"
    folders = (project / ".ovh/packs/example/stack", tmp / "linked", store / "example/stack@1.0.0",
               core / "packs/example/stack")
    for folder in folders:
        style(manifest(folder, ident, ["styles"]), BASE_STYLE)
    write(store / "links.json", json.dumps({"version": 1, "links": {ident: folders[1].as_posix()}}))
    with patch.object(pack_roots, "CORE", core), patch.dict(os.environ, {"OVH_STYLES_ROOT": str(ROOT)}):
        index = pack_roots.item_index("styles", project)
        assert [item.layer for item in index[BASE_STYLE]] == ["project", "linked", "installed", "bundled", "builtin"]
        assert pack_roots.find(index, f"{ident}:{BASE_STYLE}").pack_dir == folders[0]
        assert pack_roots.find(index, f"@core/builtin:{BASE_STYLE}").path == ROOT / "styles" / BASE_STYLE


def check_official(tmp):
    checked = pack_record("check", OFFICIAL)
    assert checked["id"] == PACK and checked["files"] == 20, checked
    listed = pack_record("list", "--kind", "sounds")
    assert not schemalite.problems(schemalite.load(ROOT / "tools/schemas/output/pack-list.schema.json"), listed)
    row, = listed["packs"]
    assert (row["id"], row["version"], row["layer"], row["counts"]) == (PACK, "1.0.0", "bundled", {"sounds": 16}), row
    assert not row["problems"], row
    assert sum(f.stat().st_size for f in OFFICIAL.rglob("*") if f.is_file()) < 2_000_000
    for sound in schemalite.load(OFFICIAL / "sounds/index.json")["sounds"]:
        path = OFFICIAL / "sounds" / sound["file"]
        with wave.open(str(path), "rb") as wav:
            assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, 48000), path
            assert sound["duration"] == wav.getnframes() / 48000, sound
        assert sound["hit"] == hit.of_file(path), sound

    digest = packs_lock.digest(OFFICIAL)
    refused = pack_record("remove", PACK, rc=1)["error"]
    assert refused["code"] == "refused" and "read-only" in refused["message"], refused
    project = write(tmp / "locked project" / "BRIEF.md", "# BRIEF\n").parent
    name = f"{PACK}:whoosh-2"
    item = pack_roots.find(pack_roots.item_index("sounds", project), name)
    with packs_lock.record(project, uses={"sounds:whoosh-2": item}):
        pass
    verified = pack_record("verify", project)
    schema = schemalite.load(ROOT / "tools/schemas/output/pack-verify.schema.json")
    assert not schemalite.problems(schema, verified), verified
    assert verified["verdict"] == "pass", verified
    installed = Path(pack_record("add", OFFICIAL)["dir"])
    assert packs_lock.digest(installed) == digest
    assert (installed / "LICENSES/CC0-1.0.txt").is_file()
    other = shutil.copytree(OFFICIAL, tmp / "newer sounds")
    write(other / "pack.json", json.dumps(dict(schemalite.load(other / "pack.json"), pack_version="2.0.0")))
    newer = Path(pack_record("add", other)["dir"])

    assert pack_roots.resolve("sounds", name, project).is_relative_to(newer)
    overridden, = pack_record("verify", project, rc=1)["packs"]
    assert overridden["resolved"]["layer"] == "installed", overridden
    assert {p["code"] for p in overridden["differences"]} == {"shadowed", "version_changed", "digest_changed"}, overridden
    pack_record("add", other, "--link")
    assert pack_roots.resolve("sounds", name).is_relative_to(other)
    assert pack_record("remove", PACK)["layer"] == "linked"
    assert pack_record("remove", PACK)["layer"] == "installed"
    assert pack_roots.resolve("sounds", name).is_relative_to(OFFICIAL)
    assert packs_lock.digest(OFFICIAL) == digest


def check_index(tmp):
    folder = manifest(tmp / "sample", kinds=["sounds"], layout={"sounds": "media/recordings"})
    root = folder / "media/recordings"
    wav = root / "sub/whoosh-2.wav"
    wav.parent.mkdir(parents=True)
    shutil.copyfile(OFFICIAL / "sounds" / wav.name, wav)
    sound = next(row for row in schemalite.load(OFFICIAL / "sounds/index.json")["sounds"] if row["id"] == wav.stem)
    sound["file"] = wav.relative_to(root).as_posix()
    path = root / "index.json"

    def index(*rows):
        write(path, json.dumps({"version": 1, "sounds": rows}))

    index(sound)
    assert pack_record("check", folder)["verdict"] == "pass"
    for fields, message in (
            ({"id": "whoosh"}, "reserved for a built-in sfx"),
            ({"id": "Whoosh-2"}, "does not match its pattern"),
            ({"sha256": "0" * 64}, "sha256 does not match"),
            ({"duration": sound["duration"] + 0.01}, "duration"),
            ({"hit": -0.5}, "hit between zero and duration"),
            ({"license": "CC-BY-NC-4.0"}, "sound license must be one of"),
            ({"file": "../other.wav"}, "within the sounds folder"),
            ({"file": "no.wav"}, "within the sounds folder")):
        index(dict(sound, **fields))
        bad_check(folder, message)
    index(sound, sound)
    bad_check(folder, "duplicate sound ID")
    index(sound)
    shutil.copyfile(wav, root / "extra.wav")
    bad_check(folder, "not listed in the sounds index")


def main():
    tree = ast.parse((ROOT / "tools/audio/sfx.py").read_text(encoding="utf-8"))
    table = next(node.value for node in tree.body if isinstance(node, ast.Assign)
                 and any(isinstance(t, ast.Name) and t.id == "LIB" for t in node.targets))
    assert tuple(key.value for key in table.keys) == sound_packs.BUILTINS
    with tempfile.TemporaryDirectory(prefix="ovh sound packs ") as d:
        tmp = Path(d).resolve()
        with patch.dict(os.environ, {"OVH_PACKS_DIR": str(tmp / "layers"), "PYTHONUTF8": "1"}):
            check_layers(tmp)
        if not all(shutil.which(tool) for tool in ("ffmpeg", "ffprobe")):
            print("five-layer precedence passes; skipped recording checks (ffmpeg/ffprobe missing)")
            return
        with patch.dict(os.environ, {"OVH_PACKS_DIR": str(tmp / "official"), "PYTHONUTF8": "1"}):
            check_official(tmp)
            check_index(tmp)
    print("five-layer precedence, read-only bundled packs, 16 CC0 recordings, and sound index validation")


if __name__ == "__main__":
    main()
