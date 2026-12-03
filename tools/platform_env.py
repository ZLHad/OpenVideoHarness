"""Cross-platform config/cache directories, browser discovery, and system font directories (stdlib only).

POSIX keeps XDG_CONFIG_HOME / XDG_CACHE_HOME (ignoring relative values, per the XDG spec) with ~/.config and ~/.cache
defaults. Windows honors absolute XDG_* overrides first, then APPDATA / LOCALAPPDATA, and searches trusted Windows
Chrome, Chromium, Edge, and Fonts locations without searching the current working directory.
"""
import os
import posixpath
import re
import shutil
import sys
from pathlib import Path, PurePosixPath, PureWindowsPath


def is_abs(value, platform=None):
    """True when value is an absolute path on platform (rejects Windows drive-relative '\\foo')."""
    if not value:
        return False
    plat = sys.platform if platform is None else platform
    return PureWindowsPath(value).is_absolute() if plat == "win32" else posixpath.isabs(value)


def _is_abs(value, platform):
    return is_abs(value, platform)


def _join(base, *parts, platform):
    if platform == "win32" and sys.platform != "win32":
        return PureWindowsPath(base, *parts)
    if platform != "win32" and sys.platform == "win32":
        return PurePosixPath(base, *parts)
    return Path(base).joinpath(*parts)


def _home(home, platform):
    return Path.home() if home is None else home


def config_dir(app="ovh", *, env=None, platform=None, home=None):
    """Machine-level config directory (~/.config/<app> on POSIX; %APPDATA%\\<app> on Windows; XDG_CONFIG_HOME wins)."""
    e = os.environ if env is None else env
    plat = sys.platform if platform is None else platform
    xdg = e.get("XDG_CONFIG_HOME") or ""
    if _is_abs(xdg, plat):
        base = xdg
    elif plat == "win32" and _is_abs(e.get("APPDATA") or "", plat):
        base = e["APPDATA"]
    else:
        base = _join(_home(home, plat), ".config", platform=plat)
    return _join(base, app, platform=plat) if app else _join(base, platform=plat)


def cache_dir(app="ovh", *, env=None, platform=None, home=None):
    """Machine-level cache directory (~/.cache/<app> on POSIX; %LOCALAPPDATA%\\<app> on Windows; XDG_CACHE_HOME wins)."""
    e = os.environ if env is None else env
    plat = sys.platform if platform is None else platform
    xdg = e.get("XDG_CACHE_HOME") or ""
    if _is_abs(xdg, plat):
        base = xdg
    elif plat == "win32" and _is_abs(e.get("LOCALAPPDATA") or "", plat):
        base = e["LOCALAPPDATA"]
    else:
        base = _join(_home(home, plat), ".cache", platform=plat)
    return _join(base, app, platform=plat) if app else _join(base, platform=plat)


def _win_trusted_path_candidates(env, names):
    """Search explicit absolute PATH entries only (never empty/relative/CWD, preventing project-local binary hijacking)."""
    raw = env.get("PATH") or env.get("Path") or ""
    out = []
    for entry in raw.split(";"):
        d = entry.strip().strip('"')
        if not d or not PureWindowsPath(d).is_absolute():
            continue
        for name in names:
            out.append(str(_join(d, name, platform="win32")))
    return out


def which(name, *, env=None, platform=None, isfile=None):
    """Find an executable on PATH without ever searching Windows CWD or relative PATH entries."""
    if not name:
        return None
    e = os.environ if env is None else env
    plat = sys.platform if platform is None else platform
    exists = os.path.isfile if isfile is None else isfile
    if plat != "win32":
        hit = shutil.which(name, path=e.get("PATH")) if env is not None else shutil.which(name)
        return os.path.abspath(hit) if hit else None
    s = str(name)
    if "/" in s or "\\" in s or ":" in s:
        return s if (_is_abs(s, plat) and exists(s)) else None
    pathext_raw = e.get("PATHEXT") or ".COM;.EXE;.BAT;.CMD"
    exts = [x.strip().lower() for x in pathext_raw.split(";") if x.strip().startswith(".")]
    low = s.lower()
    names = [s] if any(low.endswith(ext) for ext in exts) else [s + ext for ext in exts] + [s]
    for cand in _win_trusted_path_candidates(e, names):
        if exists(cand):
            return cand
    return None


def resolve_exe(name, env_var=None, *, env=None, platform=None, fallback_bare=True):
    """Resolve an executable from an optional env override or trusted PATH (never Windows CWD)."""
    e = os.environ if env is None else env
    plat = sys.platform if platform is None else platform
    if env_var:
        given = (e.get(env_var) or "").strip()
        if given:
            exp = os.path.expanduser(given)
            if "/" in exp or "\\" in exp or (plat == "win32" and ":" in exp):
                if _is_abs(exp, plat) and os.path.isfile(exp):
                    return exp
                if plat != "win32" and os.path.isfile(exp):
                    return os.path.abspath(exp)
            else:
                hit = which(exp, env=e, platform=plat)
                if hit:
                    return hit
    found = which(name, env=e, platform=plat)
    return found if found else (name if fallback_bare else None)


def _playwright_chrome_candidates(env, plat, home):
    """Playwright-managed Chromium and headless-shell builds under PLAYWRIGHT_BROWSERS_PATH or platform cache (newest first)."""
    roots = []
    pw = (env.get("PLAYWRIGHT_BROWSERS_PATH") or "").strip()
    if pw and pw != "0":
        if plat != "win32" or _is_abs(pw, plat):
            roots.append(pw)
    if plat == "win32":
        la = env.get("LOCALAPPDATA") or ""
        if _is_abs(la, plat):
            roots.append(str(_join(la, "ms-playwright", platform=plat)))
        if home is not None or sys.platform == "win32":
            roots.append(str(_join(_home(home, plat), "AppData", "Local", "ms-playwright", platform=plat)))
        full_rels = (("chrome-win64", "chrome.exe"), ("chrome-win", "chrome.exe"))
        shell_rels = (
            ("chrome-headless-shell-win64", "chrome-headless-shell.exe"),
            ("chrome-headless-shell-win32", "chrome-headless-shell.exe"),
            ("chrome-win", "headless_shell.exe"),
        )
    else:
        h = _home(home, plat)
        if plat == "darwin":
            roots.append(str(_join(h, "Library", "Caches", "ms-playwright", platform=plat)))
        else:
            xdg = env.get("XDG_CACHE_HOME") or ""
            if _is_abs(xdg, plat):
                roots.append(str(_join(xdg, "ms-playwright", platform=plat)))
        roots.append(str(_join(h, ".cache", "ms-playwright", platform=plat)))
        if plat == "darwin":
            full_rels = (
                ("chrome-mac-arm64", "Google Chrome for Testing.app", "Contents", "MacOS", "Google Chrome for Testing"),
                ("chrome-mac-x64", "Google Chrome for Testing.app", "Contents", "MacOS", "Google Chrome for Testing"),
                ("chrome-mac-arm64", "Chromium.app", "Contents", "MacOS", "Chromium"),
                ("chrome-mac", "Chromium.app", "Contents", "MacOS", "Chromium"),
            )
            shell_rels = (
                ("chrome-headless-shell-mac-arm64", "chrome-headless-shell"),
                ("chrome-headless-shell-mac-x64", "chrome-headless-shell"),
                ("chrome-mac", "headless_shell"),
            )
        else:
            full_rels = (("chrome-linux64", "chrome"), ("chrome-linux", "chrome"))
            shell_rels = (
                ("chrome-headless-shell-linux64", "chrome-headless-shell"),
                ("chrome-headless-shell-linux-arm64", "chrome-headless-shell"),
                ("chrome-linux", "headless_shell"),
            )
    full_out, shell_out = [], []
    seen = set()
    for root in roots:
        if not root or root in seen:
            continue
        seen.add(root)
        if not os.path.isdir(root):
            continue
        full_revs, shell_revs = [], []
        try:
            for name in os.listdir(root):
                m = re.fullmatch(r"chromium-(\d+)", name)
                if m:
                    full_revs.append((int(m.group(1)), name))
                    continue
                ms = re.fullmatch(r"chromium_headless_shell-(\d+)", name)
                if ms:
                    shell_revs.append((int(ms.group(1)), name))
        except OSError:
            continue
        for _, name in sorted(full_revs, reverse=True):
            for rel in full_rels:
                full_out.append(str(_join(root, name, *rel, platform=plat)))
        for _, name in sorted(shell_revs, reverse=True):
            for rel in shell_rels:
                shell_out.append(str(_join(root, name, *rel, platform=plat)))
    return full_out + shell_out


def chrome_candidates(*, env=None, platform=None, which=None, home=None):
    """Ordered candidate paths for Chrome / Chromium / Edge / Playwright Chromium (CHROME_PATH first when set)."""
    e = os.environ if env is None else env
    plat = sys.platform if platform is None else platform
    find = shutil.which if which is None else which
    given = e.get("CHROME_PATH") or ""
    if given:
        if plat == "win32" and not _is_abs(given, plat):
            return []
        return [given]
    out = []
    if plat == "win32":
        roots = [e.get(k) for k in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")
                 if _is_abs(e.get(k) or "", plat)]
        rels = (
            ("Google", "Chrome", "Application", "chrome.exe"),
            ("Chromium", "Application", "chrome.exe"),
            ("Microsoft", "Edge", "Application", "msedge.exe"),
        )
        for root in roots:
            for rel in rels:
                out.append(str(_join(root, *rel, platform=plat)))
        out.extend(_win_trusted_path_candidates(e, ("chrome.exe", "msedge.exe", "chromium.exe")))
    else:
        for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
            hit = find(name)
            if hit:
                out.append(hit)
        if plat == "darwin":
            out.append("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
    out.extend(_playwright_chrome_candidates(e, plat, home))
    return list(dict.fromkeys(out))


def find_chrome(*, env=None, platform=None, which=None, home=None):
    """First existing runnable Chrome/Chromium/Edge/Playwright Chromium binary on this machine, or None."""
    plat = sys.platform if platform is None else platform
    for p in chrome_candidates(env=env, platform=plat, which=which, home=home):
        if not p or not os.path.isfile(p):
            continue
        if plat == "win32" or os.access(p, os.X_OK):
            return p
    return None


def font_folders(*, platform=None, home=None, env=None):
    """System and user font directories for the target platform."""
    plat = sys.platform if platform is None else platform
    e = os.environ if env is None else env
    if plat == "darwin":
        h = _home(home, plat)
        fixed = [_join("/System/Library/Fonts", platform=plat),
                 _join("/Library/Fonts", platform=plat),
                 _join(h, "Library", "Fonts", platform=plat)]
        assets = sorted(Path("/System/Library/AssetsV2").glob("com_apple_MobileAsset_Font*")) if sys.platform == "darwin" else []
        return fixed + assets
    if plat == "win32":
        windir = e.get("WINDIR") or e.get("SystemRoot") or r"C:\Windows"
        if not _is_abs(windir, plat):
            windir = r"C:\Windows"
        la = e.get("LOCALAPPDATA") or ""
        local = la if _is_abs(la, plat) else _join(_home(home, plat), "AppData", "Local", platform=plat)
        return [
            _join(windir, "Fonts", platform=plat),
            _join(local, "Microsoft", "Windows", "Fonts", platform=plat),
        ]
    h = _home(home, plat)
    return [
        _join("/usr/share/fonts", platform=plat),
        _join("/usr/local/share/fonts", platform=plat),
        _join(h, ".fonts", platform=plat),
        _join(h, ".local", "share", "fonts", platform=plat),
    ]
