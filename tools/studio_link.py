"""bin/vh studio: open a film in Studio, which is installed apart from this clone. Stdlib only.

Studio, the window for your films, is no longer part of this clone: this clone keeps the making (the skills, bin/vh, the
engines, the review pages), and Studio lives in a checkout of its own. This command finds that checkout and hands it the
film by its full path, so the film stays where it is.

  bin/vh studio [<project>] [--print-address] [--json]
      open Studio, on that film when one is named (a folder, or a name under $OVH_PROJECTS or projects/). Studio
      opens its own window, or comes to the front when it is open already.
  bin/vh studio --install [--json]
      the Studio preview: Studio as it was released in v0.10.0, cloned into a folder of its own
      ($OVH_STUDIO_PREVIEW_DIR, else ~/OpenVideoHarness-Studio-Preview), its engines installed, and OVH Studio put in
      your applications (macOS, a Linux desktop). An OVH Studio icon made before, which opens this clone, moves to it;
      one that opens another checkout with Studio in it is left alone. Run again, it leaves what is there and current
      alone. bash install.sh --studio runs this.
  bin/vh studio --where [--json]
      which Studio this finds, where the OVH Studio icon points, and what to do when it points at a folder that no
      longer has Studio. Reads only.

Where Studio is looked for, the first that has it: $OVH_STUDIO (a Studio checkout of your own: one with a bin/vh, never
this clone); the checkout the OVH Studio icon opens; the preview folder. The icon and the preview count when their
bin/vh runs tools/desk/studio.py, as v0.10.0's does. A Studio's own `bin/vh studio <full path of a film>` opens that
film, which is all this command asks of it; it is run with $OVH_PROJECTS set to where this clone keeps its films and
$OVH_CORE to this clone, so a Studio that works with a Core apart from it (the private Studio repository) works with this one.

The films: the preview's projects/ folder is made a link to where this clone keeps its films ($OVH_PROJECTS, else
projects/), at --install and each time this opens the preview. So the preview's Studio lists this clone's films, a film
made in it lands here, and a film made later shows up there with nothing to do. Nothing in a film is moved or copied. A
preview whose projects/ already holds films of its own is left as it is, and --where and bin/vh doctor say which.

Old launcher icons (v0.10.0's applet or desktop script, which run bin/vh studio --icon open|alive|quit in the clone they
were made in) still work after an update: --icon is handed to the Studio found, or says how to get one.

--json: --where and --install print {"version": 1, "tool": "studio", …} on stdout; opening hands --json to Studio.
Exit: 0 done · 1 no Studio here (missing_tool: the line says how to get it), or --install did not finish · 2 usage, or no
such film (no_project).
"""
import argparse, json, os, re, shlex, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import jsonerr   # noqa: E402

VERSION = "v0.10.0"                                        # the last release that carried Studio in this repository
COMMIT = "68ee234e71757c0b77829ec11b25ad3a445aae3b"        # its commit: a preview folder at anything else is not ours
REPO = "https://github.com/ZLHad/OpenVideoHarness.git"
APP = "OVH Studio"
OWN = {"README.md", ".DS_Store"}                           # what a preview's projects/ holds before any film is made in it


def _say(msg):
    print(msg, file=sys.stderr, flush=True)


def _shown(p):
    """A path as a person copies it into a terminal: in double quotes, or shell-quoted when it holds a quote or a $."""
    s = str(p)
    return f'"{s}"' if not re.search(r'["$`\\!]', s) else shlex.quote(s)


def _path(p):
    return Path(os.path.expanduser(str(p))) if p else None


def _same(a, b):
    return os.path.realpath(str(a)) == os.path.realpath(str(b))


def preview_dir():
    return _path(os.environ.get("OVH_STUDIO_PREVIEW_DIR") or Path.home() / "OpenVideoHarness-Studio-Preview")


def projects_base():
    """Where this clone keeps its films, as bin/vh new puts them: $OVH_PROJECTS, else projects/."""
    return _path(os.environ.get("OVH_PROJECTS") or ROOT / "projects")


def has_studio(p):
    """A checkout whose bin/vh runs Studio as v0.10.0's does."""
    p = _path(p)
    return bool(p) and (p / "bin" / "vh").is_file() and (p / "tools" / "desk" / "studio.py").is_file()


def icon():
    """The OVH Studio icon v0.10.0's bin/vh studio --install-icon made, and the checkout it opens: {path, repo}, or None."""
    if sys.platform == "darwin":
        for app in (Path.home() / "Applications" / f"{APP}.app", Path("/Applications") / f"{APP}.app"):
            try:
                repo = json.loads((app / "Contents" / "Resources" / "ovh-studio.json").read_text(encoding="utf-8")).get("repo")
            except (OSError, ValueError, AttributeError):
                continue
            if isinstance(repo, str) and repo:
                return {"path": str(app), "repo": repo}
    elif sys.platform.startswith("linux"):
        entry = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "applications" / "ovh-studio.desktop"
        try:
            m = re.search(r"^X-OVH-Repo=(.*)$", entry.read_text(encoding="utf-8"), re.M)
        except OSError:
            m = None
        if m and m.group(1).strip():
            return {"path": str(entry), "repo": m.group(1).strip()}
    return None


def preview_films(preview):
    """The films the preview keeps in a projects/ folder of its own (not the link this makes): their names."""
    pdir = Path(preview) / "projects"
    if pdir.is_symlink() or not pdir.is_dir():
        return []
    return sorted(x.name for x in pdir.iterdir() if x.name not in OWN)


def status():
    """{state, studio, from, icon, note}, and preview_films when the preview keeps films of its own. state: ok (a Studio
    found, and the icon, when there is one, opens one) · icon_stale (the icon opens a folder with no Studio: this clone
    after an update, or one that moved) · missing."""
    ic = icon()
    if ic:
        ic["has_studio"] = has_studio(ic["repo"])
    studio, src = None, None
    env = os.environ.get("OVH_STUDIO")
    if env:
        p = _path(env)
        if _same(p, ROOT):
            _say(f"studio: $OVH_STUDIO is this clone, which has no Studio: looked further")
        elif (p / "bin" / "vh").is_file():
            studio, src = str(p), "OVH_STUDIO"
        else:
            _say(f"studio: $OVH_STUDIO is {env}, which has no bin/vh: looked further")
    if not studio:
        for p, s in ((ic and ic["repo"], "icon"), (preview_dir(), "preview")):
            if p and has_studio(p) and not _same(p, ROOT):
                studio, src = str(_path(p)), s
                break
    fix = "bin/vh studio --install"
    if ic and not ic["has_studio"]:
        where = "this folder" if _same(ic["repo"], ROOT) else ic["repo"]
        st = {"state": "icon_stale", "studio": studio, "from": src, "icon": ic,
              "note": f"{APP} in your applications still opens {where}, which no longer has Studio: {fix} moves it to the Studio preview"}
    elif not studio:
        st = {"state": "missing", "studio": None, "from": None, "icon": ic,
              "note": f"Studio is not installed (optional): {fix} sets up the Studio preview ({VERSION}) in {preview_dir()}"}
    else:
        st = {"state": "ok", "studio": studio, "from": src, "icon": ic,
              "note": f"Studio in {studio}" + (f"; {APP} in your applications opens " + ("it" if _same(ic["repo"], studio) else ic["repo"]) if ic else "")}
    own = preview_films(preview_dir()) if has_studio(preview_dir()) else []
    if own:
        st["preview_films"] = own
        st["note"] += (f"; the preview keeps {len(own)} film{'s' if len(own) > 1 else ''} of its own in {preview_dir() / 'projects'} "
                       f"({', '.join(own[:3])}{' …' if len(own) > 3 else ''}): move them into {projects_base()}, then run {fix} again, "
                       "so this clone and Studio see the same films")
    return st


def link_projects(preview):
    """The preview's projects/ made a link to where this clone keeps its films. → {state, to}: linked (made now), kept
    (already there), moved (it pointed at another clone's), own_films (the preview keeps films of its own: left alone),
    no_base (this clone's folder is not there)."""
    pdir, base = Path(preview) / "projects", projects_base()
    if not base.is_dir():
        return {"state": "no_base", "to": str(base)}
    if not pdir.is_symlink() and pdir.is_dir() and _same(pdir, base):   # $OVH_PROJECTS is the preview's own folder
        return {"state": "kept", "to": str(base)}
    if pdir.is_symlink():
        if _same(pdir, base):
            return {"state": "kept", "to": str(base)}
        pdir.unlink()
        pdir.symlink_to(base, target_is_directory=True)
        return {"state": "moved", "to": str(base)}
    if pdir.is_dir():
        if preview_films(preview):
            return {"state": "own_films", "to": str(base)}
        for x in pdir.iterdir():   # its README.md (v0.10.0's, which git can put back) and a .DS_Store
            x.unlink()
        pdir.rmdir()
    pdir.symlink_to(base, target_is_directory=True)
    return {"state": "linked", "to": str(base)}


def _run(cmd, cwd=None, capture=True, strip=True):
    """→ (exit, stdout, stderr); a program that is not there is exit 127, not a traceback."""
    try:
        r = subprocess.run(cmd, cwd=cwd, stdout=subprocess.PIPE if capture else sys.stderr, stderr=subprocess.PIPE if capture else None, text=True)   # (shown: on stderr, so --json's stdout is the record alone)
    except FileNotFoundError:
        return 127, "", f"{cmd[0]} not found"
    out = r.stdout or ""
    return r.returncode, out.strip() if strip else out, (r.stderr or "").strip()


def _clean(preview):
    """git status of the preview, less the two lines the projects/ link makes (its README.md gone, the link itself)."""
    rc, out, err = _run(["git", "-C", str(preview), "status", "--porcelain"], strip=False)   # (its first column may be a space)
    if rc:
        return None, err
    left = [x for x in out.splitlines() if x[3:].strip().rstrip("/") not in ("projects", "projects/README.md")]
    return left, None


def install(as_json=False):
    """The preview: clone, check, engines, icon, the films' link. → exit code."""
    preview = preview_dir()
    for prog in ("git", "npm"):
        if _run([prog, "--version"])[0] == 127:
            return jsonerr.fail("missing_tool", f"studio: the Studio preview needs {prog}, which is not installed here",
                                "bin/vh doctor says how to get it", rc=1)
    if not preview.exists():
        _say(f"→ downloading Studio {VERSION} into {preview}")
        rc, _, err = _run(["git", "clone", "--quiet", "--single-branch", "--depth", "1", "--branch", VERSION,
                           os.environ.get("OVH_REPO") or REPO, str(preview)])
        if rc:
            return jsonerr.fail("failed", f"studio: Studio {VERSION} was not downloaded ({err.splitlines()[-1] if err else 'git clone failed'}); "
                                          "check the network and run bin/vh studio --install again", rc=1)
    rc, head, _ = _run(["git", "-C", str(preview), "rev-parse", "--verify", "HEAD"])
    if rc or head != COMMIT or not (preview / ".git").exists():
        return jsonerr.fail("refused", f"studio: {preview} is there and is not a Studio {VERSION} checkout: left as it is; "
                                       "set OVH_STUDIO_PREVIEW_DIR to a folder that is not there yet and run this again", rc=1)
    left, err = _clean(preview)
    if left is None or left:
        return jsonerr.fail("refused", f"studio: {preview} has changes of its own ({err or ', '.join(left[:3])}): left as it is; "
                                       "set OVH_STUDIO_PREVIEW_DIR to a folder that is not there yet and run this again", rc=1)
    for sub in ("engines/ClaudeAnimationBase", "styles/_swatch"):   # the preview's own engines: its Studio renders with them
        if not (preview / sub / "node_modules").is_dir():
            _say(f"→ installing the preview's {sub} (npm ci)")
            rc, _, _ = _run(["npm", "ci", "--silent"], cwd=preview / sub, capture=False)
            if rc:
                return jsonerr.fail("failed", f"studio: npm ci in the preview's {sub} failed (the lines above say why); "
                                              "bin/vh studio --install tries again", rc=1)
    vh = str(preview / "bin" / "vh")
    desktop = sys.platform == "darwin" or (sys.platform.startswith("linux") and (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")))
    ic = icon()
    if desktop and ic and has_studio(ic["repo"]) and not _same(ic["repo"], preview):
        _say(f"  {APP} in your applications opens {ic['repo']}, which has Studio of its own: left as it is "
             "(bin/vh studio opens that one; run the preview's own bin/vh studio --install-icon to move the icon to the preview)")
    elif desktop:
        rc, out, _ = _run([vh, "studio", "--icon-status", "--json"])
        try:
            st = json.loads(out.splitlines()[-1]) if out else {}
        except ValueError:
            st = {}
        if st.get("state") == "ok":
            _say(f"  {APP} is in your applications already and opens the preview")
        elif st.get("running"):
            return jsonerr.fail("refused", f"studio: {APP} is open: quit it, then run bin/vh studio --install again "
                                           "(it moves the icon to the preview)", rc=1)
        elif not st:
            return jsonerr.fail("failed", f"studio: the preview could not say whether {APP} is installed ({vh} studio --icon-status); "
                                          "bin/vh studio --install tries again", rc=1)
        else:
            _say(f"→ putting {APP} in your applications (Studio's own window: about 130 MB to download once)")
            rc, _, _ = _run([vh, "studio", "--install-icon"], capture=False)
            if rc:
                return jsonerr.fail("failed", f"studio: {APP} was not put in your applications (the lines above say why); "
                                              "bin/vh studio --install tries again", rc=1)
    films = link_projects(preview)
    st = status()
    if as_json:
        print(json.dumps(dict(st, version=1, tool="studio", installed=str(preview), release=VERSION, projects=films)))
    if films["state"] == "own_films":
        _say(f"! {st['note']}")
    _say(f"Studio {VERSION} is ready in {preview}.")
    _say(f"  Open it: {_shown(ROOT / 'bin' / 'vh')} studio" + (f"   (or {APP} in your applications)" if desktop else "")
         + f"; on one film: {_shown(ROOT / 'bin' / 'vh')} studio <film>")
    return 0


def _hand_over(st, args):
    """exec the Studio found: its bin/vh studio with args, $OVH_PROJECTS set to this clone's films and $OVH_CORE to this
    clone; the preview's projects/ linked to them first."""
    if _same(st["studio"], preview_dir()):
        r = link_projects(st["studio"])
        if r["state"] == "own_films":
            _say(f"studio: {st['note']}")
    os.environ["OVH_PROJECTS"] = str(projects_base())
    os.environ["OVH_CORE"] = str(ROOT)
    vh = str(Path(st["studio"]) / "bin" / "vh")
    os.execv(vh, [vh, "studio"] + args)


def main(argv):
    ap = argparse.ArgumentParser(prog="bin/vh studio", description=__doc__.split("\n\n")[0],
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__.split("\n\n", 1)[1])
    ap.add_argument("project", nargs="?", help="a film folder, or its name under $OVH_PROJECTS or projects/")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--install", action="store_true", help=f"set up the Studio preview ({VERSION}) and its icon")
    g.add_argument("--where", action="store_true", help="which Studio this finds, and where the icon points")
    g.add_argument("--icon", choices=["open", "alive", "quit"], help=argparse.SUPPRESS)   # what v0.10.0's launcher icons run
    ap.add_argument("--force", action="store_true", help=argparse.SUPPRESS)                # with --icon quit, as v0.10.0 has it
    ap.add_argument("--print-address", action="store_true", help="handed to Studio: for a browser on another machine")
    ap.add_argument("--json", action="store_true", help="the record on stdout")
    a = ap.parse_args(argv)
    if a.json:
        jsonerr.force()
    if (a.install or a.where or a.icon) and (a.project or a.print_address):
        return jsonerr.fail("usage", "studio: --install, --where and --icon take no film and no --print-address")
    if a.install:
        return install(a.json)
    st = status()
    if a.where:
        if a.json:
            print(json.dumps(dict(st, version=1, tool="studio")))
        else:
            print(f"studio: {st['state']} · {st['note']}")
        return 0
    if a.icon:   # an old launcher icon made in this clone: hand its call on, or say how to get Studio back
        if st["studio"]:
            return _hand_over(st, ["--icon", a.icon] + (["--force"] if a.force else []))
        if a.icon == "quit":
            return 0
        if a.icon == "alive":
            return 1
        return jsonerr.fail("missing_tool", f"studio: {st['note']}", "bin/vh studio --install", rc=1)
    film = None
    if a.project:
        film = jsonerr.project_arg(a.project, "studio")
        if film is None:
            return 2
    if not st["studio"]:
        return jsonerr.fail("missing_tool", f"studio: {st['note']}", "bin/vh studio --install", rc=1)
    if st["state"] == "icon_stale":
        _say(f"studio: {st['note']}")
    return _hand_over(st, ([str(film)] if film else []) + (["--print-address"] if a.print_address else []) + (["--json"] if a.json else []))


if __name__ == "__main__":
    sys.exit(jsonerr.guard(lambda: main(sys.argv[1:])))
