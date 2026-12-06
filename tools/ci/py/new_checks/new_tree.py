"""Compare the full project trees made by bin/vh and ovh in the same checkout."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
DATE = "2026-01-02"
TYPES = ("math", "short", "promo", "mv", "data", "paper", "handdrawn", "meme", "edit", "long", "recap", "tutorial")


def offline(tmp):
    (tmp / "sitecustomize.py").write_text(
        "import datetime\nclass FrozenDate(datetime.date):\n"
        "    @classmethod\n    def today(cls):\n        return cls(2026, 1, 2)\n"
        "datetime.date = FrozenDate\n", encoding="utf-8")
    subprocess.run([sys.executable, str(ROOT / "tools/ci/fixtures/hyperframes_npm.py"), "make", str(tmp)], check=True)
    if os.name != "nt":
        tool = tmp / "date"
        tool.write_text(f'#!/bin/sh\ncase "$1" in +%F) echo {DATE} ;; *) exec /bin/date "$@" ;; esac\n', encoding="utf-8")
        tool.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OVH_ACTIVITY_", "OVH_MIRROR"))}
    return dict(env, PATH=str(tmp) + os.pathsep + env.get("PATH", ""), PYTHONPATH=str(tmp), PYTHONUTF8="1",
                OVH_ACTIVITY_AGENT="0", OVH_PACKS_DIR=str(tmp / "packs"), OVH_ENGINE_CACHE=str(tmp / "engines"), XDG_CONFIG_HOME=str(tmp / "config"),
                APPDATA=str(tmp / "config"))


def stable_bytes(path, rel, parent):
    data = path.read_bytes()
    if rel == ".ovh/project.json":
        data = re.sub(rb'("(?:id|created)": ")[^"]+', rb'\1<fixed>', data)
    if rel == ".ovh/activity.jsonl":
        # Only the machine-specific values differ between invocations of the same CLI.
        data = re.sub(rb'("(?:run|cwd|project)":"|"(?:run|cwd|project)": ")[^"]+', rb'\1<fixed>', data)
        data = re.sub(rb'("(?:t|pid|duration)": *)[0-9.]+', rb'\g<1>0', data)
        data = data.replace(json.dumps(str(parent), ensure_ascii=False)[1:-1].encode(), b"<dir>")
    if os.name == "nt" and b"\0" not in data:
        # Windows checkout and text writes can use CRLF.
        data = data.replace(b"\r\n", b"\n")
    return data


def capture(entry, root):
    if os.name == "nt":
        command = [str(root / f"bin/{entry}.cmd")]
    elif entry == "vh":
        command = [os.environ.get("VH_BASH", "bash"), str(root / "bin/vh")]
    else:
        command = [str(root / "bin/ovh")]
    trees = {}
    with tempfile.TemporaryDirectory(prefix="ovh-new-tree-") as td:
        tmp = Path(td).resolve()
        env = offline(tmp)
        for kind in TYPES:
            parent = tmp / kind
            r = subprocess.run([*command, "new", kind, "x", "--dir", str(parent)], env=env, cwd=tmp,
                               capture_output=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=45)
            assert r.returncode == 0, f"{entry} new {kind}: {r.returncode}\n{r.stdout}\n{r.stderr}"
            project = parent / f"{DATE}-x"
            assert list(parent.iterdir()) == [project], f"{entry} new {kind} did not make {project.name}"
            tree = {}
            for path in sorted(project.rglob("*")):
                rel = path.relative_to(project).as_posix()
                assert not path.is_symlink(), rel
                tree[rel] = None if path.is_dir() else hashlib.sha256(stable_bytes(path, rel, parent)).hexdigest()
            trees[kind] = tree
    return trees


def main():
    vh_trees = capture("vh", ROOT)
    ovh_trees = capture("ovh", ROOT)
    for kind, vh_tree in vh_trees.items():
        ovh_tree = ovh_trees[kind]
        different = sorted(path for path in vh_tree.keys() | ovh_tree.keys()
                           if path not in vh_tree or path not in ovh_tree or vh_tree[path] != ovh_tree[path])
        assert not different, f"new {kind}: bin/vh and ovh differ in paths or bytes: {', '.join(different)}"
    print(f"new: all {len(vh_trees)} project trees match between bin/vh and ovh")


if __name__ == "__main__":
    main()
