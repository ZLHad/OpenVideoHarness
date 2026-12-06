"""Offline npm/npx stand-ins for the HyperFrames scaffold checks."""
import json
import os
import shlex
import sys
import time
from pathlib import Path


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")


def shim(folder, name, command):
    args = [sys.executable, str(Path(__file__).resolve()), command]
    if sys.platform == "win32":
        from subprocess import list2cmdline

        path = folder / f"{name}.cmd"
        put(path, f"@{list2cmdline(args)} %*\n")
    else:
        path = folder / name
        put(path, f'#!/bin/sh\nexec {shlex.join(args)} "$@"\n')
        path.chmod(0o755)


def log(tool, args):
    if path := os.environ.get("OVH_TEST_HF_LOG"):
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps({"tool": tool, "args": args, "cwd": Path.cwd().as_posix(),
                                "registry": os.environ.get("npm_config_registry")}) + "\n")


def npm(args):
    if args[0] == "install" and all(arg.startswith("-") for arg in args[1:]):
        return 0   # hand-drawn scaffold in the two-entry comparison
    prefix = Path(args[args.index("--prefix") + 1]) if "--prefix" in args else Path.cwd()
    name, _, version = args[-1].partition("@")
    if name == "gsap":
        put(prefix / "node_modules/gsap/dist/gsap.min.js", "window.fixtureGsap = true;\n")
    elif name == "hyperframes":
        package = prefix / "node_modules/hyperframes"
        put(package / "package.json", {"name": name, "version": version})
        if os.environ.get("OVH_TEST_HF_FAIL"):
            print("simulated offline npm", file=sys.stderr)
            return 1
        if ready := os.environ.get("OVH_TEST_HF_READY"):
            put(Path(ready), prefix.as_posix())
            until = time.monotonic() + 20
            while not Path(ready + ".go").is_file():
                if time.monotonic() >= until:
                    raise TimeoutError("test did not release the staged install")
                time.sleep(0.02)
        shim(prefix / "node_modules/.bin", name, "hyperframes")
        if runtime := os.environ.get("OVH_TEST_HF_RUNTIME"):
            put(package / "dist/hyperframe.runtime.iife.js", Path(runtime).read_text(encoding="utf-8"))
    elif len(args) == 1 and args[0] == "--version":
        print("10.9.4")
        return 0
    else:
        raise ValueError(f"unexpected test npm args: {args}")
    if "--save-exact" in args:
        path = prefix / "package.json"
        package = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
        package.setdefault("devDependencies", {})[name] = version
        put(path, package)
    return 0


def hyperframes(args):
    if args[0] != "init":
        print(f"stand-in HyperFrames {args[0]}")
        return 0
    project = Path(args[1])
    scaffold = os.environ.get("OVH_TEST_HF_SCAFFOLD")
    html = Path(scaffold).read_text(encoding="utf-8") if scaffold else "<!doctype html><html></html>"
    put(project / "index.html", html)
    put(project / "hyperframes.json", {})
    put(project / "package.json", {"name": "hf", "private": True, "type": "module",
                                  "scripts": {"dev": "npx --yes hyperframes@0.8.202 preview"}})
    return 0


def main(command, args):
    if command == "make":
        for name in ("npm", "npx"):
            shim(Path(args[0]), name, name)
        return 0
    log(command, args)
    if command == "npm":
        return npm(args)
    return hyperframes(args[2:] if command == "npx" else args)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2:]))
