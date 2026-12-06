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

import packs
from platform_env import resolve_exe

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
import purity   # noqa: E402  tools/purity.py: hard rule 1's patterns
COMP = Path(os.environ.get("OVH_COMPONENTS") or ROOT / "components").resolve()   # another folder: the tests
PROG = "bin/vh components"
PAINTERS = {"canvas", "dom", "three"}   # three: a Three.js object's state (an InstancedMesh's matrices), three passed in
TYPES = {"number", "string", "boolean", "array", "object", "null"}


class Usage(Exception):
    """A usage error: exit 2."""


def names(root=None):
    return [name for name, _ in packs.item_paths("components", COMP if root is None else root)]


def slots_of(name, root=None):
    return json.loads(((COMP if root is None else root) / name / "slots.json").read_text(encoding="utf-8"))


def exports_of(name, root):
    """What component.js exports, through node: {name: kind}, and defaults as JSON."""
    js = ("const m = await import(process.argv[1]); const out = {}; for (const [k, v] of Object.entries(m)) out[k] = typeof v;"
          "console.log(JSON.stringify({ exports: out, defaults: m.defaults ?? null }));")
    node = resolve_exe("node")
    if root == COMP:
        argv = [node, "--input-type=module", "-e", js, (root / name / "component.js").as_uri()]
    else:
        argv = [node, "--experimental-vm-modules", "--no-warnings", str(HERE / "component_exports.mjs"), str(root), str(COMP), name]
    r = subprocess.run(argv, capture_output=True, text=True, encoding="utf-8", timeout=60)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip().splitlines()[-1] if r.stderr.strip() else f"node exited {r.returncode}")
    return json.loads(r.stdout)


def check(root=None):
    root = COMP if root is None else root
    bad = []
    notice = (root / "NOTICE.md").read_text(encoding="utf-8") if (root / "NOTICE.md").is_file() else ""
    for name in names(root):
        where = f"components/{name}"
        try:
            s = slots_of(name, root)
        except ValueError as e:
            bad.append(f"{where}/slots.json: not JSON ({e})")
            continue
        if not isinstance(s, dict):
            bad.append(f"{where}/slots.json: expected an object")
            continue
        if root != COMP and (name == "lib" or not re.fullmatch(r"[a-z0-9_-]+", name)):
            bad.append(f"{where}: use a lower-case component name other than lib")
        if s.get("version") != 1 or s.get("name") != name:
            bad.append(f"{where}/slots.json: version 1 and name {name!r}")
        painters = s.get("painters")
        if not isinstance(painters, list) or not painters or any(not isinstance(p, str) or p not in PAINTERS for p in painters):
            bad.append(f"{where}/slots.json: painters, from {sorted(PAINTERS)}")
            painters = []
        if not isinstance(s.get("summary"), str) or not s["summary"].strip():
            bad.append(f"{where}/slots.json: a summary")
        sl = s.get("slots")
        if not isinstance(sl, list):
            bad.append(f"{where}/slots.json: slots, a list")
            sl = []
        for x in sl:
            if not isinstance(x, dict) or not isinstance(x.get("name"), str) or not x["name"] or not x.get("text") or "default" not in x:
                bad.append(f"{where}/slots.json: a slot needs name, default and text: {x!r}"[:200])
                continue
            ts = set(str(x.get("type", "")).split("|"))
            if not ts <= TYPES:
                bad.append(f"{where}/slots.json: {x['name']}: type {x.get('type')!r} (of {sorted(TYPES)}, | between them)")
        try:
            if not (root / name / "component.js").is_file():
                raise ValueError("the component has no component.js")
            ex = exports_of(name, root)
        except (RuntimeError, ValueError, OSError, subprocess.TimeoutExpired) as e:
            bad.append(f"{where}/component.js: does not load ({e})")
            continue
        e = ex["exports"]
        if e.get("state") != "function":
            bad.append(f"{where}/component.js: exports no state()")
        for pnt in painters:
            if e.get(pnt) != "function":
                bad.append(f"{where}/component.js: slots.json names the {pnt} painter, component.js exports no {pnt}()")
        d = ex.get("defaults")
        if not isinstance(d, dict):
            bad.append(f"{where}/component.js: exports no defaults")
        else:
            table = {x["name"]: x["default"] for x in sl if isinstance(x, dict) and isinstance(x.get("name"), str) and "default" in x}
            for k, v in d.items():
                if k not in table:
                    bad.append(f"{where}: default {k} has no slot in slots.json")
                elif table[k] != v:
                    bad.append(f"{where}: {k}'s default is {json.dumps(v)} in component.js, {json.dumps(table[k])} in slots.json")
            for k in table:
                if k not in d:
                    bad.append(f"{where}/slots.json: slot {k} is not one of component.js's defaults")
        for f in ("sample/swatch.js", "sample/tokens.json"):
            if not (root / name / f).is_file():
                bad.append(f"{where}: no {f} (a 5 s sample, components/README.md)")
        for p in s.get("provenance") or []:
            if not isinstance(p, dict):
                bad.append(f"{where}/slots.json: expected a provenance object")
                continue
            if p.get("repo") == "this repository" or p.get("license") not in ("MIT", "Apache-2.0", "CC-BY-4.0"):
                continue
            repo = str(p.get("repo", "")).rstrip("/").split("/")[-1]
            if not (root / "LICENSES" / f"{p['license']}-{repo}.txt").is_file():
                bad.append(f"{where}: provenance {p.get('repo')}: no components/LICENSES/{p['license']}-{repo}.txt")
            if not p.get("commit") or not re.fullmatch(r"[0-9a-f]{7,40}", str(p["commit"])):
                bad.append(f"{where}: provenance {p.get('repo')}: the commit it was taken at")
            if f"`{name}/component.js`" not in notice and f"`{name}/" not in notice:
                bad.append(f"{where}: provenance {p.get('repo')}: no row for it in components/NOTICE.md")
    # hard rule 1 in every file a component is made of: tools/purity.py's table (also bin/vh hf add's and recipes check's)
    for f in sorted((root / "lib").glob("*.js")) + sorted(root.glob("*/component.js")) + sorted(root.glob("*/sample/*.js")):
        for what, i, _ in purity.scan(f.read_text(encoding="utf-8")):
            bad.append(f"{f.relative_to(root.parent).as_posix()}:{i}: {what} (hard rule 1; a line may say purity-ok with its reason)")
    return bad


def find_project(arg):
    p = Path(arg).expanduser()
    if p.is_dir():
        return p.resolve()
    from projects import project_dir, Usage as NameUsage
    try:
        return project_dir(arg)
    except (NameUsage, SystemExit) as e:
        raise Usage(str(e))


def add(project, wanted):
    index = packs.item_index("components", project)
    selected = [(n, packs.find(index, n)) for n in wanted if n != "lib"]
    unknown = [n for n, item in selected if item is None]
    if unknown:
        raise Usage(f"no such component: {', '.join(unknown)} (bin/vh components list)")
    for root in dict.fromkeys(item.root for _, item in selected if item.pack != packs.BUILTIN):
        packs.check(root.parent)
    sources = {}

    def remember(path):
        if path.name in sources and sources[path.name] != path:
            raise Usage(f"two components named {path.name} would write the same folder in the project")
        sources[path.name] = path

    for _, item in selected:
        remember(item.path)
    pending = list(sources.values())
    for path in pending:   # relative imports keep the same source when copied into a project
        code = (path / "component.js").read_text(encoding="utf-8")
        for dep in re.findall(r"""(?:\bfrom\s*|\bimport\s*)["']\.\./([a-z0-9_-]+)/component\.js["']""", purity.code_of(code)):
            source = path.parent / dep
            if not (source / "component.js").is_file():
                source = COMP / dep
            if dep not in sources:
                pending.append(source)
            remember(source)

    dest = project / "components"
    dest.mkdir(exist_ok=True)
    shutil.copytree(COMP / "lib", dest / "lib", dirs_exist_ok=True)
    for n, source in sources.items():
        (dest / n).mkdir(exist_ok=True)
        for f in ("component.js", "slots.json"):
            shutil.copy2(source / f, dest / n / f)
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
        threes = [n for n, source in sources.items() if "three" in (slots_of(n, source.parent).get("painters") or [])]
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
            entries = sorted(packs.visible(packs.item_index("components")), key=lambda row: row[0].name)
            tables = []
            for item, below in entries:
                s = slots_of(item.name, item.root)
                if item.pack != packs.BUILTIN:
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
    except (Usage, packs.NameConflict) as e:
        print(f"{PROG} {cmd}: {e}", file=sys.stderr)
        return 2
    except (packs.PackError, OSError, ValueError) as e:
        print(f"{PROG} {cmd}: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except BrokenPipeError:
        sys.exit(0)
