"""Cross-platform `ovh` Python CLI parity & Windows end-to-end pipeline checks (a test of static_checks).

usage: python3 tools/ci/py/static_checks/cli_portable.py [--with-e2e]

1. Verifies tools/cli.py dispatches every command in tools/commands.json (exact 1:1 parity) and that bin/ovh,
   bin/ovh.cmd and bin/vh.cmd exist.
2. Runs the native platform wrapper (bin/ovh on POSIX; bin/ovh.cmd and bin/vh.cmd on Windows) through:
   version --json, commands --brief, types, effort quick (parity with bin/vh on POSIX), doctor --json,
   tts --default-provider (platform-aware qwen vs edge), readpath.effort (zero bash), unknown-command --json,
   new page --effort quick --json, new short --no-install --json, style apply, and sync-agents --check.
3. Regression checks: cancel POSIX+Windows matchers (relative paths, combined short flags, spaces, sh/editors),
   consecutive secret-flag scrubbing, surrogate-safe & long-path ActivityRun, Playwright 1.60 upstream Chromium
   layout, tts --resume-provider (@id English lines), invalid ~user --json handling, forced mkdtemp failure in
   check --json, corrupt/truncated MP4 check --json failure, inherited PYTHONIOENCODING=cp1252 in Node bridges,
   Windows ERRORLEVEL/relative-PATH/broken-py/metacharacter wrapper hardening, and POSIX single-SIGTERM + safe
   isolated-group kill_tree forwarding. Also checks swatch staging, mux record paths and the Windows installer.
4. With --with-e2e: native new page → frames → render → check → status / versions, then mux a stereo WAV and
   check the finished film with sound. No Bash/WSL is needed for the film pipeline.
"""
import argparse
import contextlib
import io
import json
import math
import os
import platform
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
import cancel        # noqa: E402
import checkrec      # noqa: E402
import cli           # noqa: E402
import platform_env  # noqa: E402
import procutil      # noqa: E402
import readpath      # noqa: E402
import versions      # noqa: E402
from audio import mux  # noqa: E402


_CMD_META_RE = re.compile(r'[\s&|<>^()%!;"\']')


def _cmd_quote_segment(seg, *, escape_bang=False):
    # Escape backslashes before quotes and at the end of a quoted segment per Windows CommandLineToArgvW.
    s = re.sub(r'(\\*)"', lambda m: m.group(1) * 2 + '\\"', seg)
    s = re.sub(r'(\\+)$', lambda m: m.group(1) * 2, s)
    if escape_bang:
        s = s.replace("^", "^^").replace("!", "^!")
    return f'"{s}"'


def _cmd_quote_arg(arg, *, escape_bang=False):
    """Quote one argument for cmd.exe /d /s /c so spaces, &, (), !, %, trailing \\ and ; stay literal."""
    s = str(arg)
    if not s:
        return '""'
    if "%" in s:
        # Break out of quotes around each % and escape it with ^% so cmd.exe /c neither expands %VAR% nor drops %.
        return "^%".join(_cmd_quote_segment(p, escape_bang=escape_bang) if p else "" for p in s.split("%"))
    if _CMD_META_RE.search(s) or s.endswith("\\"):
        return _cmd_quote_segment(s, escape_bang=escape_bang)
    return s


def _run_wrapper(wrapper_path, args, *, cwd=None, env=None, timeout=120, delayed_expansion=False):
    e = dict(os.environ, PYTHONUTF8="1")
    if env:
        e.update(env)
    work = str(cwd or ROOT)
    if sys.platform == "win32":
        comspec = os.environ.get("COMSPEC") or r"C:\Windows\System32\cmd.exe"
        items = [str(wrapper_path), *args]
        escape_bang = delayed_expansion and any("!" in str(x) for x in items)
        inner = " ".join(_cmd_quote_arg(x, escape_bang=escape_bang) for x in items)
        flags = "/d /v:on /s /c" if delayed_expansion else "/d /s /c"
        # Pass an explicit outer-quoted command string to cmd.exe /s /c so spaces and &/() in both wrapper and args work.
        cmdline = f'"{comspec}" {flags} "{inner}"'
        return subprocess.run(cmdline, cwd=work, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=timeout, env=e)
    return subprocess.run([str(wrapper_path), *args], cwd=work, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=e)


def _ovh(args, **kw):
    w = ROOT / "bin" / ("ovh.cmd" if sys.platform == "win32" else "ovh")
    return _run_wrapper(w, args, **kw)


def _vh_win(args, **kw):
    return _run_wrapper(ROOT / "bin" / "vh.cmd", args, **kw)


def _run_raw(argv, *, env=None, timeout=120):
    e = dict(os.environ, PYTHONUTF8="1")
    if env:
        e.update(env)
    return subprocess.run(argv, cwd=str(ROOT), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout, env=e)


E2E_HTML = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=1280, height=720">
<title>OVH Windows E2E</title>
<style>html,body{margin:0;padding:0;width:1280px;height:720px;overflow:hidden;background:#0f172a}</style>
</head>
<body>
<canvas id="c" width="1280" height="720"></canvas>
<script>
const c = document.getElementById("c");
const ctx = c.getContext("2d");
window.film = {
  width: 1280,
  height: 720,
  duration: 2,
  fps: 30,
  frame(t) {
    const p = Math.max(0, Math.min(1, t / 2));
    ctx.fillStyle = "#0f172a";
    ctx.fillRect(0, 0, 1280, 720);
    ctx.fillStyle = "#38bdf8";
    ctx.fillRect(80 + Math.round(p * 820), 260, 280, 200);
    ctx.fillStyle = "#f8fafc";
    ctx.fillRect(80, 520, Math.round(200 + p * 920), 24);
  }
};
window.film.frame(0);
</script>
</body>
</html>
"""


def _check_swatch_stage():
    renderer = ROOT / "tools" / "swatch_render.py"
    r = _run_raw([sys.executable, str(renderer), "--help"])
    assert r.returncode == 0 and "--stage-only" in r.stdout and "SWATCH_STALL" in r.stdout, r

    with tempfile.TemporaryDirectory(prefix="vh-swatch-stage ") as td:
        root = Path(td)
        sw = root / "styles" / "_swatch"
        shutil.copytree(ROOT / "styles" / "_swatch", sw, ignore=shutil.ignore_patterns("out", "node_modules", "render.sh"))
        (root / "tools").mkdir()
        for name in ("swatch_render.py", "styles.py", "hf_browser.py", "engine_cache.py", "settings.py", "jsonerr.py",
                     "ovh_filelock.py", "platform_env.py", "procutil.py"):
            shutil.copy2(ROOT / "tools" / name, root / "tools" / name)
        library = root / "components" / "lib"
        library.mkdir(parents=True)
        shutil.copy2(ROOT / "components" / "lib" / "index.js", library)
        (library / "slots.json").write_text("{}", encoding="utf-8")
        (library / "media").mkdir()
        (library / "media" / "sheet.jpg").touch()
        node = platform_env.which("node")
        assert node, "swatch staging needs Node.js for the scene's syntax check"
        # The renderer and ffmpeg are prerequisites for the CLI but do not run during staging.
        suffix = ".exe" if sys.platform == "win32" else ""
        hf = sw / "node_modules" / ".bin" / ("hyperframes.cmd" if suffix else "hyperframes")
        hf.parent.mkdir(parents=True)
        (hf.parent.parent / "hyperframes").mkdir()
        ffmpeg, ffprobe = (root / (name + suffix) for name in ("ffmpeg", "ffprobe"))
        for p in (hf, ffmpeg, ffprobe):
            p.touch()
            p.chmod(0o755)
        env = {"PATH": str(Path(node).parent), "OVH_FFMPEG": str(ffmpeg), "OVH_FFPROBE": str(ffprobe)}
        r = _run_raw([sys.executable, str(root / "tools" / renderer.name), "demo", "--stage-only"], env=env)
        assert r.returncode == 0 and "stage ready" in r.stdout, r
        stage = sw / "out" / "stage" / "demo"
        page = (stage / "index.html").read_text(encoding="utf-8")
        assert "window.__swatchSpec" in page and '"default":"demo"' in page
        assert (stage / "demo" / "swatch.js").is_file()
        assert (stage / "components" / "lib" / "index.js").is_file()
        assert (stage / "components" / "lib" / "slots.json").is_file()
        assert not (stage / "components" / "lib" / "media").exists()
        assert not stage.with_suffix(".lock").exists()


def _check_mux_record():
    with tempfile.TemporaryDirectory(prefix="vh-mux-paths ") as td:
        root = Path(td)
        out = root / "out" / "final.mp4"
        out.parent.mkdir()
        out.touch()
        with patch.object(mux, "duration", return_value=2.0):
            mux.record(out.with_name("draft.mp4"), root / "audio" / "mix.wav", [root / "subs" / "en.srt"], out)
        sidecar = json.loads(out.with_suffix(".mp4.mux.json").read_text(encoding="utf-8"))
        assert sidecar["video"] == "draft.mp4" and sidecar["audio"] == "../audio/mix.wav", sidecar
        assert sidecar["subtitles"] == ["../subs/en.srt"], sidecar


def _check_windows_installer():
    installer = ROOT / "install.ps1"
    assert installer.read_bytes().isascii(), "Windows PowerShell 5.1 needs the installer to be ASCII"
    powershells = []
    if sys.platform == "win32":
        powershells.append(procutil.win_system_exe("WindowsPowerShell", "v1.0", "powershell.exe"))
    pwsh = platform_env.which("pwsh")
    if pwsh:
        powershells.append(pwsh)
    if not powershells:
        return False

    script_path = str(installer).replace("'", "''")
    parse = (
        "$tokens = $null; $issues = $null; "
        f"$ast = [System.Management.Automation.Language.Parser]::ParseFile('{script_path}', [ref]$tokens, [ref]$issues); "
        "if ($issues.Count) { $issues | Out-String | Write-Error; exit 1 }; "
    )
    # Run the installer's actual checkout function against a file:// remote, without running its setup steps.
    update = parse + (
        "$ErrorActionPreference = 'Stop'; "
        "$functions = @('Invoke-Native', 'Invoke-Required', 'Invoke-Line', 'Update-Checkout'); "
        "foreach ($def in $ast.FindAll({ param($node) "
        "$node -is [System.Management.Automation.Language.FunctionDefinitionAst] -and $functions -contains $node.Name }, "
        "$true)) { . ([scriptblock]::Create($def.Extent.Text)) }; "
        "$git = $env:OVH_TEST_GIT; Update-Checkout $env:OVH_TEST_CHECKOUT"
    )
    with tempfile.TemporaryDirectory(prefix="vh-win-install ") as td:
        target = Path(td) / "install destination"
        missing_python = str(target / "missing-python.exe")
        for exe in powershells:
            ps = [exe, "-NoProfile", "-NonInteractive"]
            r = _run_raw([*ps, "-Command", parse])
            assert r.returncode == 0, r
            r = _run_raw([*ps, "-ExecutionPolicy", "Bypass", "-File", str(installer), "-Help"])
            assert r.returncode == 0 and "-DryRun" in r.stdout, r
            r = _run_raw([*ps, "-ExecutionPolicy", "Bypass", "-File", str(installer), "-DryRun", "-Dir", str(target),
                          "-Refs", "-NoSkill", "-Mirror", "off", "-Obscura", "-Studio"],
                         env={"OVH_PYTHON": missing_python})
            assert r.returncode == 0 and str(target) in r.stdout and "doctor --fill-local --first" in r.stdout, r
            assert not r.stderr.strip() and "Python 3.9+: winget" not in r.stdout, r
            assert "Register skills" not in r.stdout and "Fetch the read-only" in r.stdout, r
            assert not list(Path(td).iterdir()), "installer dry run wrote to the destination"

        git = platform_env.which("git")
        assert git, "the installer checkout test needs Git"
        upstream = Path(td) / "upstream"
        for args in (
            ["init", "-q", str(upstream)],
            ["-C", str(upstream), "-c", "user.name=CI", "-c", "user.email=ci@example.invalid", "-c", "commit.gpgsign=false",
             "commit", "-qm", "initial", "--allow-empty"],
            ["clone", "-q", "--depth", "1", "--", upstream.as_uri(), str(target)],
        ):
            r = _run_raw([git, *args])
            assert r.returncode == 0, r
        checkout = [git, "-C", str(target)]
        r = _run_raw([*checkout, "rev-parse", "--is-shallow-repository"])
        assert r.returncode == 0 and r.stdout.strip() == "true", r
        (target / "staged.txt").write_text("local changes\n", encoding="ascii")
        r = _run_raw([*checkout, "add", "staged.txt"])
        assert r.returncode == 0, r
        for exe in powershells:
            # An unchanged tip must allow a no-op update even with a staged edit.
            r = _run_raw([exe, "-NoProfile", "-NonInteractive", "-Command", update],
                         env={"OVH_TEST_GIT": git, "OVH_TEST_CHECKOUT": str(target)})
            assert r.returncode == 0, r
            r = _run_raw([*checkout, "status", "--porcelain"])
            assert r.returncode == 0 and r.stdout.rstrip() == "A  staged.txt", r
    return True


def _write_mix(path):
    """Two seconds of a gently panned C-major chord at approximately −16 LUFS."""
    rate = 48_000
    count = 2 * rate
    fade_frames = round(rate * 0.025)
    notes = [(261.626, 0.12, 0.105, 0.2), (329.628, 0.10, 0.11, 1.3), (391.995, 0.105, 0.11, 2.5)]
    data = bytearray()
    for frame in range(count):
        edge = min(1.0, (frame + 1) / fade_frames, (count - frame) / fade_frames)
        gain = (1 - math.cos(math.pi * edge)) / 2
        left = right = 0.0
        for freq, l, r, phase in notes:
            tone = math.sin(math.tau * freq * frame / rate + phase)
            left += l * tone
            right += r * tone
        data.extend(struct.pack("<hh", round(32767 * gain * left), round(32767 * gain * right)))
    path.parent.mkdir(exist_ok=True)
    with wave.open(str(path), "wb") as f:
        f.setparams((2, 2, rate, count, "NONE", "not compressed"))
        f.writeframes(data)


def _check_audio_film(proj):
    _write_mix(proj / "audio" / "mix.wav")
    r = _ovh(["mux", "out/draft.mp4", "audio/mix.wav", "out/final.mp4"], cwd=proj)
    assert r.returncode == 0, f"ovh mux failed:\n{r.stdout}\n{r.stderr}"
    data = (proj / "out" / "final.mp4.mux.json").read_text(encoding="utf-8")
    assert "\\" not in data, data
    assert json.loads(data)["audio"] == "../audio/mix.wav", data
    r = _ovh(["check", "out/final.mp4", "--json"], cwd=proj, timeout=180)
    assert r.returncode == 0, f"ovh check with audio failed:\n{r.stdout}\n{r.stderr}"
    ck = json.loads(r.stdout)
    assert ck["verdict"] == "pass" and ck["counts"]["fail"] == 0, ck
    assert any(s["type"] == "audio" and s["channels"] == 2 and s["sample_rate"] == 48_000
               for s in ck["probe"]["streams"]), ck
    assert not any(f["kind"] == "check.silence" for f in ck["findings"]), ck


def _check_regressions():
    # 1. cancel matchers recognize tools/cli.py (absolute & relative) and bin/ovh (direct & sh) on POSIX & Windows,
    #    and reject editors, wrong subcommands, and combined short -c/-m execution flags.
    for sub in ("render", "check", "tts", "web"):
        win_py = rf'"C:\Program Files\Python312\python.exe" "C:\Program Files\OVH\tools\cli.py" {sub} proj'
        win_py3 = rf'C:\Windows\py.exe -3 "C:\OVH\bin\..\tools\cli.py" {sub} proj'
        win_rel = rf'python.exe -Xtracemalloc tools\cli.py {sub} proj'
        win_pyc = rf'python.exe --check-hash-based-pycs always tools\cli.py {sub} proj'
        assert cancel._is_ours_win(sub, win_py), f"win cancel missed {sub}: {win_py}"
        assert cancel._is_ours_win(sub, win_py3), f"win py -3 cancel missed {sub}: {win_py3}"
        assert cancel._is_ours_win(sub, win_rel), f"win relative tools/cli.py missed {sub}: {win_rel}"
        assert cancel._is_ours_win(sub, win_pyc), f"win --check-hash-based-pycs missed {sub}: {win_pyc}"
        assert cancel._is_shell_win(win_py) and cancel._is_shell_win(win_py3) and cancel._is_shell_win(win_rel)
        assert not cancel._is_ours_win("deliver", win_py), f"win cancel matched wrong cmd for {sub}"
        assert not cancel._is_ours_win(sub, rf'"C:\Program Files\VS Code\Code.exe" "C:\OVH\tools\cli.py" {sub}')
        assert not cancel._is_ours_win(sub, rf'python.exe -c "print(\"/tools/cli.py {sub}\")"')
        assert not cancel._is_ours_win(sub, rf'python.exe -uc "print(\"/tools/cli.py {sub}\")"')
        assert not cancel._is_ours_win(sub, rf'python.exe -Bm http.server tools\cli.py {sub}')
        if sys.platform != "win32":
            pos_py = f"/usr/bin/python3 /opt/ovh/tools/cli.py {sub} proj"
            pos_rel = f"python3 -Xutf8 tools/cli.py {sub} proj"
            pos_pyc = f"python3 --check-hash-based-pycs always tools/cli.py {sub} proj"
            pos_bin = f"/opt/ovh/bin/ovh {sub} proj"
            pos_sh = f"/bin/sh /opt/ovh/bin/ovh {sub} proj"
            assert cancel.is_ours(sub, pos_py), f"posix cancel missed {sub}: {pos_py}"
            assert cancel.is_ours(sub, pos_rel), f"posix relative tools/cli.py missed {sub}: {pos_rel}"
            assert cancel.is_ours(sub, pos_pyc), f"posix --check-hash-based-pycs missed {sub}: {pos_pyc}"
            assert cancel.is_ours(sub, pos_bin), f"posix cancel missed bin/ovh {sub}"
            assert cancel.is_ours(sub, pos_sh), f"posix sh bin/ovh missed {sub}"
            assert cancel._is_shell(pos_py) and cancel._is_shell(pos_rel) and cancel._is_shell(pos_bin) and cancel._is_shell(pos_sh)
            assert not cancel.is_ours("deliver", pos_py)
            assert not cancel.is_ours(sub, f"vim /opt/ovh/tools/cli.py {sub}")
            assert not cancel.is_ours(sub, f"vim /opt/ovh/bin/ovh {sub}")
            assert not cancel.is_ours(sub, f"python3 -c 'print(\"/tools/cli.py {sub}\")'")
            assert not cancel.is_ours(sub, f"python3 -uc 'print(\"/tools/cli.py {sub}\")'")
            assert not cancel.is_ours(sub, f"python3 -Bm http.server /opt/ovh/tools/cli.py {sub}")
            assert not cancel.is_ours(sub, f"python3 /tmp/other.py /opt/ovh/tools/cli.py {sub}")

    # Node inline eval/print/check forms must NEVER match OVH render/frames/patch scripts
    for bad_node in (
        'node --eval=1 tools/film/render.mjs proj',
        'node --print=1 tools/film/render.mjs proj',
        'node -pe 1 tools/film/render.mjs proj',
        'node -c tools/film/render.mjs proj',
        'node --check tools/film/render.mjs proj',
    ):
        assert not cancel._is_ours_win("render", bad_node), f"win cancel misclassified inline node: {bad_node}"
        if sys.platform != "win32":
            assert not cancel.is_ours("render", bad_node), f"posix cancel misclassified inline node: {bad_node}"
    assert cancel._is_ours_win("render", r'node.exe -C import tools\film\render.mjs proj')
    if sys.platform != "win32":
        assert cancel.is_ours("render", "node -C import tools/film/render.mjs proj")

    if sys.platform != "win32":
        # Space-containing Python binary path AND cwd-relative spaced script path on POSIX
        with tempfile.TemporaryDirectory(prefix="vh py space ") as td:
            py_link = Path(td) / "python3"
            py_link.symlink_to(sys.executable)
            cl = f"{py_link} {ROOT / 'tools' / 'cli.py'} render proj"
            assert cancel.is_ours("render", cl), f"posix cancel missed spaced python: {cl}"
            assert cancel._is_shell(cl)
            sub_tools = Path(td) / "my repo" / "tools"
            sub_tools.mkdir(parents=True)
            (sub_tools / "cli.py").symlink_to(ROOT / "tools" / "cli.py")
            cl_rel = "python3 my repo/tools/cli.py render proj"
            assert cancel.is_ours("render", cl_rel, cwd=td), f"posix cancel missed cwd-relative spaced script: {cl_rel}"
            # Real ps output with consecutive spaces, non-ASCII UTF-8 (macOS BSD vis M- escapes), and tab
            for dname in ("two  spaces", "中文 space", "one\ttab"):
                sc = Path(td) / dname / "tools" / "cli.py"
                sc.parent.mkdir(parents=True)
                sc.write_text("import time; time.sleep(10)\n", encoding="utf-8")
                with subprocess.Popen([sys.executable, "-B", str(sc), "render", td], stdin=subprocess.DEVNULL) as ps_p:
                    try:
                        time.sleep(0.1)
                        info = procutil.process_info(ps_p.pid)
                        assert info and cancel.is_ours("render", info[2], cwd=td), f"real ps cancel missed {dname!r}: {info!r}"
                    finally:
                        ps_p.terminate()
                        ps_p.wait(timeout=5)

    # 2. consecutive secret flags scrubbed cleanly + surrogate & long-Chinese-path ActivityRun safety
    scrubbed = cli._scrub_args(["--token", "--api-key", "secret123", "--header", "-x", "topsecret"], "proj")
    assert scrubbed == ["--token", "--api-key", "…", "--header", "-x", "…"], f"bad scrub: {scrubbed}"
    with tempfile.TemporaryDirectory(prefix="vh-act-sur-") as td:
        deep = Path(td) / ("视频项目测试目录" * 6) / ("子目录中文路径" * 6)
        deep.mkdir(parents=True)
        act = cli.ActivityRun()
        old_env = {k: os.environ.get(k) for k in ("OVH_ACTIVITY_LOG", "OVH_ACTIVITY_RUN", "OVH_ACTIVITY_PID", "OVH_ACTIVITY_T0", "OVH_ACTIVITY_CMD")}
        try:
            act.begin(deep, "status", ["bad\udcffarg"])
            assert act.run_id is not None and os.environ.get("OVH_ACTIVITY_RUN") == act.run_id, "long Chinese path dropped start line"
            act.summary = "done\udcfe"
            act.end(0)
        finally:
            for k, v in old_env.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        lines = (deep / ".ovh" / "activity.jsonl").read_text(encoding="utf-8").splitlines()
        with patch.dict(os.environ, {"OVH_ACTIVITY": "0"}):   # a client's own previews: not logged
            off = cli.ActivityRun()
            off.begin(deep, "thumbs", [])
            off.end(0)
        assert (deep / ".ovh" / "activity.jsonl").read_text(encoding="utf-8").splitlines() == lines, "OVH_ACTIVITY=0 was logged"
        assert len(lines) == 2 and "\\xff" in lines[0] and "\\xfe" in lines[1], lines

    # 3. Playwright 1.60 upstream Chromium + --only-shell headless_shell layout
    with tempfile.TemporaryDirectory(prefix="vh-pw-") as td:
        pw = Path(td)
        if sys.platform == "win32":
            p_old = pw / "chromium-1100" / "chrome-win64" / "chrome.exe"
            p_new = pw / "chromium-1200" / "chrome-win64" / "chrome.exe"
            p_hs = pw / "chromium_headless_shell-1205" / "chrome-headless-shell-win64" / "chrome-headless-shell.exe"
        elif sys.platform == "darwin":
            p_old = pw / "chromium-1100" / "chrome-mac-arm64" / "Google Chrome for Testing.app" / "Contents" / "MacOS" / "Google Chrome for Testing"
            p_new = pw / "chromium-1200" / "chrome-mac-arm64" / "Google Chrome for Testing.app" / "Contents" / "MacOS" / "Google Chrome for Testing"
            p_hs = pw / "chromium_headless_shell-1205" / "chrome-headless-shell-mac-arm64" / "chrome-headless-shell"
        else:
            p_old = pw / "ms-playwright" / "chromium-1100" / "chrome-linux64" / "chrome"
            p_new = pw / "ms-playwright" / "chromium-1200" / "chrome-linux64" / "chrome"
            p_hs = pw / "ms-playwright" / "chromium_headless_shell-1205" / "chrome-headless-shell-linux64" / "chrome-headless-shell"
        for p in (p_old, p_new, p_hs):
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("#!/bin/sh\n", encoding="utf-8")
            if sys.platform != "win32":
                os.chmod(p, 0o755)
        fake_env = {"XDG_CACHE_HOME": str(pw)} if sys.platform.startswith("linux") else {"PLAYWRIGHT_BROWSERS_PATH": str(pw)}
        cands = platform_env.chrome_candidates(env=fake_env, which=lambda _: None, home=pw)
        assert str(p_new) in cands and str(p_old) in cands and cands.index(str(p_new)) < cands.index(str(p_old)), cands
        assert str(p_hs) in cands, f"headless_shell missed: {cands}"

    # 3b. POSIX platform_env.which resolves relative PATH entries to absolute paths
    if sys.platform != "win32":
        with tempfile.TemporaryDirectory(prefix="vh-relwhich-") as td:
            sub = Path(td) / "bin"
            sub.mkdir()
            exe = sub / "ovh-rel-tool"
            exe.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            os.chmod(exe, 0o755)
            old_cwd = os.getcwd()
            try:
                os.chdir(td)
                got = platform_env.which("ovh-rel-tool", env={"PATH": "bin"})
            finally:
                os.chdir(old_cwd)
            assert got and os.path.isabs(got) and Path(got).resolve() == exe.resolve(), f"relative which leaked: {got}"

    # 4. tts --resume-provider uses official parse_script (@id English lines pick en/_run.json over zh/_run.json)
    with tempfile.TemporaryDirectory(prefix="vh-tts-res-") as td:
        p = Path(td)
        (p / "audio" / "vo" / "zh").mkdir(parents=True)
        (p / "audio" / "vo" / "en").mkdir(parents=True)
        (p / "audio" / "script.txt").write_text("@hook Hello world from OVH.\n", encoding="utf-8")
        (p / "audio" / "vo" / "zh" / "_run.json").write_text(json.dumps({"provider": "gemini"}), encoding="utf-8")
        (p / "audio" / "vo" / "en" / "_run.json").write_text(json.dumps({"provider": "edge"}), encoding="utf-8")
        assert cli._tts_resume_provider(str(p), "") == "edge", "failed to pick en/_run.json for @id English script"
        assert cli._tts_resume_provider(str(p), "zh") == "gemini"

    # 5. Unexpandable ~user path under --json returns structured JSON error (no unhandled traceback / empty stdout)
    r_tilde = _ovh(["check", "~no_such_ovh_user_xyz/missing.mp4", "--json"])
    assert r_tilde.returncode != 0 and r_tilde.stdout.strip(), f"~user check --json empty: {r_tilde.returncode} {r_tilde.stderr}"
    assert "error" in json.loads(r_tilde.stdout), r_tilde.stdout

    # 6. Forced tempfile.mkdtemp failure in cmd_check still runs probes and emits JSON verdict
    with tempfile.TemporaryDirectory(prefix="vh-mkdtemp-") as td:
        bad_vid = Path(td) / "bad.mp4"
        bad_vid.write_text("not a video", encoding="utf-8")
        orig_mkdtemp = tempfile.mkdtemp
        buf_out, buf_err = io.StringIO(), io.StringIO()
        try:
            def _boom(*_a, **_kw):
                raise FileNotFoundError("no usable temporary directory found")
            tempfile.mkdtemp = _boom
            with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
                rc_mk = cli.cmd_check([str(bad_vid), "--json"], cli.ActivityRun())
        finally:
            tempfile.mkdtemp = orig_mkdtemp
        assert rc_mk != 0 and buf_out.getvalue().strip(), f"mkdtemp fallback empty: rc={rc_mk} err={buf_err.getvalue()}"
        assert json.loads(buf_out.getvalue())["verdict"] == "fail", buf_out.getvalue()

    # 7. Truncated faststart MP4 (90% kept — partially decodable!) MUST fail ovh check --json, isoframes, and bin/vh check
    ffmpeg = platform_env.which("ffmpeg")
    if ffmpeg:
        with tempfile.TemporaryDirectory(prefix="vh-trunc-") as td:
            good = Path(td) / "fast.mp4"
            trunc = Path(td) / "trunc90.mp4"
            subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x180:d=2:r=25",
                            "-movflags", "+faststart", "-pix_fmt", "yuv420p", str(good)], check=True)
            raw = good.read_bytes()
            trunc.write_bytes(raw[:int(len(raw) * 0.90)])
            r_tr = _ovh(["check", str(trunc), "--json"])
            assert r_tr.returncode == 1, f"90% truncated MP4 returned exit {r_tr.returncode}: {r_tr.stdout}\n{r_tr.stderr}"
            tr_doc = json.loads(r_tr.stdout)
            assert tr_doc["verdict"] == "fail", tr_doc
            try:
                import isoframes as _iso
            except ImportError:
                _iso = None
            if _iso is not None:
                try:
                    _iso.frames(trunc, 320, 180)
                    raise AssertionError("isoframes.frames unexpectedly accepted 90%-truncated MP4")
                except RuntimeError:
                    pass
            if sys.platform != "win32":
                r_vh_tr = _run_raw([os.environ.get("VH_BASH", "bash"), str(ROOT / "bin" / "vh"), "check", str(trunc)])
                assert r_vh_tr.returncode != 0, f"bin/vh check accepted 90%-truncated MP4:\n{r_vh_tr.stdout}\n{r_vh_tr.stderr}"
            # Bilingual MP4 with corrupted secondary audio stream (0:a:1) MUST also fail strict decode
            ffprobe = platform_env.which("ffprobe")
            if ffprobe:
                bi = Path(td) / "bilingual.mp4"
                subprocess.run([ffmpeg, "-nostdin", "-v", "error",
                                "-f", "lavfi", "-i", "testsrc2=s=160x90:d=2:r=25",
                                "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
                                "-f", "lavfi", "-i", "sine=frequency=880:duration=2",
                                "-map", "0:v:0", "-map", "1:a:0", "-map", "2:a:0",
                                "-c:v", "libx264", "-c:a", "aac", "-movflags", "+faststart", str(bi)], check=True)
                pkts = json.loads(subprocess.check_output([ffprobe, "-v", "error", "-select_streams", "a:1",
                                                           "-show_entries", "packet=pos,size", "-of", "json", str(bi)]))["packets"]
                bdata = bytearray(bi.read_bytes())
                for pk in pkts[10:20]:
                    at, sz = int(pk["pos"]), int(pk["size"])
                    bdata[at:at + sz] = b"\xff" * sz
                bi.write_bytes(bdata)
                r_bi = _ovh(["check", str(bi), "--json"])
                assert r_bi.returncode == 1 and json.loads(r_bi.stdout)["verdict"] == "fail", f"corrupt a:1 passed ovh check: {r_bi.stdout}"
                if sys.platform != "win32":
                    r_vh_bi = _run_raw([os.environ.get("VH_BASH", "bash"), str(ROOT / "bin" / "vh"), "check", str(bi)])
                    assert r_vh_bi.returncode != 0, f"corrupt a:1 passed bin/vh check:\n{r_vh_bi.stdout}\n{r_vh_bi.stderr}"

    # 7b. versions.py heals an entry moved to out/versions/<id>/ before versions.json was updated (interrupted commit recovery)
    with tempfile.TemporaryDirectory(prefix="vh-ver-rec-") as td:
        p = Path(td)
        (p / "BRIEF.md").write_text("# Brief\n", encoding="utf-8")
        out_dir = p / "out"
        out_dir.mkdir()
        kept_dir = out_dir / "versions" / "v1"
        kept_dir.mkdir(parents=True)
        kept_file = kept_dir / "draft.mp4"
        kept_file.write_bytes(b"old-film-bytes")
        st_k = kept_file.stat()
        (out_dir / "versions" / "versions.json").write_text(json.dumps({
            "version": 1, "next": 2, "events": [],
            "versions": [{
                "id": "v1", "n": 1, "t": 1.0, "at": "2026-01-01T00:00:00Z",
                "film": "out/draft.mp4", "file": "out/draft.mp4", "sidecar": None,
                "made_by": "render", "from": None, "note": None, "changed": None,
                "check": None, "state": "current", "size": st_k.st_size, "mtime": round(st_k.st_mtime, 6),
            }],
        }), encoding="utf-8")
        L = versions.listing(p)
        assert L["versions"][0]["state"] == "kept" and L["versions"][0]["file"] == "out/versions/v1/draft.mp4", L

    # 7c. cmd_new --json rolls back directory when status.py returns incomplete JSON ({})
    with tempfile.TemporaryDirectory(prefix="vh-new-rb-") as td:
        orig_run = cli._run
        def _fake_status_run(argv, **kw):
            if any(str(a).endswith("status.py") for a in argv):
                return subprocess.CompletedProcess(argv, 0, "{}", "")
            return orig_run(argv, **kw)
        buf_out, buf_err = io.StringIO(), io.StringIO()
        try:
            cli._run = _fake_status_run
            with contextlib.redirect_stdout(buf_out), contextlib.redirect_stderr(buf_err):
                rc_rb = cli.cmd_new(["short", "rb-test", "--engine", "page", "--dir", td, "--json"], cli.ActivityRun())
        finally:
            cli._run = orig_run
        assert rc_rb != 0, f"incomplete status.py JSON did not fail cmd_new: {buf_out.getvalue()}"
        assert not list(Path(td).iterdir()), f"cmd_new failed to roll back directory: {list(Path(td).iterdir())}"

    # 7d. checkrec JSON boundary sanitizes lone surrogates (and POSIX raw 0xff filenames round-trip cleanly)
    bad_rec = checkrec._sanitize({"video": "out/clip-\udcff.mp4", "nested": [{"name": "a\udcfe"}]})
    assert "\\xff" in bad_rec["video"] and "\\xfe" in bad_rec["nested"][0]["name"]
    json.dumps(bad_rec, ensure_ascii=False)
    if sys.platform != "win32":
        with tempfile.TemporaryDirectory(prefix="vh-rawff-") as td:
            p = Path(td)
            (p / "BRIEF.md").write_text("# Brief\n", encoding="utf-8")
            (p / "out").mkdir()
            raw_path = os.fsencode(str(p / "out")) + b"/clip-\xff.mp4"
            created_raw = False
            try:
                with open(raw_path, "wb") as fh:
                    fh.write(b"not a valid mp4")
                created_raw = True
            except OSError:
                pass  # macOS APFS rejects invalid UTF-8 filenames with EILSEQ; Linux runs this end-to-end
            if created_raw:
                r_ff = _ovh(["check", str(p), "--json"])
                assert r_ff.returncode == 1 and r_ff.stdout.strip(), f"raw 0xff check failed: {r_ff.returncode} {r_ff.stderr}"
                assert json.loads(r_ff.stdout)["verdict"] == "fail", r_ff.stdout

    # 7e. _cmd_quote_arg unit checks for %TEMP%, trailing backslash, and delayed expansion !
    assert _cmd_quote_arg("no-such-%TEMP%") == '"no-such-"^%"TEMP"^%'
    assert _cmd_quote_arg("a b\\") == '"a b\\\\"'
    assert _cmd_quote_arg("no-such!a&b(c)", escape_bang=True) == '"no-such^!a&b(c)"'

    # 8. Node -> Python edit.mjs bridge ignores inherited PYTHONIOENCODING=cp1252 on Chinese text
    node = platform_env.which("node")
    if node:
        with tempfile.TemporaryDirectory(prefix="vh-enc-") as td:
            proj_cn = Path(td) / "中文片"
            proj_cn.mkdir()
            (proj_cn / "edit.json").write_text(json.dumps({
                "v": 1, "fps": 30, "size": [1280, 720],
                "sources": {"bg": {"color": "#111111"}},
                "tracks": [{"id": "V1", "entries": [{"id": "s1", "src": "bg", "dur": 1, "note": "中文备注"}]}],
            }, ensure_ascii=False), encoding="utf-8")
            script = (
                f'import {{ build }} from {json.dumps((ROOT / "tools" / "film" / "edit.mjs").as_uri())}; '
                f'const r = build({json.dumps(str(proj_cn))}, false); '
                'console.log(JSON.stringify({ ok: r.frames === 30 }));'
            )
            r_enc = _run_raw([node, "--input-type=module", "-e", script], env={"PYTHONIOENCODING": "cp1252"})
            assert r_enc.returncode == 0 and json.loads(r_enc.stdout)["ok"] is True, f"edit.mjs cp1252 fail: {r_enc.stderr}"

    # 9. Windows wrapper hardening: ERRORLEVEL shadowing, relative PATH hijack, broken py.cmd (103), &, (), ! on ovh.cmd & vh.cmd
    if sys.platform == "win32":
        with tempfile.TemporaryDirectory(prefix="vh-win (a&b) ") as td:
            decoy = Path(td)
            for name in ("python.cmd", "py.cmd", "python3.cmd"):
                (decoy / name).write_text("@echo off\necho HIJACKED\nexit /b 99\n", encoding="ascii")
            # Relative "." at front of PATH must be stripped before where.exe runs
            rel_path = ".;relative\\sub;" + os.environ.get("PATH", "")
            r_hj = _ovh(["version", "--json"], cwd=decoy, env={"PATH": rel_path, "ERRORLEVEL": "9"})
            assert r_hj.returncode == 0 and "HIJACKED" not in r_hj.stdout, f"CWD/relative-PATH/ERRORLEVEL fail: {r_hj.returncode} {r_hj.stdout} {r_hj.stderr}"
            r_v2 = _vh_win(["no-such-ovh-command", "--json"], cwd=decoy, env={"PATH": rel_path, "ERRORLEVEL": "0"})
            assert r_v2.returncode == 2 and json.loads(r_v2.stdout)["error"]["code"] == "usage", f"vh.cmd exit code failed: {r_v2.returncode} {r_v2.stdout}"
            # Both wrappers preserve !, &, (), literal %TEMP%, and trailing backslashes
            for fn_wrap, label in ((_ovh, "ovh.cmd"), (_vh_win, "vh.cmd")):
                r_meta = fn_wrap(["no-such!a&b(c)", "--json"], cwd=decoy, delayed_expansion=True)
                assert r_meta.returncode == 2 and "no-such!a&b(c)" in r_meta.stdout, f"{label} mangled metachars: {r_meta.returncode} {r_meta.stdout} {r_meta.stderr}"
                r_pct = fn_wrap(["no-such-%TEMP%", "--json"], cwd=decoy)
                assert r_pct.returncode == 2 and "no-such-%TEMP%" in json.loads(r_pct.stdout)["error"]["message"], f"{label} expanded %TEMP%: {r_pct.stdout}"
                r_bs = fn_wrap(["no-such a b\\", "--json"], cwd=decoy)
                assert r_bs.returncode == 2 and "no-such a b\\" in json.loads(r_bs.stdout)["error"]["message"], f"{label} mangled trailing \\: {r_bs.stdout}"
            # Broken py.cmd (exit 103) AND negative-exit python.cmd (exit -1) are skipped in favor of real shim in a ^/% path
            fake_bin = Path(td) / "fakebin"
            fake_bin.mkdir()
            (fake_bin / "py.cmd").write_text("@echo off\nexit /b 103\n", encoding="ascii")
            (fake_bin / "python.cmd").write_text("@echo off\nexit /b -1\n", encoding="ascii")
            real_bin = Path(td) / "real^%TEMP%bin"
            real_bin.mkdir()
            (real_bin / "python3.cmd").write_text(f'@echo off\n"{sys.executable}" %*\n', encoding="ascii")
            r_fb = _ovh(["version", "--json"], cwd=decoy, env={"PATH": f"{fake_bin};{real_bin}", "OVH_PYTHON": ""})
            assert r_fb.returncode == 0 and json.loads(r_fb.stdout)["version"] == 1, f"broken/negative py fallback failed: {r_fb.returncode} {r_fb.stdout} {r_fb.stderr}"

    # 10. POSIX: actual cli.main() forwards SIGTERM exactly ONCE, and kill_tree on SIGTERM-ignoring child never kills CLI itself
    if sys.platform != "win32":
        with tempfile.TemporaryDirectory(prefix="vh-sig-") as td:
            pid_file = Path(td) / "child.pid"
            cnt_file = Path(td) / "sigcount.txt"
            child_code = (
                "import os, signal, sys, time\n"
                "hits = 0\n"
                "def _h(s, _f):\n"
                "    global hits; hits += 1\n"
                "    open(sys.argv[2], 'w').write(str(hits))\n"
                "    time.sleep(0.2); sys.exit(0)\n"
                "signal.signal(signal.SIGTERM, _h)\n"
                "open(sys.argv[1], 'w').write(str(os.getpid()))\n"
                "time.sleep(30)\n"
            )
            parent_code = (
                "import sys; sys.path.insert(0, sys.argv[1]); import cli\n"
                "cli.DISPATCH['_test_sig'] = lambda a, _act: cli._run([sys.executable, '-c', a[0], a[1], a[2]]).returncode\n"
                "sys.exit(cli.main(['_test_sig', sys.argv[2], sys.argv[3], sys.argv[4]]))\n"
            )
            proc = subprocess.Popen([sys.executable, "-c", parent_code, str(ROOT / "tools"), child_code, str(pid_file), str(cnt_file)],
                                    stdin=subprocess.DEVNULL)
            cpid = None
            try:
                deadline = time.time() + 10
                while time.time() < deadline and not pid_file.is_file():
                    time.sleep(0.05)
                assert pid_file.is_file(), "child pid file not written"
                cpid = int(pid_file.read_text(encoding="utf-8").strip())
                proc.send_signal(signal.SIGTERM)
                proc.wait(timeout=10)
                deadline = time.time() + 5
                while time.time() < deadline and procutil.alive(cpid):
                    time.sleep(0.05)
                assert not procutil.alive(cpid), f"child pid {cpid} survived parent SIGTERM"
                assert cnt_file.read_text(encoding="utf-8").strip() == "1", f"expected 1 SIGTERM, got {cnt_file.read_text()!r}"
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=5)
                if cpid and procutil.alive(cpid):
                    procutil.send_signal(cpid, signal.SIGKILL)

            # Child ignoring SIGTERM: _stop_child escalates to kill_tree without killing the parent CLI process group
            ign_pid = Path(td) / "ign.pid"
            clean_flag = Path(td) / "cleaned.txt"
            ign_child = (
                "import os, signal, sys, time\n"
                "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                "open(sys.argv[1], 'w').write(str(os.getpid()))\n"
                "time.sleep(30)\n"
            )
            ign_parent = (
                "import sys; sys.path.insert(0, sys.argv[1]); import cli\n"
                "def _cmd(a, _act):\n"
                "    try:\n"
                "        return cli._run([sys.executable, '-c', a[0], a[1]]).returncode\n"
                "    finally:\n"
                "        open(a[2], 'w').write('CLEANED')\n"
                "cli.DISPATCH['_test_ign'] = _cmd\n"
                "sys.exit(cli.main(['_test_ign', sys.argv[2], sys.argv[3], sys.argv[4]]))\n"
            )
            p2 = subprocess.Popen([sys.executable, "-c", ign_parent, str(ROOT / "tools"), ign_child, str(ign_pid), str(clean_flag)],
                                  stdin=subprocess.DEVNULL)
            cpid2 = None
            try:
                deadline = time.time() + 10
                while time.time() < deadline and not ign_pid.is_file():
                    time.sleep(0.05)
                assert ign_pid.is_file(), "ign child pid file not written"
                cpid2 = int(ign_pid.read_text(encoding="utf-8").strip())
                p2.send_signal(signal.SIGTERM)
                p2.wait(timeout=15)
                assert not procutil.alive(cpid2), f"ignoring child {cpid2} survived kill_tree"
                assert clean_flag.is_file() and clean_flag.read_text(encoding="utf-8") == "CLEANED", "parent cleanup skipped (self-killed!)"
            finally:
                if p2.poll() is None:
                    p2.kill()
                    p2.wait(timeout=5)
                if cpid2 and procutil.alive(cpid2):
                    procutil.send_signal(cpid2, signal.SIGKILL)

            # Grandchild ignoring SIGTERM survives direct child's immediate exit: _stop_child must still clean up the group
            gc_pid_file = Path(td) / "gc.pid"
            gc_code = (
                "import os, signal, sys, time\n"
                "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                "open(sys.argv[1], 'w').write(str(os.getpid()))\n"
                "time.sleep(30)\n"
            )
            mid_code = (
                "import signal, subprocess, sys, time\n"
                "subprocess.Popen([sys.executable, '-c', sys.argv[1], sys.argv[2]], stdin=subprocess.DEVNULL)\n"
                "signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))\n"
                "time.sleep(30)\n"
            )
            gc_parent = (
                "import sys; sys.path.insert(0, sys.argv[1]); import cli\n"
                "cli.DISPATCH['_test_gc'] = lambda a, _act: cli._run([sys.executable, '-c', *a]).returncode\n"
                "sys.exit(cli.main(['_test_gc', *sys.argv[2:]]))\n"
            )
            p3 = subprocess.Popen([sys.executable, "-c", gc_parent, str(ROOT / "tools"), mid_code, gc_code, str(gc_pid_file)],
                                  stdin=subprocess.DEVNULL)
            gcpid = None
            try:
                deadline = time.time() + 10
                while time.time() < deadline and not gc_pid_file.is_file():
                    time.sleep(0.05)
                assert gc_pid_file.is_file(), "grandchild pid file not written"
                gcpid = int(gc_pid_file.read_text(encoding="utf-8").strip())
                p3.send_signal(signal.SIGTERM)
                p3.wait(timeout=15)
                assert not procutil.alive(gcpid), f"SIGTERM-ignoring grandchild {gcpid} survived _stop_child"
            finally:
                if p3.poll() is None:
                    p3.kill()
                    p3.wait(timeout=5)
                if gcpid and procutil.alive(gcpid):
                    procutil.send_signal(gcpid, signal.SIGKILL)

            # Detached atomic commit (start_new_session=True, like versions.mjs -> versions.py _commit) MUST NOT be killed
            # when _stop_child escalates SIGKILL on the parent's isolated child process group.
            det_done = Path(td) / "det_done.txt"
            det_ready = Path(td) / "det_ready.txt"
            det_code = (
                "import signal, sys, time\n"
                "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                "time.sleep(3.5)\n"
                "open(sys.argv[1], 'w').write('COMMITTED')\n"
            )
            det_mid = (
                "import signal, subprocess, sys, time\n"
                "signal.signal(signal.SIGTERM, signal.SIG_IGN)\n"
                "subprocess.Popen([sys.executable, '-c', sys.argv[1], sys.argv[2]], stdin=subprocess.DEVNULL, start_new_session=True)\n"
                "open(sys.argv[3], 'w').write('READY')\n"
                "time.sleep(30)\n"
            )
            p4 = subprocess.Popen([sys.executable, "-c", gc_parent, str(ROOT / "tools"), det_mid, det_code, str(det_done), str(det_ready)],
                                  stdin=subprocess.DEVNULL)
            try:
                deadline = time.time() + 10
                while time.time() < deadline and not det_ready.is_file():
                    time.sleep(0.05)
                assert det_ready.is_file(), "detached-commit helper not ready"
                p4.send_signal(signal.SIGTERM)
                p4.wait(timeout=15)
                deadline = time.time() + 6
                while time.time() < deadline and not det_done.is_file():
                    time.sleep(0.05)
                assert det_done.is_file() and det_done.read_text(encoding="utf-8") == "COMMITTED", "detached commit was killed across session boundary"
            finally:
                if p4.poll() is None:
                    p4.kill()
                    p4.wait(timeout=5)


def main():
    if hasattr(sys.stdout, "reconfigure"):
        with contextlib.suppress(OSError, ValueError):
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-e2e", action="store_true", help="also run the native film pipeline through render, mux and check")
    args = ap.parse_args()

    # 1. Exact 1:1 dispatch table parity with tools/commands.json + wrapper files
    commands = json.loads((ROOT / "tools" / "commands.json").read_text(encoding="utf-8"))
    table = {c["name"] for c in commands["commands"]}
    disp = set(cli.DISPATCH)
    assert disp == table, f"tools/cli.py DISPATCH drift: extra={sorted(disp - table)}, missing={sorted(table - disp)}"
    for rel in ("bin/ovh", "bin/ovh.cmd", "bin/vh.cmd"):
        assert (ROOT / rel).is_file(), f"missing wrapper {rel}"
    if sys.platform != "win32":
        assert os.access(ROOT / "bin" / "ovh", os.X_OK), "bin/ovh is not executable"

    # 2. Core CLI commands via native wrapper
    r = _ovh(["version", "--json"])
    assert r.returncode == 0, f"ovh version failed: {r.stderr}"
    ver = json.loads(r.stdout)
    assert ver["version"] == 1 and ver["interface"] == commands["interface"], ver

    if sys.platform == "win32":
        rv = _vh_win(["version", "--json"])
        assert rv.returncode == 0 and json.loads(rv.stdout) == ver, f"vh.cmd mismatch: {rv.stdout} {rv.stderr}"

    r = _ovh(["commands", "--brief"])
    assert r.returncode == 0 and len(r.stdout.strip().splitlines()) >= len(table), r.stderr

    r = _ovh(["types"])
    assert r.returncode == 0 and "02-knowledge-short.md" in r.stdout and "12-product-tutorial.md" in r.stdout, r.stderr

    r_eff = _ovh(["effort", "quick"])
    assert r_eff.returncode == 0 and "任何档位都不降的底线" in r_eff.stdout, r_eff.stderr
    assert readpath.effort("quick") == r_eff.stdout, "readpath.effort() diverged from ovh effort"
    if sys.platform != "win32":
        r_vh = _run_raw([os.environ.get("VH_BASH", "bash"), str(ROOT / "bin" / "vh"), "effort", "quick"])
        assert r_vh.returncode == 0 and r_vh.stdout == r_eff.stdout, "ovh effort quick diverged from bin/vh"

    r_unk = _ovh(["no-such-ovh-command", "--json"])
    assert r_unk.returncode == 2, f"unknown cmd exit {r_unk.returncode}"
    assert json.loads(r_unk.stdout)["error"]["code"] == "usage"

    r_tts = _ovh(["tts", "--default-provider"])
    want_tts = "qwen" if (sys.platform == "darwin" and platform.machine().lower() in ("arm64", "aarch64")) else "edge"
    assert r_tts.returncode == 0 and r_tts.stdout.strip() == want_tts, f"got {r_tts.stdout!r}, want {want_tts!r}"

    r_doc = _ovh(["doctor", "--json"])
    assert r_doc.returncode == 0, f"ovh doctor --json failed: {r_doc.stderr}"
    doc = json.loads(r_doc.stdout)
    mods = {m["name"]: m for m in doc["modules"]}
    assert doc["version"] == 1 and mods["python3"]["state"] == "ok" and mods["node"]["state"] == "ok", mods
    if sys.platform == "win32":
        for m in doc["modules"]:
            hint = m.get("install") or ""
            assert "sudo apt" not in hint and "| sh" not in hint, f"Linux install hint leaked on Windows: {m['name']}: {hint}"

    r_sync = _ovh(["sync-agents", "--check"])
    assert r_sync.returncode == 0, f"ovh sync-agents --check failed: {r_sync.stdout} {r_sync.stderr}"

    # 3. Regression suite
    _check_regressions()
    _check_swatch_stage()
    _check_mux_record()
    installer_tested = _check_windows_installer()

    # 4. Project scaffolding (new --engine page + new short --no-install + style apply)
    with tempfile.TemporaryDirectory(prefix="vh-cli ") as td:
        r_new = _ovh(["new", "short", "cli-smoke", "--engine", "page", "--aspect", "16:9", "--effort", "quick", "--dir", td, "--json"])
        assert r_new.returncode == 0, f"ovh new --engine page failed: {r_new.stdout}\n{r_new.stderr}"
        rec = json.loads(r_new.stdout)
        proj = Path(rec["project"])
        assert proj.is_dir() and (proj / "BRIEF.md").is_file() and (proj / "film.html").is_file()
        assert (proj / ".ovh" / "project.json").is_file()
        act_lines = (proj / ".ovh" / "activity.jsonl").read_text(encoding="utf-8").splitlines()
        assert len(act_lines) >= 2 and json.loads(act_lines[0])["event"] == "start" and json.loads(act_lines[-1])["event"] == "end"

        r_short = _ovh(["new", "short", "cli-short", "--no-install", "--dir", td, "--json"])
        assert r_short.returncode == 0, f"ovh new short --no-install failed: {r_short.stderr}"
        srec = json.loads(r_short.stdout)
        assert srec["scaffold"]["skipped"] is True and srec["frame"] == "1080x1920"

        r_sty = _ovh(["style", "apply", "swiss-grid-type", str(proj)])
        assert r_sty.returncode == 0 and (proj / "style-refs" / "swiss-grid-type" / "STYLE.md").is_file(), r_sty.stderr

        # 5. Optional full end-to-end film pipeline (zero Bash/WSL!)
        if args.with_e2e:
            (proj / "film.html").write_text(E2E_HTML, encoding="utf-8")
            brief = (proj / "BRIEF.md").read_text(encoding="utf-8")
            brief = re.sub(r"(?m)^- Output:.*$", "- Output: 1280x720, 30 fps, 2 s", brief)
            (proj / "BRIEF.md").write_text(brief, encoding="utf-8")

            fdir = Path(td) / "frames"
            r_fr = _ovh(["frames", str(proj), "--at", "0,1", "--out", str(fdir)], timeout=180)
            assert r_fr.returncode == 0, f"ovh frames failed:\n{r_fr.stdout}\n{r_fr.stderr}"
            pngs = sorted(fdir.glob("*.png"))
            assert len(pngs) == 2, f"expected 2 PNGs, got {pngs}"
            for png in pngs:
                data = png.read_bytes()
                assert data[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(">II", data[16:24]) == (1280, 720)

            out_mp4 = proj / "out" / "draft.mp4"
            r_ren = _ovh(["render", str(proj), "--out", str(out_mp4), "--workers", "2"], timeout=240)
            assert r_ren.returncode == 0, f"ovh render failed:\n{r_ren.stdout}\n{r_ren.stderr}"
            assert out_mp4.is_file() and (proj / "out" / "draft.mp4.render.json").is_file()
            sidecar = json.loads((proj / "out" / "draft.mp4.render.json").read_text(encoding="utf-8"))
            assert "\\" not in sidecar["page"], f"backslash leaked into render sidecar: {sidecar['page']!r}"
            assert sidecar["frames"] == 60 and sidecar["pixels"] == [1280, 720]

            r_ck = _ovh(["check", str(out_mp4), "--json"], timeout=180)
            assert r_ck.returncode == 0, f"ovh check failed (rc={r_ck.returncode}):\n{r_ck.stdout}\n{r_ck.stderr}"
            ck = json.loads(r_ck.stdout)
            assert ck["verdict"] == "pass", f"ovh check verdict not pass: {ck}"

            r_st = _ovh(["status", str(proj), "--json"])
            assert r_st.returncode == 0, f"ovh status failed: {r_st.stderr}"
            st = json.loads(r_st.stdout)
            assert st["check"]["verdict"] == "pass", st

            r_ver = _ovh(["versions", str(proj), "--json"])
            assert r_ver.returncode == 0 and len(json.loads(r_ver.stdout)["versions"]) == 1, r_ver.stdout
            _check_audio_film(proj)

    # Activity-logging and subcommand-stripping parity with bin/vh
    assert cli._should_log("versions", ["keep", "add", "p", "v1"]) is True
    assert cli._should_log("versions", ["keep", "end", "p", "k1"]) is True
    assert cli._should_log("versions", ["keep", "list", "p"]) is False
    assert cli._should_log("sfx", ["search", "click"]) is False
    assert cli._should_log("sfx", ["pin", "audio/events.json"]) is True
    assert cli._should_log("components", ["list"]) is False
    assert cli._should_log("components", ["add", "p", "spring"]) is True
    assert cli._should_log("footage", ["search", "sky"]) is False
    assert cli._should_log("footage", ["get", "p", "id"]) is True
    assert cli._should_log("image", ["prices"]) is False
    assert cli._should_log("image", ["gen", "p", "cat"]) is True
    assert cli._should_log("model3d", ["check", "p"]) is False
    assert "versions:audit" in cli.SUBCMD_SKIP and "sfx:pin" in cli.SUBCMD_SKIP

    extra = " + native E2E (new -> frames -> render -> check -> status -> mux -> check)" if args.with_e2e else ""
    installer = ", PowerShell installer" if installer_tested else ""
    print(f"{len(table)} commands matched; CLI wrappers, regressions, doctor, new, style apply, default TTS ({want_tts}), "
          f"swatch stage and mux paths{installer} passed{extra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
