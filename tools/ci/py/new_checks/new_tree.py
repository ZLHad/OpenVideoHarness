"""Compare the full trees made by new with the recorded pre-manifest trees."""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
FIXTURE = Path(__file__).with_name("new_tree_base.json")
DATE = "2026-01-02"
TYPES = ("math", "short", "promo", "mv", "data", "paper", "handdrawn", "meme", "edit", "long", "recap", "tutorial")


def offline(tmp):
    (tmp / "sitecustomize.py").write_text(
        "import datetime\nclass FrozenDate(datetime.date):\n"
        "    @classmethod\n    def today(cls):\n        return cls(2026, 1, 2)\n"
        "datetime.date = FrozenDate\n", encoding="utf-8")
    stub = "from pathlib import Path\nPath('hf').mkdir()\nPath('hf/index.html').write_bytes(b'<!doctype html><html></html>')\nPath('hf/hyperframes.json').write_bytes(b'{}')\n"
    (tmp / "npx_stub.py").write_text(stub, encoding="utf-8")
    if os.name == "nt":
        (tmp / "npx.cmd").write_text(f'@"{sys.executable}" "%~dp0npx_stub.py"\n', encoding="utf-8")
        (tmp / "npm.cmd").write_text("@exit /b 0\n", encoding="utf-8")
    else:
        for name, content in {
            "npx": 'exec python3 "$(dirname "$0")/npx_stub.py"',
            "npm": "exit 0",
            "date": f'case "$1" in +%F) echo {DATE} ;; *) exec /bin/date "$@" ;; esac',
        }.items():
            tool = tmp / name
            tool.write_text(f"#!/bin/sh\n{content}\n", encoding="utf-8")
            tool.chmod(0o755)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("OVH_ACTIVITY_", "OVH_MIRROR"))}
    return dict(env, PATH=str(tmp) + os.pathsep + env.get("PATH", ""), PYTHONPATH=str(tmp), PYTHONUTF8="1",
                OVH_ACTIVITY_AGENT="0", OVH_PACKS_DIR=str(tmp / "packs"), XDG_CONFIG_HOME=str(tmp / "config"),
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
        # The fixture was captured on POSIX. Windows checkout and text writes can use CRLF.
        data = data.replace(b"\r\n", b"\n")
    return data


def capture(entry, root):
    if entry == "vh":
        command = [os.environ.get("VH_BASH", "bash"), str(root / "bin/vh")]
    elif os.name == "nt":
        command = [str(root / "bin/ovh.cmd")]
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
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("entry", choices=("vh", "ovh"))
    args = ap.parse_args()
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    trees = capture(args.entry, ROOT)
    for kind, tree in trees.items():
        expected = fixture[args.entry][kind]
        different = sorted(p for p in tree.keys() | expected.keys() if p not in tree or p not in expected or tree[p] != expected[p])
        assert not different, f"{args.entry} new {kind}: paths or bytes differ from {fixture['base'][:7]}: {', '.join(different)}"
    print(f"{args.entry} new: all {len(trees)} project trees match {fixture['base'][:7]}")


if __name__ == "__main__":
    main()
