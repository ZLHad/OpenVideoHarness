"""Exercise the shared HyperFrames cache, scaffold and film launchers without npm network access."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
import engine_cache as cache  # noqa: E402
import hf_browser  # noqa: E402
import ovh_filelock  # noqa: E402
import packs_lock  # noqa: E402
import platform_env  # noqa: E402

CACHE = [sys.executable, str(ROOT / "tools/engine_cache.py")]
NATIVE = [sys.executable, str(ROOT / "tools/cli.py")]
BASH = [os.environ.get("VH_BASH", "bash"), str(ROOT / "bin/vh")]
PIN = "0.8.202"


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value if isinstance(value, str) else json.dumps(value), encoding="utf-8")


def run(command, *args, env=None, cwd=ROOT, rc=0):
    r = subprocess.run([*command, *map(str, args)], cwd=cwd, env=env, capture_output=True, stdin=subprocess.DEVNULL,
                       encoding="utf-8", timeout=100)
    assert r.returncode == rc, f"{args}: exit {r.returncode}, wanted {rc}\n{r.stdout}\n{r.stderr}"
    return r


def install_fixture(folder, version):
    put(folder / cache.PACKAGE / "package.json", {"version": version})
    exe = cache.bin_path(folder)
    put(exe, "stand-in binary\n")
    exe.chmod(0o755)


def check_order(tmp):
    swatch = tmp / "swatch fallback"
    project = tmp / "projects" / "nested project"
    nested = project / "out" / "chapters"
    nested.mkdir(parents=True)
    with patch.object(cache, "SWATCH", swatch), patch.dict(os.environ, {"OVH_ENGINE_CACHE": str(tmp / "cache")}):
        put(project / "package.json", {"dependencies": {"hyperframes": PIN}})
        missing = cache.where(nested)
        assert missing.source == "missing" and missing.pin == PIN and missing.fix == cache.ensure_command(PIN), missing
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            assert cache.main(["where", str(nested), "--json"]) == 1
            assert cache.main(["where", str(nested), "--shell"]) == 1
        assert json.loads(stdout.getvalue())["folder"] is None and cache.ensure_command(PIN) in stderr.getvalue()

        install_fixture(swatch, "0.8.82")
        other = cache.where(project)   # the swatch at another version does not stand in for the pin
        assert other.source == "missing" and "0.8.82" in other.reason and other.fix == cache.ensure_command(PIN), other
        install_fixture(swatch, PIN)
        fallback = cache.where(project)
        assert fallback.source == "swatch" and fallback.version == PIN and fallback.fix is None, fallback
        install_fixture(swatch, "0.8.82")
        shared = cache.shared_folder(PIN)
        install_fixture(shared, PIN)
        found = cache.where(nested)
        assert found.folder == shared and found.source == "shared" and not found.fix, found
        assert found.record()["folder"] == shared.as_posix() and found.record()["cli"] == cache.bin_path(shared).as_posix()

        install_fixture(project.parent, "0.8.222")
        assert cache.where(nested).version == "0.8.222" and "ancestor" in cache.where(nested).reason
        install_fixture(project, "0.8.82")
        local = cache.where(project)
        assert local.source == "local" and local.folder == project and local.version == "0.8.82", local
        put(project / cache.PACKAGE / "dist/renderSetupWorker.js", 'var CHROME_VERSION = "150.1.2.3";')
        assert hf_browser.chrome_pin(nested) == "150.1.2.3" or hf_browser._old_mac()
        assert cache.where(swatch).source == "swatch"

        unpinned = tmp / "ranged"
        put(unpinned / "package.json", {"devDependencies": {"hyperframes": f"^{PIN}"}})
        assert cache.where(unpinned).source == "swatch" and cache.where(unpinned).pin is None
        put(unpinned / "package.json", {"devDependencies": {"hyperframes": PIN}, "dependencies": {"hyperframes": "0.8.82"}})
        assert cache.where(unpinned).folder == shared
    with patch.object(cache.sys, "platform", "win32"):
        assert cache.bin_path(project).name == "hyperframes.cmd" and cache.bin_path(project, "browsers").name == "browsers.cmd"


def installs(log):
    return [r for r in map(json.loads, log.read_text(encoding="utf-8").splitlines())
            if r["tool"] == "npm" and r["args"][-1].startswith("hyperframes@")]


def check_ensure(tmp, env):
    ready = tmp / "install waiting"
    new_env = dict(env, OVH_TEST_HF_READY=str(ready))
    dest = Path(env["OVH_ENGINE_CACHE"]) / f"hyperframes@{PIN}"
    argv = [*CACHE, "ensure", PIN]
    kwargs = dict(env=new_env, cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8")
    first = subprocess.Popen(argv, **kwargs)
    second = None
    try:
        deadline = time.monotonic() + 10
        while not (ready.is_file() and ready.stat().st_size) and first.poll() is None and time.monotonic() < deadline:
            time.sleep(0.02)
        assert ready.is_file(), "npm never staged the install"
        staged = Path(ready.read_text(encoding="utf-8"))
        assert staged.parent == dest.parent and staged != dest and staged.is_dir() and not dest.exists()
        try:
            with ovh_filelock.hold(dest.with_name(dest.name + ".lock"), blocking=False):
                raise AssertionError("npm is running without the shared install lock")
        except BlockingIOError:
            pass
        second = subprocess.Popen(argv, **kwargs)
    finally:
        put(Path(str(ready) + ".go"), "continue")
        for process in (first, second):
            if process:
                out, err = process.communicate(timeout=30)
                assert process.returncode == 0 and out.strip() == dest.as_posix(), (out, err)
    assert not staged.exists() and cache.bin_path(dest).is_file()
    log = Path(env["OVH_TEST_HF_LOG"])
    records = installs(log)
    assert len(records) == 1 and records[0]["args"] == ["install", "--prefix", str(staged), "--no-save", "--no-fund", "--no-audit",
                                                        "--loglevel=error", f"hyperframes@{PIN}"], records
    assert records[0]["registry"] == "https://registry.npmmirror.com", records

    run(CACHE, "ensure", PIN, env=dict(env, OVH_TEST_HF_FAIL="1"), cwd=tmp)
    assert len(installs(log)) == 1, "ensure ran npm again for a complete install"
    bad = run(CACHE, "ensure", "0.8.80", env=dict(env, OVH_TEST_HF_FAIL="1"), cwd=tmp, rc=1)
    assert "simulated offline npm" in bad.stderr and cache.ensure_command("0.8.80") in bad.stderr, bad.stderr
    assert not list(dest.parent.glob(".hyperframes@*")) and not (dest.parent / "hyperframes@0.8.80").exists()
    # A tree left incomplete by an earlier/manual install is repaired only after npm succeeds.
    broken = dest.parent / "hyperframes@0.8.82"
    put(broken / cache.PACKAGE / "package.json", {"version": "0.8.82"})
    run(CACHE, "ensure", "0.8.82", env=dict(env, npm_config_registry="https://example.invalid/npm"), cwd=tmp)
    assert cache.bin_path(broken).is_file() and installs(log)[-1]["registry"] == "https://example.invalid/npm"
    config = tmp / "project config"
    put(config / ".npmrc", "registry=https://example.invalid/local-npm/\n")
    run(CACHE, "ensure", "0.8.83", env=env, cwd=config)
    assert installs(log)[-1]["registry"] == "https://example.invalid/local-npm/"
    run(CACHE, "ensure", "../../escape", env=env, cwd=tmp, rc=1)


PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>
html, body { margin: 0; background: #000; }
#root { width: 160px; height: 90px; }
</style><script src="https://cdn.jsdelivr.net/npm/gsap@3.14.2/dist/gsap.min.js"></script></head>
<body>
<div id="root" data-composition-id="main" data-start="0" data-duration="1" data-width="160" data-height="90"></div>
</body></html>
"""
RUNTIME = """window.__player = {
  getDuration() { return 1; },
  renderSeek(t) { document.getElementById('root').style.backgroundColor = t < 0.5 ? '#fe0020' : '#04dc37'; },
};
window.__renderReady = true;
"""


def check_projects(tmp, env):
    parent = tmp / "film projects 空格"
    log = Path(env["OVH_TEST_HF_LOG"])
    before = len(installs(log))
    second_entry = NATIVE if os.name == "nt" else BASH
    projects = []
    for entry, slug in ((NATIVE, "first"), (second_entry, "second")):
        result = run(entry, "new", "short", slug, "--effort", "quick", "--dir", parent, "--json", env=env)
        project = Path(json.loads(result.stdout)["project"])
        projects.append(project)
        assert not (project / "node_modules").exists(), result.stderr
        package = json.loads((project / "package.json").read_text(encoding="utf-8"))
        assert package["devDependencies"] == {"hyperframes": PIN} and package["scripts"]["dev"] == "ovh hf run . preview"
        asset = "assets/gsap-3.14.2.min.js"
        assert (project / asset).is_file() and asset in (project / "index.html").read_text(encoding="utf-8")
        where = run(CACHE, "where", project, "--json", env=env)
        status = json.loads(run(entry, "status", project, "--light", "--json", env=env).stdout)["hyperframes"]
        resolution = json.loads(where.stdout)
        assert status["source"] == resolution["source"] == "shared" and resolution["version"] == PIN
        assert resolution["folder"] == (Path(env["OVH_ENGINE_CACHE"]) / f"hyperframes@{PIN}").as_posix()
        assert resolution["cli"].endswith("/.bin/hyperframes" + (".cmd" if os.name == "nt" else ""))
        lock = json.loads((project / packs_lock.LOCK).read_text(encoding="utf-8"))
        assert lock == {"version": 1, "engines": {"hyperframes": {"version": PIN, "mode": "shared"}}, "packs": []}, lock
        verified = json.loads(run(entry, "pack", "verify", project, "--json", env=env).stdout)
        assert verified["engines"]["hyperframes"]["resolved"]["source"] == "shared", verified
        doctor = run(entry, "doctor", project, env=env)
        assert f"HyperFrames {PIN} (shared)" in doctor.stdout, doctor.stdout
    assert len(installs(log)) == before + 1, installs(log)
    assert all(r["tool"] != "npx" for r in map(json.loads, log.read_text(encoding="utf-8").splitlines()))

    project = projects[1]
    for command in ("lint", "snapshot", "inspect", "render", "browser"):
        args = [command] if command != "browser" else [command, "ensure"]
        r = run(second_entry, "hf", "run", project, *args, env=env)
        assert f"stand-in HyperFrames {command}" in r.stdout, r.stdout
    assert json.loads(log.read_text(encoding="utf-8").splitlines()[-1])["cwd"] == project.as_posix()

    empty = tmp / "would be offline"
    seeded_log = log.read_bytes()
    result = run(second_entry, "new", "short", "offline", "--no-install", "--local-deps", "--dir", empty, "--json", env=env)
    deferred = json.loads(result.stdout)["scaffold"]
    offline = next(empty.iterdir())
    assert deferred["skipped"] and deferred["finish"].endswith("portrait --local-deps")
    assert "--local-deps" in run(second_entry, "hf-init", offline, "portrait", "--local-deps", "--no-install", env=env).stdout
    assert log.read_bytes() == seeded_log and not (offline / "hyperframes.json").exists()
    assert not (offline / packs_lock.LOCK).exists()
    run(second_entry, "hf-init", offline, "portrait", "--local-deps", env=env)
    assert cache.bin_path(offline).is_file() and "(local)" in run(second_entry, "doctor", offline, env=env).stdout
    verified = json.loads(run(second_entry, "pack", "verify", offline, "--json", env=env).stdout)
    assert verified["engines"]["hyperframes"]["locked"] == {"version": PIN, "mode": "local"}, verified
    local_files = {p.relative_to(offline): p.read_bytes() for p in offline.rglob("*") if p.is_file() and ".ovh" not in p.parts}
    run(second_entry, "hf-init", offline, env=env)
    assert {p.relative_to(offline): p.read_bytes() for p in offline.rglob("*") if p.is_file() and ".ovh" not in p.parts} == local_files

    install_fixture(project, "0.8.82")
    result = run(second_entry, "pack", "verify", project, "--json", env=env, rc=1)
    changes = json.loads(result.stdout)["engines"]["hyperframes"]["differences"]
    assert {d["code"] for d in changes} == {"version_changed", "mode_changed"}, changes
    assert all(d["fix"] for d in changes)
    shutil.rmtree(project / "node_modules")
    run(second_entry, "pack", "verify", project, env=env)
    return projects, second_entry


def pixel(ffmpeg, frame):
    return subprocess.run([ffmpeg, "-v", "error", "-i", str(frame), "-frames:v", "1", "-vf", "scale=1:1",
                           "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture_output=True, check=True, timeout=25).stdout


def check_films(tmp, env, projects, second_entry):
    chrome = hf_browser.find_chrome(ROOT)
    ffmpeg = platform_env.which("ffmpeg")
    if not chrome or not ffmpeg:
        assert "--with-browser" not in sys.argv and os.environ.get("CI") != "true", "Chrome or FFmpeg is missing"
        return "film launch skipped without Chrome and FFmpeg"
    for project, entry in zip(projects, (NATIVE, second_entry)):
        film_env = dict(env, CHROME_PATH=chrome, OVH_HF_MODULES=str(tmp / "stale override"))
        frames = project / "out" / "frames"
        run(entry, "frames", project, "--at", "0,0.75", "--out", frames, env=film_env)
        assert [pixel(ffmpeg, f) for f in sorted(frames.glob("*.png"))] == [bytes.fromhex("fe0020"), bytes.fromhex("04dc37")]
        video = tmp / f"{project.name}.mp4"
        run(entry, "render", project, "--force", "--png", "--fps", "4", "--workers", "1", "--out", video, "--no-estimate", env=film_env)
        sidecar = Path(str(video) + ".render.json")
        render = json.loads(sidecar.read_text(encoding="utf-8"))
        assert render["kind"] == "hyperframes" and render["frames"] == 4 and video.is_file(), render
        r, g, b = pixel(ffmpeg, video)
        assert r > 230 and g < 30 and b < 65, (r, g, b)
        assert hf_browser.patch_source([str(video), "--frames", "0-1"]) == project
    return "frames and render draw through the shared runtime"


def main():
    with tempfile.TemporaryDirectory(prefix="ovh-engine-") as td:
        tmp = Path(td).resolve()
        check_order(tmp / "resolve")
        run([sys.executable, str(ROOT / "tools/ci/fixtures/hyperframes_npm.py")], "make", tmp / "bin")
        put(tmp / "scaffold.html", PAGE)
        put(tmp / "runtime.js", RUNTIME)
        put(tmp / "config/ovh/settings.json", {"mirror": "cn"})
        env = {k: v for k, v in os.environ.items() if not k.startswith(("OVH_ACTIVITY_", "OVH_TEST_HF_"))
               and k.lower() != "npm_config_registry" and k != "OVH_MIRROR"}
        env.update(PATH=str(tmp / "bin") + os.pathsep + env["PATH"], PYTHONUTF8="1", OVH_ACTIVITY_AGENT="0",
                   XDG_CONFIG_HOME=str(tmp / "config"), OVH_TEST_HF_LOG=str(tmp / "install.jsonl"),
                   OVH_TEST_HF_RUNTIME=str(tmp / "runtime.js"), OVH_TEST_HF_SCAFFOLD=str(tmp / "scaffold.html"),
                   NPM_CONFIG_USERCONFIG=str(tmp / "user.npmrc"), NPM_CONFIG_GLOBALCONFIG=str(tmp / "global.npmrc"),
                   HYPERFRAMES_VERSION=PIN, OVH_ENGINE_CACHE=str(tmp / "install cache 空格"))
        check_ensure(tmp, env)
        put(tmp / "config/ovh/settings.json", {"mirror": "off"})
        env.update(OVH_ENGINE_CACHE=str(tmp / "project cache 空格"))
        projects, second_entry = check_projects(tmp, env)
        films = check_films(tmp, env, projects, second_entry)
    print(f"lookup order, portable paths, locked installs and recovery, shared and local scaffolds, offline flags; {films}")


if __name__ == "__main__":
    main()
