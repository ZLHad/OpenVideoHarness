"""Find HyperFrames' rendering browser and install it from the configured mirror when needed."""
import json
import os
import platform
import re
import shlex
import subprocess
import sys
from pathlib import Path

import engine_cache
import platform_env

ROOT = Path(__file__).resolve().parent.parent
PUPPETEER_BROWSERS = "3.2.3"


def _old_mac():
    if sys.platform != "darwin":
        return False
    try:
        return int(platform.release().split(".")[0]) < 22
    except (ValueError, IndexError):
        return False


def _shell_folder(cache_dir, want=""):
    d = Path(cache_dir)
    if not d.is_dir():
        return None
    cap = 150 if _old_mac() else 0
    cands = []
    for entry in d.iterdir():
        if not entry.is_dir():
            continue
        name = entry.name
        ver = name.split("-", 1)[1] if "-" in name else name
        if want and ver != want:
            continue
        nums = tuple(int(x) for x in re.findall(r"\d+", ver))
        if not nums or (cap and nums[0] > cap):
            continue
        cands.append((nums, entry))
    for _, entry in sorted(cands, key=lambda x: x[0], reverse=True):
        for exe_name in ("chrome-headless-shell.exe", "chrome-headless-shell"):
            for hit in entry.rglob(exe_name):
                if hit.is_file():
                    return entry
    return None


def chrome_pin(start_dir):
    mod = engine_cache.where(start_dir or ".").folder
    return _chrome_pin(mod) if mod else None


def _chrome_pin(mod):
    dist = mod / engine_cache.PACKAGE / "dist"
    if not dist.is_dir():
        return None
    key = "MACOS_12_CHROME_VERSION" if _old_mac() else "CHROME_VERSION"
    pat = re.compile(rf'var {key} = "([0-9][0-9.]*)"')
    files = []
    first = dist / "renderSetupWorker.js"
    if first.is_file():
        files.append(first)
    files.extend(p for p in sorted(dist.glob("*.js")) if p != first)
    for f in files:
        try:
            m = pat.search(f.read_text(encoding="utf-8", errors="replace"))
            if m:
                return m.group(1)
        except OSError:
            continue
    return None


def managed_chrome(start_dir=""):
    p = os.environ.get("HYPERFRAMES_BROWSER_PATH") or os.environ.get("PRODUCER_HEADLESS_SHELL_PATH")
    if p and os.path.isfile(p) and (sys.platform == "win32" or os.access(p, os.X_OK)):
        return p
    pin = chrome_pin(start_dir) or ""
    folder = _shell_folder(Path.home() / ".cache" / "hyperframes" / "chrome" / "chrome-headless-shell", pin)
    return str(folder) if folder else None


def _headless_shell(start_dir=""):
    p = managed_chrome(start_dir) or _shell_folder(Path.home() / ".cache" / "puppeteer" / "chrome-headless-shell")
    if not p:
        return None
    pp = Path(p)
    if pp.is_file():
        return str(pp)
    for exe_name in ("chrome-headless-shell.exe", "chrome-headless-shell"):
        for hit in pp.rglob(exe_name):
            if hit.is_file():
                return str(hit)
    return None


def chrome_hint(target_dir=""):
    target = Path(target_dir).as_posix() if target_dir else "<project>"
    if target_dir:
        target = subprocess.list2cmdline([target]) if sys.platform == "win32" else shlex.quote(target)
    if os.environ.get("OVH_MIRROR") == "cn":
        return f"bin/vh settings chrome {target} (from the mirror)"
    return f"bin/vh hf run {target} browser ensure"


def install_mirror(start_dir="."):
    if os.environ.get("OVH_MIRROR") != "cn":
        return True
    m = engine_cache.where(start_dir).folder
    if not m:
        return True
    pin = _chrome_pin(m)
    if not pin:
        return True
    if _shell_folder(Path.home() / ".cache" / "hyperframes" / "chrome" / "chrome-headless-shell", pin):
        return True
    base = ""
    try:
        for line in (ROOT / "tools" / "mirrors.txt").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[0] == "chrome":
                base = parts[3]
                break
    except OSError:
        pass
    if not base:
        return False
    local_bin = engine_cache.bin_path(m, "browsers")
    if local_bin.is_file():
        cmd = [str(local_bin)]
    else:
        npx = platform_env.which("npx")
        if not npx:
            return False
        cmd = [npx, "--yes", f"@puppeteer/browsers@{PUPPETEER_BROWSERS}"]
    print(f"→ HyperFrames' Chrome {pin} from the mirror ({base}, about 93 MB), into ~/.cache/hyperframes/chrome, where its first render looks", file=sys.stderr)
    dest = str(Path.home() / ".cache" / "hyperframes" / "chrome")
    r = subprocess.run(cmd + ["install", f"chrome-headless-shell@{pin}", "--path", dest, "--base-url", base],
                       cwd=str(m), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if r.returncode != 0:
        print("\033[33m!\033[0m HyperFrames' Chrome did not come from the mirror; the first render tries its own download "
              "(bin/vh settings chrome tries again)", file=sys.stderr)
        return False
    return True


def find_chrome(start_dir=""):
    """Choose the configured, managed, or system Chrome for a page or swatch."""
    b = os.environ.get("CHROME_PATH") or ""
    if b and os.path.isfile(b) and (sys.platform == "win32" or os.access(b, os.X_OK)):
        return b
    b = _headless_shell(start_dir)
    if not b and os.environ.get("OVH_MIRROR") == "cn":
        install_mirror(start_dir or ".")
        b = _headless_shell(start_dir)
    return b or platform_env.find_chrome()


def patch_source(args):
    """The page a patch draws, including when the movie was rendered outside the project."""
    opts, film = {}, None
    tokens = iter(args)
    for arg in tokens:
        key, eq, value = arg.partition("=")
        if key in ("--in-place", "--keep", "-h", "--help"):
            continue
        if key.startswith("-"):
            opts[key] = value if eq else next(tokens, "")
        elif film is None:
            film = arg
    if opts.get("--page"):
        return Path(opts["--page"]).parent
    if film:
        sidecar = Path(opts.get("--sidecar") or f"{film}.render.json")
        try:
            if not opts.get("--sidecar") and not sidecar.is_file():   # a film bin/vh mux put sound on: the picture's record it kept
                import versions
                page = (versions.picture_record(film) or {})["page"]
            else:
                page = json.loads(sidecar.read_text(encoding="utf-8"))["page"]
            if isinstance(page, str) and page:
                return (sidecar.parent / page).parent
        except (OSError, ValueError, KeyError, TypeError):
            pass   # patch reports the sidecar error itself
    return None


def main(argv):
    if len(argv) < 2:
        print("usage: hf_browser.py pin|hint|mirror|patch-source <folder>", file=sys.stderr)
        return 2
    cmd, target, *rest = argv
    if cmd == "pin":
        pin = chrome_pin(target)
        if pin:
            print(pin)
        return 0 if pin else 1
    if cmd == "hint":
        print(chrome_hint(target))
        return 0
    if cmd == "mirror":
        return 0 if install_mirror(target) else 1
    if cmd == "patch-source":
        print(patch_source(rest) or target)
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
