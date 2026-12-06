"""Scaffold HyperFrames projects and give the scaffold local fonts and scripts.

usage: bin/vh hf-init <dir> [frame] [--local-deps] [--no-install]
       python3 tools/hfinit.py fonts <index.html>    rewrite the scaffold's stacks to local fonts (exit 1: nothing to rewrite)
       python3 tools/hfinit.py check <file.html…>    what would make HyperFrames fetch a font at render time (exit 1: some)
       python3 tools/hfinit.py mark <index.html>     put the templates' placeholder marker on the scaffold's composition
                                                     (tools/templatecheck.py; exit 1: no <body> to put it in, or already there)

HyperFrames 0.8.202 (core/dist/fonts/deterministicFonts.js) embeds the fonts a composition names when it renders: a family
with an @font-face is used as declared; a font-family whose first family is generic (sans-serif, system-ui …), directly or
through a var(), gets Inter put in front of it, fetched from Google Fonts, and so does a family with no @font-face, plain
names like Arial or Menlo included. Where Google is blocked that fetch hangs the render, the snapshot and the check. The
scaffold says `--font-display: sans-serif` (0.8.82 said `font-family: Inter, …`). `fonts` declares system fonts through
local() @font-face rules, as styles/_swatch/fonts.css does, and puts them first in those stacks.
"""
import argparse
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import engine_cache as cache
import packs_lock
import hf_browser
import platform_env

GENERIC = {"sans-serif", "serif", "monospace", "cursive", "fantasy", "system-ui", "ui-sans-serif", "ui-serif",
           "ui-monospace", "ui-rounded", "math", "emoji", "fangsong", "inherit", "initial", "unset", "revert"}
STACK = '"Helvetica Neue", "Liberation Sans", "DejaVu Sans", sans-serif;'
FACES = """\
      /* Local fonts only. At render time HyperFrames fetches a font from Google Fonts for every family without an @font-face
         (it hangs where that is blocked), lint-clean names like Arial or Menlo included, and for a stack that starts with a
         generic family (it puts Inter first). Declare each font you add like these; more macOS faces: styles/_swatch/fonts.css */
      @font-face { font-family: "Helvetica Neue"; src: local("HelveticaNeue"), local("Helvetica Neue"); font-weight: 400; }
      @font-face { font-family: "Helvetica Neue"; src: local("HelveticaNeue-Bold"), local("Helvetica Neue Bold"); font-weight: 700; }
      @font-face { font-family: "Liberation Sans"; src: local("LiberationSans"), local("Liberation Sans"); font-weight: 400; }
      @font-face { font-family: "Liberation Sans"; src: local("LiberationSans-Bold"), local("Liberation Sans Bold"); font-weight: 700; }
      @font-face { font-family: "DejaVu Sans"; src: local("DejaVuSans"), local("DejaVu Sans"); font-weight: 400; }
      @font-face { font-family: "DejaVu Sans"; src: local("DejaVuSans-Bold"), local("DejaVu Sans Bold"); font-weight: 700; }
"""


def fonts(html):
    """The scaffold with its Inter and --font-display stacks pointing at the local faces above; None when neither is there."""
    s, n = re.subn(r"font-family: Inter\b[^;]*;", "font-family: " + STACK, html)
    s, m = re.subn(r"(--font-display:)[^;]*;", lambda g: g.group(1) + " " + STACK, s)
    if not (n or m) or "<style>\n" not in s:
        return None
    return s.replace("<style>\n", "<style>\n" + FACES, 1)


MARK = ("    <!-- OVH:PLACEHOLDER: the composition below is HyperFrames' scaffold (\"Title\"); bin/vh check fails the film while this "
        "line is here: delete it once the composition is the film -->\n")


def mark(html):
    """The scaffold with the templates' placeholder marker (tools/templatecheck.py) at the top of its body; None when it has no
    <body> or carries the marker already."""
    if "OVH:PLACEHOLDER" in html or "<body>\n" not in html:
        return None
    return html.replace("<body>\n", "<body>\n" + MARK, 1)


def families(value):
    return [f.strip().strip("\"'").strip() for f in value.split(",") if f.strip()]


def problems(html):
    """Each reason HyperFrames would fetch a font for this page at render time."""
    out = [f"a stylesheet from {h} (fetched when the page loads)" for h in sorted(set(re.findall(r"fonts\.(?:googleapis|gstatic)\.com", html)))]
    props = dict(re.findall(r"(--[\w-]+)\s*:\s*([^;}]+)", html))
    declared = {f.lower() for block in re.findall(r"@font-face\s*{([^}]*)}", html) for f in re.findall(r"font-family\s*:\s*([^;]+)", block)
                for f in families(f)}
    for value in re.findall(r"(?<![\w-])font-family\s*:\s*([^;}]+)", re.sub(r"@font-face\s*{[^}]*}", "", html)):
        stack = re.sub(r"var\(\s*(--[\w-]+)\s*(?:,\s*([^)]*))?\)", lambda g: props.get(g.group(1), g.group(2) or ""), value).strip()
        fams = families(stack)
        if not fams:
            continue
        if fams[0].lower() in GENERIC:
            out.append(f"font-family: {value.strip()} starts with the generic {fams[0]}: HyperFrames puts Inter in front and fetches it")
        for f in fams:
            if f.lower() not in GENERIC and f.lower() not in declared:
                out.append(f"font-family: {value.strip()} names {f} with no @font-face: HyperFrames fetches it")
    return list(dict.fromkeys(out))


def _run(argv, *, cwd=None, env=None, capture=False):
    return subprocess.run(argv, cwd=cwd, env={**os.environ, **(env or {})}, capture_output=capture,
                          text=True, encoding="utf-8", errors="replace")


def _write_pin(path, package, pin):
    deps = package.setdefault("devDependencies", {})
    if not isinstance(deps, dict):
        raise ValueError(f"{path}: devDependencies must be an object")
    deps["hyperframes"] = pin
    regular = package.get("dependencies")
    if isinstance(regular, dict):
        regular.pop("hyperframes", None)
    data = json.dumps(package, indent=2, ensure_ascii=False) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == data:
        return
    with tempfile.TemporaryDirectory(prefix=".hf-package-", dir=path.parent) as temp:
        pending = Path(temp) / path.name
        pending.write_bytes(data.encode("utf-8"))
        if path.exists():
            shutil.copymode(path, pending)
        pending.replace(path)


def _vendor_gsap(target, work, npm, local, run, out):
    pages = {p: p.read_text(encoding="utf-8", errors="replace") for p in sorted(target.glob("*.html"))}
    version = next((m[1] for text in pages.values() if (m := re.search(r"cdn\.jsdelivr\.net/npm/gsap@([0-9.]+)", text))), None)
    if version and npm:
        if local:
            folder, opts = target, ["-D", "--save-exact"]
        else:
            folder = work / "gsap"
            folder.mkdir()
            opts = ["--prefix", str(folder), "--no-save", "--prefer-offline"]
        env = None if local else cache.npm_prefix_env(target)
        r = run([npm, "install", *opts, "--silent", "--no-fund", "--no-audit", f"gsap@{version}"], cwd=folder, env=env, capture=True)
        src = folder / "node_modules/gsap/dist/gsap.min.js"
        if r.returncode == 0 and src.is_file():
            ref = "node_modules/gsap/dist/gsap.min.js" if local else f"assets/gsap-{version}.min.js"
            if not local:
                dest = target / ref
                dest.parent.mkdir(exist_ok=True)
                if not dest.exists():
                    shutil.copy2(src, dest)
            remote = f"https://cdn.jsdelivr.net/npm/gsap@{version}/dist/gsap.min.js"
            for page, text in pages.items():
                updated = text.replace(remote, ref)
                if updated != text:
                    page.write_text(updated, encoding="utf-8")
                    pages[page] = updated
            print(f"   gsap     : {version} vendored locally ({ref}), no CDN at render time", file=out)
    for page, text in pages.items():
        if re.search(r"https?://(?:cdn\.|unpkg\.com|cdnjs\.)", text):
            print(f"! still loads from a CDN (vendor it before rendering): {page}", file=out)


def scaffold(argv, *, out=sys.stdout, run=_run):
    parser = argparse.ArgumentParser(prog="bin/vh hf-init")
    parser.add_argument("project", type=Path)
    parser.add_argument("frame", nargs="?", default="landscape")
    parser.add_argument("--local-deps", action="store_true")
    parser.add_argument("--no-install", action="store_true")
    try:
        a = parser.parse_intermixed_args(argv)
    except SystemExit as exc:
        return exc.code
    target, frame = a.project, a.frame
    presets = {"landscape": "landscape", "16:9": "landscape", "portrait": "portrait", "9:16": "portrait",
               "square": "square", "1:1": "square", "4:5": "portrait", "3:4": "portrait"}
    res, height = presets.get(frame), {"4:5": "1350", "3:4": "1440"}.get(frame)
    if not res:
        why = ("4K is a render flag (render --resolution 4k), not a frame. Scaffold landscape, portrait or square and write the composition at 1080p, so the size floors hold"
               if frame.lower() == "4k" or frame.lower().endswith(("-4k", "2160p")) else
               f"unknown frame {frame} (landscape | portrait | square | 4:5 | 3:4)")
        print(f"✗ hf-init: {why}", file=sys.stderr)
        return 2
    if not target.is_dir():
        print(f"✗ hf-init: no such project: {target}", file=sys.stderr)
        return 2
    if (target / "hyperframes.json").is_file():
        print(f"✓ HyperFrames already initialised in {target}", file=out)
        if height:
            print(f"! nothing was changed for {frame}: set the viewport, the CSS height and data-height in index.html to {height} by hand", file=out)
        return 0
    retry_args = [target.as_posix(), frame] + (["--local-deps"] if a.local_deps else [])
    retry = "bin/vh hf-init " + (subprocess.list2cmdline(retry_args) if sys.platform == "win32" else shlex.join(retry_args))
    if a.no_install:
        print(f"HyperFrames scaffold left for later (--no-install). Run {retry}", file=out)
        return 0

    package_path = target / "package.json"
    pin = cache.default_version()
    npm = platform_env.which("npm")
    try:
        if a.local_deps:
            if not cache.exact_version(pin):
                raise ValueError(f"HyperFrames needs an exact version, got {pin!r}")
            npx = platform_env.which("npx")
            if not npx or not npm:
                raise RuntimeError("hf-init --local-deps needs npm/npx (Node 22+): bin/vh doctor")
            init = [npx, "--yes", f"hyperframes@{pin}"]
        else:
            package = json.loads(package_path.read_text(encoding="utf-8-sig")) if package_path.exists() else {}
            if not isinstance(package, dict):
                raise ValueError(f"{package_path}: expected a JSON object")
            declared = cache.declared_version(target)
            if cache.exact_version(declared):
                pin = declared
            cache.shared_folder(pin)   # reject a range before writing it into the project
            _write_pin(package_path, package, pin)
            folder = cache.ensure(pin, cwd=target, run=run)
            init = [str(cache.bin_path(folder))]
        print(f"→ scaffolding HyperFrames {pin} ({f'1080x{height} from ' if height else ''}{res}) — pinned, no global skills, telemetry off", file=out)
        engine = {"version": pin, "mode": "local" if a.local_deps else "shared"}
        with packs_lock.record(target, hyperframes=engine), tempfile.TemporaryDirectory(prefix="vh-hf-") as temp:
            work = Path(temp)
            r = run([*init, "init", "hf", "--non-interactive", "--resolution", res], cwd=work, env=cache.HF_ENV, capture=True)
            scaffold_dir = work / "hf"
            idx = scaffold_dir / "index.html"
            if r.returncode or not idx.is_file() or not (scaffold_dir / "hyperframes.json").is_file():
                lines = ((r.stdout or "") + "\n" + (r.stderr or "")).strip().splitlines()[-6:]
                raise RuntimeError("hyperframes init failed (offline?)" + ("\n   " + "\n   ".join(lines) if lines else ""))

            html = idx.read_text(encoding="utf-8")
            local_fonts = fonts(html)
            html = local_fonts or html
            html = mark(html) or html
            if height:
                sized = html.replace("height=1920", f"height={height}").replace("height: 1920px", f"height: {height}px").replace('data-height="1920"', f'data-height="{height}"')
                if "1920" not in sized and sized.count(height) >= 3:
                    html = sized
                else:
                    print(f"! could not set the composition to 1080x{height}: set the viewport, the CSS height and data-height in index.html by hand", file=out)
            idx.write_text(html, encoding="utf-8")
            own_index = (target / "index.html").exists()
            skip = {"CLAUDE.md", "AGENTS.md", ".claude", ".agents", "README.md", ".git", "node_modules"}
            if not a.local_deps and package == {"devDependencies": {"hyperframes": pin}}:
                scaffold_package = cache.package_json(scaffold_dir)
                scripts = scaffold_package.get("scripts")
                if isinstance(scripts, dict):
                    for key, script in scripts.items():
                        if isinstance(script, str) and (match := re.fullmatch(r"npx --yes hyperframes(?:@\S+)? (preview|check|render|publish)", script)):
                            scripts[key] = f"ovh hf run . {match[1]}"
                _write_pin(package_path, scaffold_package, pin)
            for item in scaffold_dir.iterdir():
                dest = target / item.name
                if item.name not in skip and not dest.exists():
                    shutil.copytree(item, dest) if item.is_dir() else shutil.copy2(item, dest)
            if a.local_deps:
                r = run([npm, "i", "-D", "--save-exact", "--silent", "--no-fund", "--no-audit", f"hyperframes@{pin}"], cwd=target, capture=True)
                if r.returncode:
                    print("! could not pin hyperframes locally (offline?)", file=out)
            hf_browser.install_mirror(target)
            _vendor_gsap(target, work, npm, a.local_deps, run, out)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"✗ {exc}\n   retry later: {retry}", file=sys.stderr)
        return 1

    if own_index:
        extra = f" and its height (set the viewport, the CSS height and data-height to {height})" if height else ""
        print(f"! the project's own index.html was kept as it is: its fonts{extra} are yours to check", file=out)
    elif local_fonts:
        print("   font     : Helvetica Neue (macOS), Liberation Sans or DejaVu Sans (Linux) through local(), no Google Fonts at render time", file=out)
        fc_list = platform_env.which("fc-list") if sys.platform.startswith("linux") else None
        if fc_list and not run([fc_list, ":lang=zh", "family"], capture=True).stdout:
            print("! no Chinese font on this machine: Chinese text would draw as boxes (Debian/Ubuntu: sudo apt install fonts-noto-cjk; bin/vh fonts check <project> says it per character)", file=out)
    else:
        print("! the scaffold's font was not rewritten: give each font in index.html a local() @font-face before rendering, or the render fetches it from Google Fonts", file=out)
    if not own_index:
        import readcheck
        duration = readcheck.composition_duration(str(target / "index.html"))
        if duration:
            print(f"! index.html's root is the scaffold's {duration:g} s (data-duration): set it, and the clips', to the film's length, or what comes later is cut (bin/vh captions leaves out the cards after it)", file=out)
    print(f"✓ HyperFrames scaffolded into {target} (index.html, hyperframes.json …). Use bin/vh hf run <project> for its CLI.", file=out)
    return 0


def main(argv):
    if argv[:1] == ["init"]:
        return scaffold(argv[1:])
    if len(argv) < 2 or argv[0] not in ("fonts", "check", "mark") or (argv[0] in ("fonts", "mark") and len(argv) != 2):
        print(__doc__.strip().split("\n\n")[0] + "\n\n" + __doc__.strip().split("\n\n")[1], file=sys.stderr)
        return 2
    if argv[0] in ("fonts", "mark"):
        s = (fonts if argv[0] == "fonts" else mark)(open(argv[1], encoding="utf-8").read())
        if s is None:
            return 1
        open(argv[1], "w", encoding="utf-8").write(s)
        return 0
    bad = 0
    for p in argv[1:]:
        for line in problems(open(p, encoding="utf-8").read()):
            print(f"{p}: {line}")
            bad += 1
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
