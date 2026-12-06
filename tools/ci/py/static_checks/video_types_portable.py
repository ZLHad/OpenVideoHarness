"""Exercise the type catalog and an external type using the normal project commands."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path, PureWindowsPath
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
import gatecheck  # noqa: E402
import pack_roots  # noqa: E402
import readpath  # noqa: E402
import vhdraw  # noqa: E402
import video_types  # noqa: E402

PACK = "@example/film-types"
NAME = "demo-explainer"
QUALIFIED = f"{PACK}:{NAME}"
REFERENCE = f"{PACK}:types/{NAME}/TYPE.md"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, ensure_ascii=False), encoding="utf-8")


def run(command, *args, cwd=ROOT, rc=0):
    result = subprocess.run([*command, *map(str, args)], cwd=cwd, stdin=subprocess.DEVNULL,
                            env={**os.environ, "PYTHONUTF8": "1"}, capture_output=True, encoding="utf-8", timeout=45)
    assert result.returncode == rc, f"{args}: exit {result.returncode}, wanted {rc}\n{result.stdout}\n{result.stderr}"
    return result.stdout


def pack(folder, kind, *, ident=PACK):
    manifest = {"version": 1, "id": ident, "pack_version": "1.0.0", "name": "Example video types", "tier": "community",
                "kinds": ["types"], "license": "CC0-1.0", "requires": {"format": 1, "interface": 3}, "network_at_render": False}
    write(folder / "pack.json", manifest)
    child = folder / "types" / kind["id"]
    write(child / "type.json", kind)
    write(child / "TYPE.md", "# Demo\n\n## 工作流\n\nStart with a frame.\n")
    return child / "type.json"


def aliases():
    for kind in video_types.core_types():
        doc = Path(kind["doc"])
        for word in (kind["id"], kind["num"], doc.stem, doc.name, kind["doc"], kind["full_name"], *kind["aliases"],
                     str(PureWindowsPath(kind["doc"]))):
            assert video_types.resolve(word) == kind, word
    assert video_types.resolve("unknown-video-type") is None
    folder = PureWindowsPath(r"C:\Pack folder")
    win = folder / "guide" / "video types"
    item = pack_roots.Item(PACK, "community", "linked", win, NAME, win / NAME / "TYPE.md", "types", folder)
    serialized = json.loads(json.dumps(video_types._record({}, item)))
    assert serialized["path"] == f"C:/Pack folder/guide/video types/{NAME}/TYPE.md"
    assert serialized["reference"] == REFERENCE


def project_checks(cli, tmp, pack_dir):
    run(cli, "pack", "add", pack_dir, "--link", "--force")
    listing = json.loads(run(cli, "types", "--json"))
    assert len(listing) == 13 and QUALIFIED in run(cli, "types"), listing
    item = next(t for t in listing if t["full_name"] == QUALIFIED)
    assert item["reference"] == REFERENCE and item["path"] == (pack_dir / "types" / NAME / "TYPE.md").as_posix(), item
    result = json.loads(run(cli, "new", NAME, "sample", "--effort", "quick", "--dir", tmp, "--json"))
    project = Path(result["project"])
    assert (project / "film.html").is_file() and result["engine"] == "page" and result["doc"] == REFERENCE, result
    brief = project / "BRIEF.md"
    source = brief.read_text(encoding="utf-8")
    assert f"- Type doc: `{REFERENCE}`" in source and f"<!-- from {REFERENCE} -->" in source
    assert "The pack's own note." in source
    status = json.loads(run(cli, "status", project, "--json"))
    assert status["project"]["type_doc"] == REFERENCE and status["project"]["type"] == QUALIFIED, status["project"]
    assert "2" in status["stops"]["gates"], status["stops"]
    assert next(stop for stop in status["stations"] if stop["id"] == "2")["state"] == "skipped"
    assert gatecheck.not_on_record(project, "3") == []
    run(cli, "gate", project, "1", "--init")
    cards = json.loads((project / "out/review/gate-1.json").read_text(encoding="utf-8"))["decisions"][0]["options"]
    assert all(len(card["titles"]) == 2 and card["cover"] for card in cards), cards
    assert vhdraw.payoff_limit(project)[0] == 6
    assert "Start with a frame" in run(cli, "know", "--show", REFERENCE + "#工作流")
    assert "Start with a frame" in readpath.text(REFERENCE)
    assert any(row["type"] == QUALIFIED for row in readpath.table())

    # A marker alone still works, and standard projects use the existing gate guard.
    write(brief, source.replace(f"- Type doc: `{REFERENCE}`\n", "").replace("- Effort: quick ", "- Effort: standard "))
    assert "2" in gatecheck.not_on_record(project, "3")
    assert vhdraw.payoff_limit(project)[0] == 6


def main():
    native = [sys.executable, str(ROOT / "tools/cli.py")] if os.name == "nt" else [str(ROOT / "bin/ovh")]
    loader = [sys.executable, str(ROOT / "tools/video_types.py")]
    with tempfile.TemporaryDirectory(prefix="ovh-types-") as td:
        tmp = Path(td).resolve()
        store, linked = tmp / "packs", tmp / "linked types 空格"
        with patch.dict(os.environ, {"OVH_PACKS_DIR": str(store), "OVH_ACTIVITY_AGENT": "0"}):
            aliases()
            core = video_types.resolve("short")
            write(tmp / "legacy/BRIEF.md", f"# BRIEF\n\n<!-- from {core['marker']}（adapted） -->\n")
            assert vhdraw.payoff_limit(tmp / "legacy") == (core["payoff"]["seconds"], core["payoff"]["note"])
            kind = json.loads((ROOT / "tools/schemas/fixtures/types.good-pack.json").read_text(encoding="utf-8"))
            kind["label"] = "A pack's label with $(false) and `false`"
            kind["brief_intro"] = ["The pack's own note."]
            kind["num"] = "13"
            type_file = pack(linked, kind)
            project_checks(native, tmp / "native", linked)
            if os.name != "nt":
                bash = [os.environ.get("VH_BASH", "bash"), str(ROOT / "bin/vh")]
                project_checks(bash, tmp / "bash", linked)
            entry = json.loads(run(loader, "get", QUALIFIED, "--json"))
            for word in (NAME, "13", "demo", QUALIFIED, REFERENCE):
                assert video_types.resolve(word) == entry, word
            assert video_types.resolve("short") == core and video_types.resolve("02") == core
            assert [r for r in video_types.visible() if r["layer"] == "builtin"] == [dict(t, overrides=[]) for t in video_types.core_types()]

            installed = store / "example/film-types@1.0.0"
            pack(installed, dict(kind, label="installed"))
            local = tmp / "local-project"
            pack(local / ".ovh/packs/example/film-types", dict(kind, label="project"))
            assert video_types.resolve("demo", local)["layer"] == "project"
            assert video_types.resolve(QUALIFIED)["layer"] == "linked"
            assert f"{PACK}:{NAME}" in video_types.visible(local)[0]["overrides"]

            other = tmp / "other"
            pack(other, dict(kind, id="other", num=None), ident="@example/other")
            run(native, "pack", "add", other, "--link")
            try:
                video_types.resolve("demo")
            except pack_roots.NameConflict as e:
                assert QUALIFIED in str(e) and "@example/other:other" in str(e)
            else:
                raise AssertionError("an alias collision in the linked layer was accepted")

            unversioned = dict(kind)
            del unversioned["version"]
            for invalid, problem in (
                    (unversioned, "no version"),
                    (dict(kind, version=2), "$.version: 2 is none of [1]"),
                    (dict(kind, version="1"), '$.version: "1" is none of [1]'),
                    (dict(kind, version=True), "$.version: true is none of [1]"),
                    ({"version": 1, "note": "Core catalog", "types": [kind]}, "no id")):
                write(type_file, invalid)
                error = json.loads(run(native, "pack", "check", linked, "--json", rc=1))["error"]
                assert f"types/{NAME}/type.json:" in error["message"] and problem in error["message"], error
                assert video_types.resolve(QUALIFIED)["layer"] == "installed"

            write(type_file, dict(kind, num="02"))
            denied = json.loads(run(native, "pack", "check", linked, "--json", rc=1))
            assert "cannot reuse a Core number" in denied["error"]["message"], denied
            assert video_types.resolve("02") == core and video_types.resolve(QUALIFIED)["layer"] == "installed"
            run(native, "pack", "remove", PACK)
            assert video_types.resolve(QUALIFIED)["layer"] == "installed"
    print("type versions, aliases, layers, reserved numbers, portable paths, and pack project flow pass")


if __name__ == "__main__":
    main()
