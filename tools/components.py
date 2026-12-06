"""bin/vh components: the repo's motion components (components/README.md): list them, check them, copy them into a project,
render a component's sample. Stdlib only (check and add read component.js through node; sample runs the swatch renderer).

usage: bin/vh components [list] [--json]
       bin/vh components check
       bin/vh components add <project> <name…>
       bin/vh components sample <name> [--draft]

  list    each component: its painters (canvas, dom) and what it is for; --json gives every slots.json whole (the
          parameter tables: name, type, default, range, what it does)
  check   each component against its rules: component.js exports defaults, state() and the painters slots.json names,
          and its defaults are slots.json's; slots.json has a version, a name, painters and a slot for each default; a
          sample (sample/swatch.js, sample/tokens.json); provenance from another project has its licence copy in
          components/LICENSES/ and a row in components/NOTICE.md; no file of the library, a component or its sample
          leans on a clock or chance (tools/purity.py: Math.random, Date.now, new Date, performance.now,
          requestAnimationFrame, timers, CSS animations and transitions; hard rule 1)
  add     copy lib/ and the named components (component.js, slots.json) into <project>/components/, and print how the
          project's engine loads them (HyperFrames: a module script; canvas-film: lib/global.js, then OVH.<name> from
          its classic scripts). Copies made before are replaced: a component is the repo's, not the project's to edit;
          one the project changes is the project's own, under another name
  sample  render the component's sample (sample/swatch.js) with the style swatch renderer (tools/swatch_render.py, a
          5 s, 1920x1080 scene; --draft: HyperFrames' draft quality), keep its contact sheet as sample/media/sheet.jpg
          (in the repo: what the component looks like moving, for an agent to read) and the video beside it (not in git)
--json (list): {"version": 1, "tool", "components": [slots.json …]}. Exit: 0 · 1 check found a problem, a render failed ·
2 usage (no such component or project).
"""
import json, os, re, shutil, subprocess, sys, tempfile
from pathlib import Path

import keys
import pack_roots
import packs_lock
import purity
from component_check import COMP, check, names, slots_of
from key_policy import SECRET_NAME, env_reads
from platform_env import resolve_exe

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
PROG = "bin/vh components"
COPY_FILES = ("component.js", "slots.json")


class Usage(Exception):
    """A usage error: exit 2."""


def find_project(arg):
    p = Path(arg).expanduser()
    if p.is_dir():
        return p.resolve()
    from projects import project_dir, Usage as NameUsage
    try:
        return project_dir(arg)
    except (NameUsage, SystemExit) as e:
        raise Usage(str(e))


def _pack_component_files(path):
    root = path.parent.parent
    if not pack_roots.plain_dir(root):
        raise ValueError(f"{root}: expected an ordinary pack folder")
    if path.name == "lib" or not re.fullmatch(r"[a-z0-9_-]+", path.name):
        raise ValueError(f"{path}: use a lower-case component name other than lib")
    files = {name: pack_roots.read_file(path / name, root=root) for name in COPY_FILES}
    code = files["component.js"].decode("utf-8")
    rel = (path / "component.js").relative_to(root).as_posix()
    names = sorted(set(keys.KEY_NAMES) | set(SECRET_NAME.findall(code)))
    bad = [f"{rel}:{line}: {what} (hard rule 1)" for what, line, _ in purity.scan(code)]
    bad += [f"{where}: direct read of an API key (use the Core key service)"
            for where in env_reads(rel, code, names)]
    if bad:
        raise ValueError("\n".join(bad))
    slots = json.loads(files["slots.json"].decode("utf-8"))
    if not isinstance(slots, dict):
        raise ValueError(f"{path / 'slots.json'}: expected an object")
    return files, code


def add(project, wanted):
    index = pack_roots.item_index("components", project)
    selected = [(n, pack_roots.find(index, n)) for n in wanted if n != "lib"]
    unknown = [n for n, item in selected if item is None]
    if unknown:
        raise Usage(f"no such component: {', '.join(unknown)} (bin/vh components list)")
    pack_components = {item.root: item for _, item in selected if item.pack != pack_roots.BUILTIN}
    sources = {}
    checked_files = {}

    def remember(path):
        if path.name in sources and sources[path.name] != path:
            raise Usage(f"two components named {path.name} would write the same folder in the project")
        sources[path.name] = path

    for _, item in selected:
        remember(item.path)
    pending = list(sources.values())
    for path in pending:   # relative imports keep the same source when copied into a project
        if path.parent in pack_components:
            checked_files[path], code = _pack_component_files(path)
        else:
            code = (path / "component.js").read_text(encoding="utf-8")
        for dep in re.findall(r"""(?:\bfrom\s*|\bimport\s*)["']\.\./([a-z0-9_-]+)/component\.js["']""", purity.code_of(code)):
            source = path.parent / dep
            if not (source / "component.js").is_file():
                source = COMP / dep
            if dep not in sources:
                pending.append(source)
            remember(source)

    dest = project / "components"
    uses = {f"components:{n}": pack_components.get(source.parent) for n, source in sources.items()}
    with packs_lock.record(project, uses=uses):
        dest.mkdir(exist_ok=True)
        shutil.copytree(COMP / "lib", dest / "lib", dirs_exist_ok=True)
        for n, source in sources.items():
            (dest / n).mkdir(exist_ok=True)
            for f in COPY_FILES:
                target = dest / n / f
                if source in checked_files:
                    target.write_bytes(checked_files[source][f])
                else:
                    shutil.copy2(source / f, target)
    got = ["lib", *sources]
    print(f"{PROG} add: {', '.join(got)} → {dest}")
    first = next((x for x in got if x != "lib"), None)
    if (project / "hyperframes.json").is_file():
        print("  HyperFrames: in the composition, a module script, and the state drawn from the timeline's driver tween:")
        if first:
            print(f'    <script type="module">import * as {re.sub(r"[^a-z]", "", first)} from "./components/{first}/component.js"; …</script>')
        print("    (engines/README.md 最小写法: a paused timeline, a driver tween that calls your draw(t))")
    page = (project / "film.html").is_file() and re.search(r"^- Engine: page\b", (project / "BRIEF.md").read_text(encoding="utf-8") if (project / "BRIEF.md").is_file() else "", re.M)
    if page:   # no engine (bin/vh new --engine page): film.html's own module script imports what it uses
        print('  page: in film.html\'s <script type="module">: import * as OVH from "./components/lib/index.js"'
              + (f'; import * as {re.sub(r"[^a-z]", "", first)} from "./components/{first}/component.js"' if first else ""))
        print("    then OVH.setFrame({ w: W, h: H, fps: FPS, dpr: DPR }) once, and the component's state and painter inside frame(t)")
    elif (project / "film.html").is_file():
        print('  canvas-film: in film.html, before your scripts: <script type="module" src="components/lib/global.js"></script>')
        print("    then OVH.grain(X, t, {…}), OVH.paper(X, {…}) … from the classic scripts; in ready: OVH.setFrame({ w: W, h: H, fps: FILM.fps, dpr: PRX })")
        threes = [n for n in sources if "three" in (slots_of(n, dest).get("painters") or [])]
        if threes:   # a three painter goes with the Three.js layer (engines/canvas-film/README.md, Three.js 层)
            print(f"    {', '.join(threes)}'s three painter, in the Three.js layer: in FILM.three.build, "
                  f'await import(new URL("components/{threes[0]}/component.js", document.baseURI).href); its three() in the shot\'s three.pose(t)')
    print("  the parameters: components/<name>/slots.json; what it looks like: the repo's components/<name>/sample/media/sheet.jpg")
    return 0


def sample(name, draft):
    if name not in names():
        raise Usage(f"no such component: {name} (bin/vh components list)")
    src = COMP / name / "sample"
    if not (src / "swatch.js").is_file():
        raise Usage(f"components/{name} has no sample/swatch.js")
    tmp = Path(tempfile.mkdtemp(prefix="vh-component-"))
    try:
        scene = tmp / name   # the renderer names the stage after the folder: the component's name, not "sample"
        shutil.copytree(src, scene, ignore=shutil.ignore_patterns("media"))
        r = subprocess.run([sys.executable, str(HERE / "swatch_render.py"), str(scene)] + (["--draft"] if draft else []))
        if r.returncode != 0:
            return 1
        media = src / "media"
        media.mkdir(exist_ok=True)
        for f in ("swatch.mp4", "poster.jpg"):
            if (scene / "media" / f).is_file():
                shutil.copy2(scene / "media" / f, media / f)
        sheet = ROOT / "styles" / "_swatch" / "out" / name / "sheet.png"
        at = (slots_of(name).get("sample") or {}).get("at")
        if at:   # the sample's own moments (slots.json sample.at): the middle of a turn, not every half second
            hf = ROOT / "styles" / "_swatch" / "out" / name / "hf.mp4"
            uv = resolve_exe("uv")
            subprocess.run([uv, "run", "-q", "--no-project", "--with", "pillow", "python", str(HERE / "sheet.py"), str(hf), str(sheet), "5", "2", "384"],
                           env=dict(os.environ, VH_SHEET_AT=",".join(str(x) for x in at)), check=True)
        if sheet.is_file():
            out = media / "sheet.jpg"
            ffmpeg = resolve_exe("ffmpeg", "OVH_FFMPEG")
            subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(sheet), "-vf", "scale='min(1600,iw)':-2", "-q:v", "4", str(out)], check=True)
            print(f"{PROG} sample: {out.relative_to(ROOT)} ({out.stat().st_size // 1024} kB, in the repo) and {(media / 'swatch.mp4').relative_to(ROOT)} (not in git)")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.split("\n\n")[1] if argv else __doc__.split("\n\n")[1], file=sys.stdout if argv else sys.stderr)
        return 0 if argv else 2
    cmd = argv[0] if argv[0] in ("list", "check", "add", "sample") else "list"
    rest = argv[1:] if argv[0] == cmd else argv
    try:
        if cmd == "list":
            if rest and rest != ["--json"]:
                raise Usage(f"list takes --json only, not {' '.join(rest)}")
            entries = sorted(pack_roots.visible(pack_roots.item_index("components")), key=lambda row: row[0].name)
            tables = []
            for item, below in entries:
                s = slots_of(item.name, item.root)
                if item.pack != pack_roots.BUILTIN:
                    s = dict(s, pack=item.pack, tier=item.tier)
                if below:
                    s["overrides"] = below
                tables.append(s)
            if rest == ["--json"]:
                print(json.dumps({"version": 1, "tool": f"{PROG} list", "components": tables}, ensure_ascii=False, indent=1))
                return 0
            for (item, below), s in zip(entries, tables):
                overrides = " · overrides " + ", ".join(below) if below else ""
                print(f"  {item.label:18} {'+'.join(s.get('painters', [])):11} {s.get('summary', '')}{overrides}")
            print(f"{len(tables)} components (components/README.md); the library is components/lib; parameters: bin/vh components list --json")
            return 0
        if cmd == "check":
            bad = check()
            for b in bad:
                print(b, file=sys.stderr)
            if not bad:
                print(f"components: {len(names())} components, each with its defaults in slots.json, its painters, a sample and its provenance; the library holds no clock")
            return 1 if bad else 0
        if cmd == "add":
            if len(rest) < 2:
                raise Usage("add <project> <name…> (lib alone: the library)")
            return add(find_project(rest[0]), rest[1:])
        if cmd == "sample":
            pos = [x for x in rest if not x.startswith("-")]
            if len(pos) != 1 or any(x not in ("--draft",) for x in rest if x.startswith("-")):
                raise Usage("sample <name> [--draft]")
            return sample(pos[0], "--draft" in rest)
    except (Usage, pack_roots.NameConflict) as e:
        print(f"{PROG} {cmd}: {e}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as e:
        print(f"{PROG} {cmd}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except BrokenPipeError:
        sys.exit(0)
