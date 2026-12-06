"""Slots, exports, provenance, and purity checks shared by Core and pack components."""
import json, os, re, subprocess
from pathlib import Path

import pack_roots
import purity
from platform_env import resolve_exe

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
COMP = Path(os.environ.get("OVH_COMPONENTS") or ROOT / "components").resolve()   # another folder: the tests
PAINTERS = {"canvas", "dom", "three"}   # three: a Three.js object's state (an InstancedMesh's matrices), three passed in
TYPES = {"number", "string", "boolean", "array", "object", "null"}


def names(root=None):
    return [name for name, _ in pack_roots.item_paths("components", COMP if root is None else root)]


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
