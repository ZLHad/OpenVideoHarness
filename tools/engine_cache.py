"""Locate and install pinned HyperFrames packages (standard library only)."""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

import ovh_filelock
import platform_env
import settings

ROOT = Path(__file__).resolve().parent.parent
SWATCH = ROOT / "styles/_swatch"
PACKAGE = Path("node_modules/hyperframes")
DEFAULT_VERSION = "0.8.202"
HF_ENV = {"HYPERFRAMES_SKIP_SKILLS": "1", "DO_NOT_TRACK": "1", "HYPERFRAMES_NO_UPDATE_CHECK": "1"}
EXACT = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
                   r"(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?")


def default_version():
    return os.environ.get("HYPERFRAMES_VERSION") or DEFAULT_VERSION


def exact_version(value):
    return isinstance(value, str) and EXACT.fullmatch(value) is not None


def cache_root():
    override = os.environ.get("OVH_ENGINE_CACHE")
    return Path(override).expanduser().resolve() if override else platform_env.cache_dir("ovh") / "engines"


def shared_folder(version):
    if not exact_version(version):
        raise ValueError(f"HyperFrames needs an exact version, got {version!r}")
    return cache_root() / f"hyperframes@{version}"


def package_json(folder):
    try:
        data = json.loads((folder / "package.json").read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def declared_version(folder):
    data = package_json(folder)
    for key in ("devDependencies", "dependencies"):
        deps = data.get(key)
        if isinstance(deps, dict) and "hyperframes" in deps:
            return deps["hyperframes"]
    return None


def bin_path(folder, name="hyperframes"):
    return folder / "node_modules" / ".bin" / (name + (".cmd" if sys.platform == "win32" else ""))


def cli_path(folder):
    exe = bin_path(folder)
    if exe.is_file() and (sys.platform == "win32" or os.access(exe, os.X_OK)):
        return exe
    if sys.platform == "win32" and exe.with_suffix(".exe").is_file():
        return exe.with_suffix(".exe")
    return None


def installed_version(folder):
    value = package_json(folder / PACKAGE).get("version")
    return value if isinstance(value, str) else None


def _complete(folder, version):
    return installed_version(folder) == version and bin_path(folder).is_file() and cli_path(folder) is not None


def ensure_command(version):
    python = "python" if sys.platform == "win32" else "python3"
    return f"{python} tools/engine_cache.py ensure {version}"


@dataclass(frozen=True)
class Resolution:
    folder: Path | None
    source: str
    version: str | None
    pin: str | None
    reason: str
    fix: str | None = None

    @property
    def cli(self):
        return cli_path(self.folder) if self.folder else None

    def record(self):
        cli = self.cli
        return dict(folder=self.folder.as_posix() if self.folder else None, cli=cli.as_posix() if cli else None,
                    source=self.source, version=self.version, pin=self.pin, reason=self.reason, fix=self.fix)

    def message(self):
        used = f"{self.version or 'unknown version'} ({self.source}) · " if self.folder else "missing · "
        return f"HyperFrames {used}{self.reason}" + (f". Run {self.fix}" if self.fix else "")


def where(folder):
    """Prefer a local or ancestor install, then the exact shared pin, then the repository swatch."""
    start = Path(folder).expanduser().resolve()
    if start.is_file():
        start = start.parent
    candidates = (start, *start.parents)
    # Nested pages and out/ files use their project's package.json too.
    declared = next((v for d in candidates if (v := declared_version(d)) is not None), None)
    pin = declared if exact_version(declared) else None
    swatch = SWATCH.resolve()
    for d in candidates:
        if (d / PACKAGE).is_dir():
            if d == swatch:
                return Resolution(d, "swatch", installed_version(d), pin, f"swatch install at {d.as_posix()}")
            reason = f"project install at {d.as_posix()}" if d == start else f"ancestor install at {d.as_posix()}"
            return Resolution(d, "local", installed_version(d), pin, reason)
    if pin:
        shared = shared_folder(pin)
        if _complete(shared, pin):
            return Resolution(shared, "shared", pin, pin, f"package.json pins {pin} · {shared.as_posix()}")
        reason, fix = f"package.json pins {pin}, which is missing from the shared cache", ensure_command(pin)
    else:
        reason = "no local install or exact package.json pin"
        fix = "bin/vh setup" if (start / "hyperframes.json").is_file() or start == swatch else f"bin/vh hf-init {shlex.quote(start.as_posix())}"
    # The swatch stands in only at the pinned version: another HyperFrames could draw the same film differently.
    if (swatch / PACKAGE).is_dir() and (not pin or installed_version(swatch) == pin):
        return Resolution(swatch, "swatch", installed_version(swatch), pin, f"fallback at {swatch.as_posix()} · {reason}", None)
    if (swatch / PACKAGE).is_dir():
        reason += f" · the swatch install is {installed_version(swatch) or 'of an unknown version'}, not {pin}"
    else:
        reason += " · no swatch install"
    return Resolution(None, "missing", None, pin, reason, fix)


def film_modules(folder):
    """The OVH_HF_MODULES value a launcher passes to the Node film host."""
    install = where(folder)
    return install.folder.as_posix() if install.folder else ""


def npm_prefix_env(cwd):
    """Keep a project's registry when npm's --prefix moves the install out of it."""
    if not (os.environ.get("npm_config_registry") or os.environ.get("NPM_CONFIG_REGISTRY")):
        for config in settings._upward(cwd, [".npmrc"]):
            registry = settings._ini(config, "registry")
            if registry is not None:
                return {"npm_config_registry": registry}
    return {}


def ensure(version, *, cwd=None, run=None):
    """Install once under the version's lock. Publish only a completed npm tree."""
    dest = shared_folder(version)
    root = dest.parent
    try:
        if _complete(dest, version):
            return dest
        with ovh_filelock.hold(root / f"{dest.name}.lock"):
            if _complete(dest, version):
                return dest
            npm = platform_env.which("npm")
            if not npm:
                raise RuntimeError("npm not found (install Node 22+)")
            with tempfile.TemporaryDirectory(prefix=f".{dest.name}-", dir=root) as tmp:
                cmd = [npm, "install", "--prefix", tmp, "--no-save", "--no-fund", "--no-audit", "--loglevel=error", f"hyperframes@{version}"]
                env = npm_prefix_env(cwd or Path.cwd())
                if run:
                    r = run(cmd, cwd=cwd, env=env, capture=True)
                else:
                    r = subprocess.run(cmd, cwd=cwd, env={**os.environ, **env}, capture_output=True,
                                       encoding="utf-8", errors="replace")
                if r.returncode:
                    last = "\n".join(((r.stdout or "") + "\n" + (r.stderr or "")).strip().splitlines()[-6:])
                    raise RuntimeError(f"npm exited {r.returncode}" + (f"\n{last}" if last else ""))
                if not _complete(Path(tmp), version):
                    raise RuntimeError("npm did not produce a complete HyperFrames install")
                if dest.exists():
                    shutil.rmtree(dest)
                Path(tmp).rename(dest)
        return dest
    except (OSError, RuntimeError) as exc:
        raise RuntimeError(f"could not install HyperFrames {version}: {exc}\nRetry later: {ensure_command(version)}") from exc


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("ensure", help="install an exact version in the shared cache").add_argument("version")
    locate = sub.add_parser("where", help="find the folder containing a project's HyperFrames")
    locate.add_argument("folder")
    fmt = locate.add_mutually_exclusive_group()
    fmt.add_argument("--shell", action="store_true", help="print just the folder on stdout; send the explanation to stderr")
    fmt.add_argument("--json", action="store_true", help="print folder, cli, source, version, pin, reason and fix")
    args = parser.parse_args(argv)
    if args.command == "ensure":
        settings.follow(settings.mirror())
        try:
            print(ensure(args.version).as_posix())
        except (RuntimeError, ValueError) as exc:
            print(exc, file=sys.stderr)
            return 1
        return 0
    install = where(args.folder)
    if args.json:
        print(json.dumps(install.record(), ensure_ascii=False))
    else:
        if args.shell and install.folder:
            print(install.folder.as_posix())
        print(install.message(), file=sys.stderr if args.shell or not install.folder else sys.stdout)
    return 0 if install.folder else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
