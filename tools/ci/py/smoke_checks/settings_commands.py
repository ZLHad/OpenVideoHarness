"""bin/vh settings set, settings mirror --json and --no-chrome, and settings --json's exports. Run from a copy of bin/vh whose
styles/_swatch holds a stand-in HyperFrames (its browsers CLI notes each call and downloads nothing), with a scratch HOME,
settings file and working folder, and no mirror variable of this machine's: each record a write prints is what bin/vh
settings --json prints next and what tools/settings.py's functions give from that environment; under cn, exports holds each
mirror variable and OVH_MIRROR=cn; back to auto from an environment that carries them (a client that followed cn), each is
null, and one of the person's own stays; the words go to stderr and stdout holds the record alone; --no-chrome fetches
nothing, and a --why of those words is the why; a settings file of a newer version is refused and one that cannot be written
failed, as tools/jsonerr.py's records. Prints how many runs, or what differs."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path
sh, root = sys.argv[1:3]
sys.path.insert(0, f"{root}/tools")
import schemalite, settings   # noqa: E402

t = Path(tempfile.mkdtemp(prefix="vh-settings.")).resolve()
vr = t / "root"
(vr / "bin").mkdir(parents=True)
shutil.copy(f"{root}/bin/vh", vr / "bin" / "vh")
os.symlink(f"{root}/tools", vr / "tools")
mods = vr / "styles" / "_swatch" / "node_modules"
(mods / "hyperframes" / "dist").mkdir(parents=True)
(mods / ".bin").mkdir()
(mods / "hyperframes" / "dist" / "a.js").write_text('var CHROME_VERSION = "152.0.1.2";\n')
log = t / "browsers.log"
(mods / ".bin" / "browsers").write_text(f'#!/bin/sh\necho "$*" >> "{log}"\n')
(mods / ".bin" / "browsers").chmod(0o755)
VARS = [r["variable"] for r in settings.mirrors() if r["variable"]]
MIRROR = {r["variable"]: r["mirror"] for r in settings.mirrors() if r["variable"]}
for k in VARS + ["OVH_MIRROR", "UV_INDEX_URL", "NPM_CONFIG_USERCONFIG"]:
    os.environ.pop(k, None)
(t / "home").mkdir()
os.environ.update(HOME=str(t / "home"), XDG_CONFIG_HOME=str(t / "config"), NPM_CONFIG_GLOBALCONFIG=str(t / "no-npmrc"))
os.chdir(t)   # (no .npmrc or uv.toml of this machine's above it or in HOME: each would be a source of the person's own)
E0 = dict(os.environ)
SCH = schemalite.load(f"{root}/tools/schemas/output/settings.schema.json")
bad, n = [], 0


def vh(*a, env=None):
    global n
    n += 1
    return subprocess.run([sh, str(vr / "bin" / "vh"), *a], capture_output=True, text=True, env=env or E0, stdin=subprocess.DEVNULL, timeout=120)


def want(environ, *followed):
    """The record bin/vh settings --json prints from environ: bin/vh's start follows the setting as it is now, or the modes given,
    one after the other (a write's run started under the one before)."""
    d = settings.load()
    m, e = settings.mirror(d), dict(environ)
    for x in followed or (m,):
        settings.follow(x, e)
    return {"version": 1, "tool": "bin/vh settings", "file": str(settings.path()), "settings": d, "mirror": m, "mirrors": settings.mirrors(),
            "environment": settings.in_effect(e), "kept_own": [{"kind": k, "why": w} for k, w in settings.kept_own(e)] if m == "cn" else [],
            "studio": settings.studio(d), "exports": settings.exports(e)}


def record(r, what):
    """The one record a run prints on stdout, held to settings.schema.json: → it, or None (said)."""
    if r.returncode:
        bad.append(f"{what}: exit {r.returncode}: {r.stderr[-300:]!r}")
        return None
    try:
        d = json.loads(r.stdout)
    except ValueError:
        bad.append(f"{what}: stdout is not one JSON record: {r.stdout[:200]!r}")
        return None
    bad.extend(f"{what}: {x}" for x in schemalite.problems(SCH, d)[:3])
    if "✓" in r.stdout:
        bad.append(f"{what}: the words a person reads are on stdout")
    return d


def same(what, got, exp):
    if got is not None and got != exp:
        bad.append(f"{what}: differs from the functions in {sorted(k for k in set(got) | set(exp) if got.get(k) != exp.get(k))}")


def refused(r, what, rc, code):
    try:
        d = json.loads(r.stdout)
    except ValueError:
        d = {}
    if r.returncode != rc or (d.get("error") or {}).get("code") != code or "Traceback" in r.stderr or not r.stderr.strip():
        bad.append(f"{what}: exit {r.returncode}, {r.stdout[:160]!r}, {r.stderr[-160:]!r} (not {rc} {code})")


def fetched():
    return log.read_text().splitlines() if log.exists() else []


try:
    # Studio's three settings
    d = record(vh("settings", "set", "studio_lang", "en", "--json"), "set studio_lang en --json")
    same("set studio_lang en --json", d, want(E0))
    if d and (d["studio"]["studio_lang"] != "en" or d != record(vh("settings", "--json"), "settings --json after set")):
        bad.append(f"set studio_lang en --json: {d['studio']}, or not what settings --json prints next")
    r = vh("settings", "set", "studio_lang", "--unset", "--json")
    d = record(r, "set studio_lang --unset --json")
    same("set --unset --json", d, want(E0))
    if d and ("studio_lang" in d["settings"] or "✓ studio_lang: Studio's default again" not in r.stderr):
        bad.append(f"set studio_lang --unset: {d['settings']} / {r.stderr[-200:]!r}")
    r = vh("settings", "set", "studio_theme", "bridge")
    if r.returncode or not r.stdout.startswith("✓ studio_theme bridge") or settings.studio()["studio_theme"] != "bridge":
        bad.append(f"set studio_theme bridge: exit {r.returncode}, {r.stdout[:200]!r}")
    # the mirrors: cn without fetching, the record a client reads, then the same as settings --json prints it
    r = vh("settings", "mirror", "cn", "--why", "a check", "--no-chrome", "--json")
    d = record(r, "mirror cn --no-chrome --json")
    same("mirror cn --json", d, want(E0, "auto", "cn"))
    cn = dict(MIRROR, OVH_MIRROR="cn")
    if d and (d["exports"] != cn or d["settings"].get("mirror_why") != "a check" or "✓ downloads now come from the mainland-China mirrors" not in r.stderr
              or d != record(vh("settings", "--json"), "settings --json under cn")):
        bad.append(f"mirror cn --json: exports {d['exports']}, why {d['settings'].get('mirror_why')!r}, or not what settings --json prints next")
    if fetched():
        bad.append(f"mirror cn --no-chrome fetched Chrome: {fetched()}")
    # without --no-chrome HyperFrames' Chrome comes from the mirror, its lines on stderr; --why's words are the why's, not an option
    r = vh("settings", "mirror", "cn", "--json")
    if record(r, "mirror cn --json") and (fetched() != [f"install chrome-headless-shell@152.0.1.2 --path {t}/home/.cache/hyperframes/chrome "
                                                        "--base-url https://cdn.npmmirror.com/binaries/chrome-for-testing"] or "from the mirror" not in r.stderr):
        bad.append(f"mirror cn --json: Chrome {fetched()}, {r.stderr[-200:]!r}")
    r = vh("settings", "mirror", "cn", "--why", "--no-chrome")
    if r.returncode or len(fetched()) != 2 or settings.load().get("mirror_why") != "--no-chrome":
        bad.append(f"mirror cn --why --no-chrome: exit {r.returncode}, Chrome {len(fetched())} times, why {settings.load().get('mirror_why')!r}")
    # back to auto in an environment that carries what bin/vh exported (a client that followed cn): each one null
    inh = dict(E0, **cn)
    d = record(vh("settings", "mirror", "auto", "--no-chrome", "--json", env=inh), "mirror auto --json, cn inherited")
    same("mirror auto --json, cn inherited", d, want(inh, "cn", "auto"))
    nulls = dict.fromkeys(cn)
    if d and (d["exports"] != nulls or d != record(vh("settings", "--json", env=inh), "settings --json under auto, cn inherited")):
        bad.append(f"mirror auto --json, cn inherited: exports {d['exports']}, or not what settings --json prints next")
    own = dict(inh, HF_ENDPOINT="https://mine.example")
    d = record(vh("settings", "--json", env=own), "settings --json, an HF_ENDPOINT of the person's own")
    same("settings --json, a variable of the person's own", d, want(own))
    if d and d["exports"] != dict(nulls, HF_ENDPOINT="https://mine.example"):
        bad.append(f"settings --json with a variable of the person's own: exports {d['exports']}")
    if len(fetched()) != 2:
        bad.append(f"Chrome fetched with auto or off: {fetched()[2:]}")
    # a file of a newer version is not written over (refused), a folder it cannot write is failed; the words on stderr, no traceback
    settings.path().write_text('{"version": 2, "studio_lang": "zh"}\n')
    refused(vh("settings", "set", "studio_lang", "en", "--json"), "set on a newer file", 1, "refused")
    refused(vh("settings", "mirror", "cn", "--no-chrome", "--json"), "mirror on a newer file", 1, "refused")
    if json.loads(settings.path().read_text()) != {"version": 2, "studio_lang": "zh"} or len(fetched()) != 2:
        bad.append("a newer settings file was written over, or Chrome fetched")
    ro = t / "ro"
    ro.mkdir()
    ro.chmod(0o555)
    try:
        if os.geteuid() != 0:   # (root writes there all the same)
            refused(vh("settings", "set", "studio_lang", "en", "--json", env=dict(E0, XDG_CONFIG_HOME=str(ro))), "set where it cannot write", 1, "failed")
    finally:
        ro.chmod(0o755)
    refused(vh("settings", "set", "studio_lang", "--json"), "set with no value", 2, "usage")
finally:
    shutil.rmtree(t, ignore_errors=True)
print("\n".join(bad) if bad else f"{n} runs")
sys.exit(1 if bad else 0)
