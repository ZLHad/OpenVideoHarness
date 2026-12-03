"""Cross-platform config/cache directories, browser discovery, and system font directories (stdlib only).

POSIX keeps XDG_CONFIG_HOME / XDG_CACHE_HOME (ignoring relative values, per the XDG spec) with ~/.config and ~/.cache
defaults. Windows honors absolute XDG_* overrides first, then APPDATA / LOCALAPPDATA, and searches trusted Windows
Chrome, Chromium, Edge, and Fonts locations without searching the current working directory.
"""
import os
import posixpath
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
        return shutil.which(name, path=e.get("PATH")) if env is not None else shutil.which(name)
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


def chrome_candidates(*, env=None, platform=None, which=None):
    """Ordered candidate paths for Chrome / Chromium / Edge (CHROME_PATH first when set)."""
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
    return list(dict.fromkeys(out))


def find_chrome(*, env=None, platform=None, which=None):
    """First existing runnable Chrome/Chromium/Edge binary on this machine, or None."""
    plat = sys.platform if platform is None else platform
    for p in chrome_candidates(env=env, platform=plat, which=which):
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
