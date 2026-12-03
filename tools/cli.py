"""Cross-platform OpenVideoHarness CLI (`bin/ovh`, `bin/ovh.cmd`, `bin/vh.cmd`). Stdlib only.

Dispatches every command listed in tools/commands.json across macOS, Linux and Windows without requiring Bash,
WSL or Git Bash. Injects machine download-mirror settings (tools/settings.py), records project runs to
<project>/.ovh/activity.jsonl (matching tools/activity.py), sets UTF-8 I/O and OVH_PYTHON for child tools,
and runs browser/film/check/new/doctor workflows directly on native Windows as well as POSIX.
"""
import contextlib
import datetime
import json
import math
import os
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from pathlib import Path

import activity
import jsonerr
import platform_env
import procutil
import settings as S

ROOT = Path(__file__).resolve().parent.parent
HYPERFRAMES_VERSION = os.environ.get("HYPERFRAMES_VERSION") or "0.8.202"
PUPPETEER_BROWSERS = "3.2.3"

TYPES = (
    ("math", "01-math-science-explainer", "数学/科学原理讲解（Manim）"),
    ("short", "02-knowledge-short", "知识科普短视频，含竖屏（HyperFrames）"),
    ("promo", "03-product-promo", "产品宣传/发布片（HyperFrames）"),
    ("mv", "04-lyric-music-video", "歌词视频/MV（ClaudeAnimationBase 或 HyperFrames）"),
    ("data", "05-data-story", "数据叙事/动画图表（HyperFrames + SVG）"),
    ("paper", "06-paper-explainer", "论文讲解/会议视频（Manim + HyperFrames）"),
    ("handdrawn", "07-hand-drawn", "手绘/水彩/白板/剪纸/角色短片（ClaudeAnimationBase）"),
    ("meme", "08-brutalist-meme", "网络梗/野兽派快剪（HyperFrames）"),
    ("edit", "09-editing-talking-head", "真人素材剪辑/口播，用户自己的素材（实验中；HyperFrames）"),
    ("long", "10-long-explainer", "长讲解，10 分钟以上的横屏（canvas-film）"),
    ("recap", "11-photo-recap", "照片回顾，用户自己的照片和片段：婚礼、旅行、一年回顾（实验中；canvas-film + 剪辑表）"),
    ("tutorial", "12-product-tutorial", "产品使用教程，操作用代码重做、不录屏，一步一镜（canvas-film + ui-stage 组件）"),
)

# Commands whose own parser prints fuller -h / --help output (matches bin/vh).
OWN_HELP_CMDS = frozenset({
    "captions", "readcheck", "review", "storyboard", "rhythm", "edit", "cover-preview", "voices",
    "mix", "recipes", "sfx", "qa", "assets", "cast", "know", "artifacts", "looks", "breakdown",
    "concept", "components", "hf", "footage", "image", "model3d", "hdri", "bgm", "sound", "scout",
    "ref", "web", "projects", "cancel", "peaks", "history",
})

# Commands that append their own script -h after cmd_usage.
COMBO_HELP_CMDS = {
    "tts": "tools/audio/tts.py",
    "pace": "tools/audio/pace.py",
    "words": "tools/words.py",
    "doctor": "tools/doctor.py",
    "settings": "tools/settings.py",
}

# Options taking no value across page-contract / film tools (matches bin/vh's arg_dir).
VALUELESS_OPTS = frozenset({
    "-h", "--help", "--soft-gl", "--real-clock", "--png", "--alpha", "--fresh", "--force",
    "--save", "--export", "--strict", "--in-place", "--keep", "--snapshot", "--estimate",
    "--no-estimate", "--full", "--json", "--covers", "--no-title", "--chapters",
})

# Subcommand words that are not project folders or names (matches bin/vh's act_project).
SUBCMD_SKIP = frozenset({
    "history:save", "history:restore", "assets:add", "assets:remove", "assets:credits",
    "versions:compare", "versions:use", "footage:get", "footage:sync", "footage:frames",
    "image:gen", "image:cutout", "bgm:pick", "sound:add", "sfx:lib", "sfx:place", "sfx:audition",
    "sfx:pick", "scout:topic", "scout:channel", "scout:post", "scout:hot", "scout:add", "ref:add",
    "web:fetch", "web:shot", "concept:board", "looks:add", "cast:add", "cast:frames", "hf:add",
    "components:add", "style:apply", "style:check", "style:compare", "style:gallery",
    "style:register", "style:readme", "style:list",
})

PROJECT_NAME_CMDS = frozenset({
    "review", "gate", "storyboard", "rhythm", "clean", "style", "versions", "proxy", "thumbs",
    "peaks", "assets", "footage", "image", "sfx", "bgm", "ref", "scout", "web", "concept",
    "looks", "check", "cancel", "history",
})

AGENT_NAMES = frozenset({
    "claude", "codex", "dsh", "opencode", "gemini", "aider", "cursor-agent", "goose", "amp", "qwen",
})

OK = "\033[32m✓\033[0m"
NO = "\033[31m✗\033[0m"
WA = "\033[33m!\033[0m"


def _configure_stdio():
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            with contextlib.suppress(OSError, ValueError):
                s.reconfigure(encoding="utf-8", errors="replace")


def _child_env(extra=None):
    env = dict(os.environ)
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    env["OVH_PYTHON"] = sys.executable
    if not env.get("OVH_FFMPEG"):
        ff = platform_env.which("ffmpeg", env=env)
        if ff:
            env["OVH_FFMPEG"] = ff
    if not env.get("OVH_FFPROBE"):
        fp = platform_env.which("ffprobe", env=env)
        if fp:
            env["OVH_FFPROBE"] = fp
    if extra:
        for k, v in extra.items():
            if v is None:
                env.pop(k, None)
            else:
                env[k] = str(v)
    return env


def _apply_settings_env():
    """Apply tools/settings.py mirror environment changes once per CLI invocation."""
    try:
        sp = S.path()
        if os.environ.get("OVH_MIRROR") or (sp.is_file() and '"mirror"' in sp.read_text(encoding="utf-8", errors="replace")):
            S.follow(S.mirror(), os.environ)
    except OSError:
        pass


def _is_darwin_arm64():
    return sys.platform == "darwin" and platform.machine().lower() in ("arm64", "aarch64")


def _old_mac():
    if sys.platform != "darwin":
        return False
    try:
        return int(platform.release().split(".")[0]) < 22
    except (ValueError, IndexError):
        return False


def _rel(p):
    s = str(p)
    try:
        rp = Path(s).resolve()
        rr = ROOT.resolve()
        if rp == rr or rr in rp.parents:
            return rp.relative_to(rr).as_posix()
    except OSError:
        pass
    try:
        hp = Path.home().resolve()
        rp = Path(s).resolve()
        if hp in rp.parents:
            return "~/" + rp.relative_to(hp).as_posix()
    except OSError:
        pass
    return s


def _projects_base(given=""):
    raw = given or os.environ.get("OVH_PROJECTS") or str(ROOT / "projects")
    return Path(os.path.expanduser(raw))


def _safe_expand(path_like):
    try:
        return Path(path_like).expanduser()
    except RuntimeError:
        return None


def _project_dir(arg):
    """Resolve a project directory by path or by name under $OVH_PROJECTS / projects/."""
    p = _safe_expand(arg)
    if p is not None and p.is_dir():
        return p.resolve(), None
    base = _projects_base()
    cand = base / arg
    if cand.is_dir():
        return cand.resolve(), None
    matches = sorted(m for m in base.glob(f"*-{arg}") if m.is_dir()) if base.is_dir() else []
    if len(matches) == 1:
        return matches[0].resolve(), None
    if not matches:
        return None, f"no such project: {arg} (a folder, or a name under {_rel(base)})"
    return None, f"{arg}: several projects match: {' '.join(m.name for m in matches)}"


def _project_of(path_like):
    """Nearest ancestor containing BRIEF.md, or None."""
    p = _safe_expand(path_like)
    if p is None:
        return None
    d = p if p.is_dir() else p.parent
    try:
        d = d.resolve()
    except OSError:
        return None
    while True:
        if (d / "BRIEF.md").is_file():
            return d
        if d.parent == d:
            return None
        d = d.parent


def _type_key(word):
    w = word
    if w.startswith("video-types/"):
        w = w[len("video-types/"):]
    if w.endswith(".md"):
        w = w[:-3]
    for k, doc, _ in TYPES:
        num, _, stem = doc.partition("-")
        if w in (k, doc, num, stem):
            return k
    return None


def _type_doc(key):
    for k, doc, _ in TYPES:
        if k == key:
            return doc
    return None


def _arg_dir(argv):
    """Folder of the first positional target argument (matches bin/vh's arg_dir)."""
    skip = False
    for a in argv:
        if skip:
            skip = False
            continue
        if a in VALUELESS_OPTS or (a.startswith("--") and "=" in a):
            continue
        if a.startswith("-"):
            skip = True
            continue
        p = Path(a)
        if p.is_dir():
            return str(p)
        if "/" in a or "\\" in a:
            return str(p.parent)
        return "."
    return "."


# ── Cross-platform activity logging ──────────────────────────────────────────

def _should_log(cmd, args):
    a1 = args[0] if args else ""
    if cmd in ("", "help", "-h", "--help", "doctor", "setup", "types", "effort", "projects",
               "activity", "know", "status", "commands", "artifacts", "words", "install-skill",
               "sync-agents", "settings", "studio", "version", "new"):
        return False
    if cmd == "style":
        return a1 not in ("", "list", "readme", "check")
    if cmd == "versions":
        return a1 in ("compare", "use")
    if cmd == "recipes":
        return a1 == "sample"
    if cmd == "hdri":
        return a1 == "get"
    if cmd == "concept":
        return a1 == "board"
    if cmd == "edit":
        return a1 in ("init", "build")
    if cmd == "timeline":
        return "--resolved" not in args
    if cmd == "review":
        return not any(x in ("--body", "--stage", "--words") or x.startswith("--stage=") for x in args)
    if cmd == "history":
        return a1 in ("save", "restore")
    if cmd == "assets":
        return a1 in ("add", "remove", "credits")
    if cmd == "cast":
        return a1 in ("add", "frames")
    if cmd in ("scout", "ref"):
        return a1 != "list"
    if cmd == "web":
        return a1 in ("fetch", "shot")
    if cmd == "hf":
        return a1 == "add"
    if cmd == "looks":
        return a1 == "add"
    return True


def _act_project(cmd, args):
    rest = list(args)
    if rest and f"{cmd}:{rest[0]}" in SUBCMD_SKIP:
        rest = rest[1:]
    for a in rest:
        val = a
        if re.match(r"^(?:-|[A-Za-z_])[A-Za-z0-9_.-]*=", val):
            val = val.split("=", 1)[1]
        elif val.startswith("-"):
            continue
        if not val:
            continue
        p = _safe_expand(val)
        if p is None:
            continue
        if p.is_dir():
            cand = p
        elif p.exists():
            cand = p.parent
        elif ("/" in val or "\\" in val) and p.parent.is_dir():
            cand = p.parent
        else:
            continue
        proj = _project_of(cand)
        if proj is not None:
            return proj
    if cmd not in PROJECT_NAME_CMDS:
        return None
    base = _projects_base()
    for a in rest:
        if not a or a.startswith("-") or "/" in a or "\\" in a:
            continue
        cand = base / a
        if (cand / "BRIEF.md").is_file():
            return cand.resolve()
        matches = [m for m in base.glob(f"*-{a}") if (m / "BRIEF.md").is_file()] if base.is_dir() else []
        if len(matches) == 1:
            return matches[0].resolve()
    return None


def _scrub_args(args, pname):
    out = []
    hide = False
    total = 0
    for a in args:
        if hide and not (len(a) >= 2 and a.startswith("-")):
            hide = False
            shown = a if os.path.exists(a) else "…"
        else:
            hide = False
            if a.startswith("--") and "=" in a:
                k, v = a.split("=", 1)
                shown = f"{k}=…" if re.search(r"key|token|secret|pass|auth|cred|cookie|header|bearer", k, re.I) else f"{k}={activity.scrub(v)}"
            elif a.startswith("--") and re.search(r"key|token|secret|pass|auth|cred|cookie|header|bearer", a, re.I):
                shown = a
                hide = True
            elif len(a) == 2 and a[0] == "-" and a[1].isalpha() and a != "-h":
                shown = a
                hide = True
            elif a == pname or pname.endswith("-" + a) or os.path.exists(a):
                shown = a
            else:
                shown = activity.scrub(a)
        shown = activity._text(shown)
        if len(shown) > 120 and not (len(shown) <= 400 and os.path.exists(a)):
            shown = shown[:120] + "…"
        total += len(shown.encode("utf-8", "replace")) + 3
        if len(out) >= 24 or total > 480:
            out.append("…")
            break
        out.append(shown)
    return out


class ActivityRun:
    """Manages start/end lines in <project>/.ovh/activity.jsonl and OVH_ACTIVITY_* env vars."""

    def __init__(self):
        self.log = None
        self.run_id = None
        self.t0 = None
        self.cmd = ""
        self.summary = ""
        self.ended = False

    def begin(self, proj, cmd, args, *, t0=None):
        try:
            proj = Path(proj).resolve()
            ovh_dir = proj / ".ovh"
            ovh_dir.mkdir(exist_ok=True)
            now = round(t0 if t0 is not None else time.time(), 3)
            self.t0 = now
            self.cmd = activity._text(cmd)
            self.run_id = f"{int(now)}-{os.getpid()}"
            self.log = ovh_dir / "activity.jsonl"
            cwd = activity._text(os.getcwd())
            if len(cwd) > 120:
                cwd = "…" + cwd[-120:]
            proj_txt = activity._text(str(proj))
            rec = {
                "v": 1,
                "event": "start",
                "run": self.run_id,
                "t": now,
                "cmd": self.cmd,
                "args": _scrub_args(args, proj.name),
                "cwd": cwd,
                "pid": os.getpid(),
                "project": proj_txt,
            }
            parent = os.environ.get("OVH_ACTIVITY_RUN")
            if parent and re.fullmatch(r"[0-9.-]+", parent):
                rec["parent"] = parent
            elif os.environ.get("OVH_ACTIVITY_AGENT", "1") != "0":
                apid = procutil.find_ancestor(os.getpid(), lambda n: n in AGENT_NAMES)
                if apid:
                    ast = procutil.start_time(apid)
                    if ast is not None:
                        ag = {"pid": apid, "start": int(ast)}
                        if os.environ.get("OVH_STUDIO_AGENT") == "1":
                            ag["studio"] = True
                        rec["agent"] = ag
                        self._write_agent_work(apid, int(ast), proj_txt, now)
            if not self._append(rec):
                self.log = None
                self.run_id = None
                return
            os.environ["OVH_ACTIVITY_LOG"] = str(self.log)
            os.environ["OVH_ACTIVITY_RUN"] = self.run_id
            os.environ["OVH_ACTIVITY_PID"] = str(os.getpid())
            os.environ["OVH_ACTIVITY_T0"] = f"{now:.3f}"
            os.environ["OVH_ACTIVITY_CMD"] = self.cmd
        except (OSError, UnicodeError):
            self.log = None
            self.run_id = None

    def _write_agent_work(self, apid, astart, proj_str, now):
        try:
            w = platform_env.cache_dir("ovh") / "agent-work"
            w.mkdir(parents=True, exist_ok=True)
            tmp = w / f"{apid}.json.{os.getpid()}"
            tmp.write_text(json.dumps({"start": astart, "project": activity._text(proj_str), "t": now}, ensure_ascii=False) + "\n", encoding="utf-8")
            os.replace(tmp, w / f"{apid}.json")
        except (OSError, UnicodeError):
            pass

    def _append(self, rec):
        if not self.log:
            return False
        limit = getattr(activity, "MAX_LINE", 3800)
        try:
            line = json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n"
            if len(line.encode("utf-8")) > limit:
                rec = dict(rec)
                rec.pop("agent", None)
                line = json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n"
            if len(line.encode("utf-8")) > limit:
                rec = dict(rec)
                rec["args"] = ["…"]
                line = json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n"
            if len(line.encode("utf-8")) > limit:
                rec = dict(rec)
                rec.pop("project", None)
                line = json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n"
            if len(line.encode("utf-8")) <= limit:
                with open(self.log, "a", encoding="utf-8") as fh:
                    fh.write(line)
                return True
            return False
        except (OSError, UnicodeError):
            return False

    def end(self, rc):
        if self.ended or not self.run_id or not self.log:
            return
        self.ended = True
        try:
            now = round(time.time(), 3)
            dur = max(0.0, round(now - (self.t0 or now), 3))
            cancelled = False
            mark = self.log.parent / "cancel" / self.run_id
            if rc != 0 and mark.exists():
                cancelled = True
                try:
                    said = mark.read_text(encoding="utf-8").strip()
                except OSError:
                    said = ""
                if rc not in (130, 143):
                    rc = 143 if said == "143" else 130
            rec = {"v": 1, "event": "end", "run": self.run_id, "t": now, "cmd": self.cmd, "exit": rc, "duration": dur}
            if self.summary:
                rec["summary"] = activity._text(self.summary)[:200]
            if cancelled:
                rec["cancelled"] = True
            self._append(rec)
        except (OSError, UnicodeError):
            pass


# ── Browser & HyperFrames discovery ──────────────────────────────────────────

def _shell_folder(cache_dir, want=""):
    d = Path(cache_dir)
    if not d.is_dir():
        return None
    cap = 150 if _old_mac() else 0
    cands = []
    for entry in d.iterdir():
        if not entry.is_dir():
            continue
        name = entry.name
        ver = name.split("-", 1)[1] if "-" in name else name
        if want and ver != want:
            continue
        nums = tuple(int(x) for x in re.findall(r"\d+", ver))
        if not nums or (cap and nums[0] > cap):
            continue
        cands.append((nums, entry))
    for _, entry in sorted(cands, key=lambda x: x[0], reverse=True):
        for exe_name in ("chrome-headless-shell.exe", "chrome-headless-shell"):
            for hit in entry.rglob(exe_name):
                if hit.is_file():
                    return entry
    return None


def _hf_mods(start_dir):
    if not start_dir:
        return None
    try:
        d = Path(start_dir).resolve()
    except OSError:
        return None
    while True:
        if (d / "node_modules" / "hyperframes").is_dir():
            return d
        if d.parent == d:
            return None
        d = d.parent


def _hf_pin(start_dir):
    mod = _hf_mods(start_dir)
    if not mod:
        return None
    dist = mod / "node_modules" / "hyperframes" / "dist"
    if not dist.is_dir():
        return None
    key = "MACOS_12_CHROME_VERSION" if _old_mac() else "CHROME_VERSION"
    pat = re.compile(rf'var {key} = "([0-9][0-9.]*)"')
    files = []
    first = dist / "renderSetupWorker.js"
    if first.is_file():
        files.append(first)
    files.extend(p for p in sorted(dist.glob("*.js")) if p != first)
    for f in files:
        try:
            m = pat.search(f.read_text(encoding="utf-8", errors="replace"))
            if m:
                return m.group(1)
        except OSError:
            continue
    return None


def _hf_chrome(start_dir=""):
    p = os.environ.get("HYPERFRAMES_BROWSER_PATH") or os.environ.get("PRODUCER_HEADLESS_SHELL_PATH")
    if p and os.path.isfile(p) and (sys.platform == "win32" or os.access(p, os.X_OK)):
        return p
    pin = _hf_pin(start_dir) or ""
    folder = _shell_folder(Path.home() / ".cache" / "hyperframes" / "chrome" / "chrome-headless-shell", pin)
    return str(folder) if folder else None


def _hf_shell(start_dir=""):
    p = _hf_chrome(start_dir) or _shell_folder(Path.home() / ".cache" / "puppeteer" / "chrome-headless-shell")
    if not p:
        return None
    pp = Path(p)
    if pp.is_file():
        return str(pp)
    for exe_name in ("chrome-headless-shell.exe", "chrome-headless-shell"):
        for hit in pp.rglob(exe_name):
            if hit.is_file():
                return str(hit)
    return None


def _chrome_hint(target_dir=""):
    if os.environ.get("OVH_MIRROR") == "cn":
        return f"bin/vh settings chrome {target_dir or '<project>'} (from the mirror)"
    return "npx hyperframes browser ensure (in a HyperFrames project)"


def _hf_chrome_mirror(start_dir="."):
    if os.environ.get("OVH_MIRROR") != "cn":
        return True
    m = _hf_mods(start_dir) or _hf_mods(ROOT / "styles" / "_swatch")
    if not m:
        return True
    pin = _hf_pin(m)
    if not pin:
        return True
    if _shell_folder(Path.home() / ".cache" / "hyperframes" / "chrome" / "chrome-headless-shell", pin):
        return True
    base = ""
    try:
        for line in (ROOT / "tools" / "mirrors.txt").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[0] == "chrome":
                base = parts[3]
                break
    except OSError:
        pass
    if not base:
        return False
    local_bin = m / "node_modules" / ".bin" / ("browsers.cmd" if sys.platform == "win32" else "browsers")
    if local_bin.is_file():
        cmd = [str(local_bin)]
    else:
        npx = platform_env.which("npx")
        if not npx:
            return False
        cmd = [npx, "--yes", f"@puppeteer/browsers@{PUPPETEER_BROWSERS}"]
    print(f"→ HyperFrames' Chrome {pin} from the mirror ({base}, about 93 MB), into ~/.cache/hyperframes/chrome, where its first render looks", file=sys.stderr)
    dest = str(Path.home() / ".cache" / "hyperframes" / "chrome")
    r = subprocess.run(cmd + ["install", f"chrome-headless-shell@{pin}", "--path", dest, "--base-url", base],
                       cwd=str(m), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=_child_env())
    if r.returncode != 0:
        print(f"{WA} HyperFrames' Chrome did not come from the mirror; the first render tries its own download (bin/vh settings chrome tries again)", file=sys.stderr)
        return False
    return True


def _film_browser(cmd_name, target_dir=""):
    b = os.environ.get("CHROME_PATH") or ""
    if b and os.path.isfile(b) and (sys.platform == "win32" or os.access(b, os.X_OK)):
        return b, None
    b = _hf_shell(target_dir)
    if not b and os.environ.get("OVH_MIRROR") == "cn":
        _hf_chrome_mirror(target_dir or ".")
        b = _hf_shell(target_dir)
    if not b:
        b = platform_env.find_chrome()
    if b:
        return b, None
    return None, f"{NO} bin/vh {cmd_name} needs a headless Chrome: {_chrome_hint(target_dir)}, install Chrome or Chromium, or set CHROME_PATH"


# ── Subprocess execution helpers ─────────────────────────────────────────────

class _SignalExit(BaseException):
    """Raised by the SIGTERM/SIGHUP/SIGBREAK handler so active children and cleanup blocks unwind cleanly."""

    def __init__(self, signum):
        super().__init__(signum)
        self.signum = signum


class _CancelMarkExit(BaseException):
    """Raised on Windows when bin/vh cancel places .ovh/cancel/<run> for this run (cross-console cancel channel)."""


def _cancel_mark_path():
    log = os.environ.get("OVH_ACTIVITY_LOG")
    run = os.environ.get("OVH_ACTIVITY_RUN")
    if not log or not run:
        return None
    return Path(log).parent / "cancel" / run


def _spawn_kwargs():
    """Put children in their own process group on non-TTY POSIX (for safe tree kill) and on Windows (for CTRL_BREAK_EVENT)."""
    if sys.platform == "win32":
        return {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
    try:
        interactive = sys.stdin.isatty()
    except Exception:
        interactive = False
    return {} if interactive else {"start_new_session": True}


def _wait_bounded(proc, timeout):
    """Wait up to timeout seconds for proc, slicing on Windows so Ctrl-C / SIGBREAK stay responsive."""
    if sys.platform != "win32":
        proc.wait(timeout=timeout)
        return
    deadline = time.time() + timeout
    while True:
        rem = deadline - time.time()
        if rem <= 0:
            raise subprocess.TimeoutExpired(proc.args, timeout)
        try:
            proc.wait(timeout=min(0.25, rem))
            return
        except subprocess.TimeoutExpired:
            pass


def _wait_group_gone(proc, child_pgid, pre_kids, timeout):
    """Wait up to timeout seconds for proc AND its process group / confirmed descendants to exit."""
    deadline = time.time() + timeout
    while True:
        proc_done = proc.poll() is not None
        if proc_done:
            if child_pgid:
                if not procutil.pgrp_alive(child_pgid):
                    return True
            else:
                if not any(procutil.alive(k) for k, _ in (pre_kids or ())):
                    return True
        rem = deadline - time.time()
        if rem <= 0:
            return False
        if not proc_done:
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(timeout=min(0.1 if sys.platform != "win32" else 0.25, rem))
        else:
            time.sleep(min(0.05, rem))


def _stop_child(proc, sig, wait_s=3, *, child_pgid=None, pre_kids=None):
    if sys.platform == "win32":
        if proc.poll() is None:
            # Child runs in its own CREATE_NEW_PROCESS_GROUP inside our console: deliver CTRL_BREAK_EVENT, wait, then kill_tree.
            procutil.signal_tree(proc, getattr(signal, "CTRL_BREAK_EVENT", sig))
            try:
                _wait_bounded(proc, wait_s)
            except subprocess.TimeoutExpired:
                procutil.kill_tree(proc)
                with contextlib.suppress(subprocess.TimeoutExpired):
                    _wait_bounded(proc, 5)
        for k, k_start in (pre_kids or ()):
            procutil.send_signal(k, signal.SIGTERM, expected_start=k_start)
        return
    # On interactive POSIX TTY (shared foreground pgrp), foreground Ctrl-C already delivered SIGINT to the child: do not double-send it.
    send_first = not (sig == signal.SIGINT and child_pgid is None)
    if send_first:
        if child_pgid:
            procutil.signal_pgrp(child_pgid, sig)
        elif proc.poll() is None:
            procutil.signal_tree(proc, sig)
    if _wait_group_gone(proc, child_pgid, pre_kids, wait_s):
        return
    if sig == signal.SIGINT:
        if child_pgid:
            procutil.signal_pgrp(child_pgid, signal.SIGTERM)
        elif proc.poll() is None:
            procutil.signal_tree(proc, signal.SIGTERM)
        if _wait_group_gone(proc, child_pgid, pre_kids, 3):
            return
    if child_pgid:
        # Process ran in its own session/group: kill only that group (plus direct child if needed), never crossing
        # session boundaries into intentionally detached atomic commits (e.g. tools/film/versions.mjs -> versions.py _commit).
        procutil.signal_pgrp(child_pgid, signal.SIGKILL)
        if proc.poll() is None:
            procutil.send_signal(proc.pid, signal.SIGKILL)
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.wait(timeout=3)
        return
    if proc.poll() is None:
        procutil.kill_tree(proc)
        with contextlib.suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=3)
    for k, k_start in (pre_kids or ()):
        procutil.send_signal(k, signal.SIGKILL, expected_start=k_start)


def _wait_proc(proc, *, capture=False, out_file=None, err_file=None, encoding="utf-8", errors="replace"):
    """Wait for proc (reading captured stdout/stderr if capture=True).
    On Windows uses TemporaryFile handles (zero pipe deadlock, zero UCRT _lock_fh close deadlock, zero lost bytes when
    a grandchild inherits stdout) with a safe PIPE fallback only when no temp dir is writable."""
    if sys.platform != "win32":
        if capture:
            out_b, err_b = proc.communicate()
            return (out_b or b"").decode(encoding, errors), (err_b or b"").decode(encoding, errors)
        proc.wait()
        return None, None
    out_chunks, err_chunks = [], []
    threads = []
    if capture and out_file is None:
        def _drain(stream, sink):
            try:
                while True:
                    # bufsize=0 gives raw FileIO: read(65536) returns as soon as any bytes arrive.
                    chunk = stream.read(65536)
                    if not chunk:
                        break
                    sink.append(chunk)
            except (OSError, ValueError):
                pass
        for stream, sink in ((proc.stdout, out_chunks), (proc.stderr, err_chunks)):
            if stream is not None:
                th = threading.Thread(target=_drain, args=(stream, sink), daemon=True)
                th.start()
                threads.append((th, stream))
    mark = _cancel_mark_path()
    while True:
        try:
            proc.wait(timeout=0.25)
            break
        except subprocess.TimeoutExpired:
            if mark is not None and mark.exists():
                raise _CancelMarkExit
    if capture and out_file is not None:
        out_file.seek(0)
        err_file.seek(0)
        return out_file.read().decode(encoding, errors), err_file.read().decode(encoding, errors)
    for th, stream in threads:
        th.join(timeout=0.5)
        # Never call UCRT _close() on Windows while a daemon reader still holds __acrt_lowio_lock_fh(fd) inside ReadFile().
        if not th.is_alive():
            with contextlib.suppress(OSError):
                stream.close()
    if capture:
        return b"".join(out_chunks).decode(encoding, errors), b"".join(err_chunks).decode(encoding, errors)
    return None, None


def _run(argv, *, cwd=None, env=None, capture=False, stdout=None, encoding="utf-8", errors="replace"):
    out_file = err_file = None
    try:
        if capture and sys.platform == "win32":
            with contextlib.suppress(OSError):
                out_file = tempfile.TemporaryFile()
                err_file = tempfile.TemporaryFile()
                # Ensure both succeeded before committing to file-backed capture
            if out_file is None or err_file is None:
                for fh in (out_file, err_file):
                    if fh is not None:
                        with contextlib.suppress(OSError):
                            fh.close()
                out_file = err_file = None
        try:
            proc = subprocess.Popen(
                argv,
                cwd=cwd,
                env=_child_env(env),
                stdout=out_file if out_file is not None else (subprocess.PIPE if capture else stdout),
                stderr=err_file if err_file is not None else (subprocess.PIPE if capture else None),
                bufsize=0 if (capture and out_file is None) else -1,
                **_spawn_kwargs(),
            )
        except FileNotFoundError:
            return subprocess.CompletedProcess(argv, 127, "" if capture else None, f"not found: {argv[0]}" if capture else None)
        cpgid = procutil.child_pgid(proc.pid)
        try:
            out, err = _wait_proc(proc, capture=capture, out_file=out_file, err_file=err_file, encoding=encoding, errors=errors)
            return subprocess.CompletedProcess(argv, proc.returncode, out, err)
        except _SignalExit as e:
            pre_kids = (procutil.descendants_info(proc.pid) or []) if not cpgid else []
            _stop_child(proc, e.signum, wait_s=3, child_pgid=cpgid, pre_kids=pre_kids)
            raise
        except _CancelMarkExit:
            pre_kids = procutil.descendants_info(proc.pid) or []
            _stop_child(proc, getattr(signal, "CTRL_BREAK_EVENT", 2), wait_s=10, child_pgid=cpgid, pre_kids=pre_kids)
            raise
        except KeyboardInterrupt:
            pre_kids = (procutil.descendants_info(proc.pid) or []) if (sys.platform == "win32" or not cpgid) else []
            _stop_child(proc, getattr(signal, "SIGINT", 2), wait_s=10 if sys.platform == "win32" else 5, child_pgid=cpgid, pre_kids=pre_kids)
            raise
    finally:
        for fh in (out_file, err_file):
            if fh is not None:
                with contextlib.suppress(OSError):
                    fh.close()


def _run_py(rel_script, args, *, env=None):
    return _run([sys.executable, str(ROOT / rel_script), *args], env=env).returncode


def _run_uv(pkgs, rel_script, args, *, quiet=True, offline=False, env=None):
    uv = platform_env.which("uv")
    if not uv:
        print(f"{NO} uv is not installed (bin/vh doctor says how to install it)", file=sys.stderr)
        return 2
    argv = [uv, "run"]
    if quiet:
        argv.append("-q")
    argv.append("--no-project")
    if offline:
        argv.append("--offline")
    for p in pkgs:
        argv += ["--with", p]
    argv += ["python", str(ROOT / rel_script), *args]
    return _run(argv, env=env).returncode


def _run_node(rel_script, args, *, env=None):
    node = platform_env.which("node")
    if not node:
        print(f"{NO} node (Node 22+) is not installed (bin/vh doctor says how to get it)", file=sys.stderr)
        return 2
    return _run([node, str(ROOT / rel_script), *args], env=env).returncode


def _usage(cmd_name, stream=sys.stdout):
    r = _run([sys.executable, str(ROOT / "tools" / "commands.py"), "usage", cmd_name], capture=True)
    if r.stdout:
        print(r.stdout.rstrip("\n"), file=stream)
    return r.returncode


def _fail(code, msg, hint=None, rc=2):
    return jsonerr.fail(code, msg, hint, rc=rc)


# ── Core native Python commands ──────────────────────────────────────────────

def cmd_help(_args, _act):
    return _run_py("tools/commands.py", ["help"])


def cmd_types(_args, _act, *, out=sys.stdout):
    for k, doc, desc in TYPES:
        print(f"  {k:<10} video-types/{doc + '.md':<32} {desc}", file=out)
    print("  bin/vh new takes any of: short, 02, 02-knowledge-short, knowledge-short", file=out)
    return 0


def cmd_effort(args, _act):
    lvl = args[0] if args else ""
    if len(args) > 1 or lvl not in ("", "quick", "standard", "studio"):
        print("usage: bin/vh effort [quick|standard|studio]", file=sys.stderr)
        return 2
    import readpath
    sys.stdout.write(readpath.effort(lvl))
    return 0


def _webgl_probe(chrome, flags):
    cab = ROOT / "engines" / "ClaudeAnimationBase"
    if not (cab / "node_modules" / "puppeteer-core").is_dir():
        return None
    node = platform_env.which("node")
    if not node:
        return None
    script = (
        'import puppeteer from "puppeteer-core";'
        'setTimeout(() => process.exit(2), 20000).unref();'
        'const b = await puppeteer.launch({ executablePath: process.env.VH_CHROME, headless: true, '
        'args: process.env.VH_FLAGS.split(" ").filter(Boolean) });'
        'const r = await (await b.newPage()).evaluate(() => { const gl = document.createElement("canvas").getContext("webgl2"); '
        'if (!gl) return ""; const x = gl.getExtension("WEBGL_debug_renderer_info"); '
        'return String(gl.getParameter(x ? x.UNMASKED_RENDERER_WEBGL : gl.RENDERER)) || "webgl2"; });'
        'await b.close(); if (!r) process.exit(1); console.log(r);'
    )
    r = _run([node, "--input-type=module", "-e", script], cwd=str(cab),
             env={"VH_CHROME": chrome, "VH_FLAGS": " ".join(flags)}, capture=True)
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


def cmd_doctor(args, _act):
    if args and not args[0].startswith("-"):
        return _run_py("tools/engine_copy.py", args)
    skip = False
    live = rec = False
    for a in args:
        if skip:
            skip = False
            continue
        if a in ("-h", "--help"):
            return _run_py("tools/doctor.py", ["-h"])
        if a in ("--json", "--fill-local", "--first") or a.startswith("--only="):
            continue
        if a == "--only":
            skip = True
        elif a == "--probe":
            live = True
        elif a.startswith("--offline="):
            rec = True
        elif a == "--offline":
            rec = True
            skip = True
        else:
            return _run_py("tools/doctor.py", args)
    if rec and not live:
        return _run_py("tools/doctor.py", args)
    chrome = platform_env.find_chrome() or ""
    sw = str(ROOT / "styles" / "_swatch") if (ROOT / "styles" / "_swatch" / "node_modules" / "hyperframes").is_dir() else ""
    hfc = _hf_chrome(sw) or ""
    pin = _hf_pin(sw) or ""
    gl = "skipped|"
    if chrome and (ROOT / "engines" / "ClaudeAnimationBase" / "node_modules" / "puppeteer-core").is_dir():
        sb = [] if sys.platform == "darwin" else ["--no-sandbox"]
        gpu = "--use-angle=metal" if sys.platform == "darwin" else "--use-gl=angle"
        r1 = _webgl_probe(chrome, sb + ["--ignore-gpu-blocklist", gpu])
        if r1:
            gl = f"{'software' if ('SwiftShader' in r1 or 'llvmpipe' in r1) else 'GPU'}|{r1}"
        else:
            r2 = _webgl_probe(chrome, sb + ["--ignore-gpu-blocklist", "--use-angle=swiftshader",
                                            "--enable-unsafe-swiftshader", "--disable-accelerated-2d-canvas"])
            gl = f"soft-gl|{r2}" if r2 else "none|"
    return _run_py("tools/doctor.py", ["--chrome", chrome, "--hf-chrome", hfc, "--hf-pin", pin, "--webgl", gl, *args])


def _parse_styles(raw):
    out = []
    for part in raw.split(","):
        s = part.strip()
        if not s:
            continue
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", s) or not (ROOT / "styles" / s / "STYLE.md").is_file():
            print(f"unknown style: {s}", file=sys.stderr)
            return None
        out.append(s)
    if not out:
        print("no style given", file=sys.stderr)
        return None
    return out


def _attach_style(proj_dir, style_slug, out=sys.stdout):
    proj = Path(proj_dir)
    old = ""
    preset_md = proj / "STYLE_PRESET.md"
    if preset_md.is_file():
        first = preset_md.read_text(encoding="utf-8").splitlines()[0:1]
        m = re.search(r" · ([a-z0-9-]+)$", first[0]) if first else None
        if m:
            old = m.group(1)
            (proj / "style-refs" / old).mkdir(parents=True, exist_ok=True)
            shutil.move(str(preset_md), str(proj / "style-refs" / old / "STYLE.md"))
            old_tok = proj / "style.tokens.json"
            if old_tok.is_file():
                shutil.move(str(old_tok), str(proj / "style-refs" / old / "tokens.json"))
            print(f"   migrated : styles/{old} was this project's base (the old way); it is now a reference in style-refs/{old}/ — STYLE.md's notes were written as changes to it", file=out)
    dec_path = proj / "DECISIONS.md"
    if not dec_path.is_file():
        shutil.copy2(ROOT / "templates" / "DECISIONS.md", dec_path)
    dst = proj / "style-refs" / style_slug
    dst.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "styles" / style_slug / "STYLE.md", dst / "STYLE.md")
    shutil.copy2(ROOT / "styles" / style_slug / "tokens.json", dst / "tokens.json")

    brief_path = proj / "BRIEF.md"
    style_path = proj / "STYLE.md"
    b = brief_path.read_text(encoding="utf-8")
    b = re.sub(r"\n\n## Style preset: [^\n]*\n\n```text\n.*?```\n", "", b, flags=re.S)
    m = re.search(r"^- Style refs \(repo presets\): (.*)$", b, re.M)
    refs = re.findall(r"styles/([a-z0-9-]+)", m.group(1).split("<!--")[0]) if m else []
    for r in ([old] if old else []) + [style_slug]:
        if r not in refs:
            refs.append(r)
    line = "- Style refs (repo presets): " + ", ".join(f"`styles/{r}`" for r in refs) + "  <!-- 参考，不是规定：副本在 style-refs/，借了什么记进 DECISIONS.md，和它们不一样不用解释 -->"
    if m:
        b = b[:m.start()] + line + b[m.end():]
    elif "\n## Style\n" in b:
        b = b.replace("\n## Style\n", "\n## Style\n" + line + "\n", 1)
    else:
        b += "\n" + line + "\n"
    brief_path.write_text(b, encoding="utf-8")

    s = style_path.read_text(encoding="utf-8")
    s = re.sub(r"\A> 本项目以风格预设 `styles/[^`]*` 为底：[^\n]*\n\n", "", s)
    s = re.sub(r"\A> 参考的风格预设：[^\n]*\n\n", "", s)
    note = "> 参考的风格预设：" + "、".join(f"`styles/{r}`" for r in refs) + "（副本在 `style-refs/`）。只是参考：借了什么写进 `DECISIONS.md`，和它们不一样不用解释；本片的风格从立意来，写在下面。\n\n"
    style_path.write_text(note + s, encoding="utf-8")

    d = dec_path.read_text(encoding="utf-8")
    today = datetime.date.today().strftime("%Y-%m-%d")
    for r in ([old] if old else []) + [style_slug]:
        if f"风格参考 · `styles/{r}`" not in d:
            d = d.rstrip("\n") + f"\n- {today} 风格参考 · `styles/{r}` — 借了：{{色板 / 字体 / 转场 / 声音 / 质感，写具体；没借就删掉这一行}}\n"
    dec_path.write_text(d, encoding="utf-8")


def _copy_tree(src, dst, exclude=()):
    shutil.copytree(src, dst, symlinks=(sys.platform != "win32"), dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns(*exclude) if exclude else None)


def cmd_hf_init(args, _act, *, out=sys.stdout):
    if not args:
        _usage("hf-init", sys.stderr)
        return 2
    target = Path(args[0])
    frame = args[1] if len(args) > 1 else "landscape"
    h = ""
    if frame in ("landscape", "16:9"):
        res = "landscape"
    elif frame in ("portrait", "9:16"):
        res = "portrait"
    elif frame in ("square", "1:1"):
        res = "square"
    elif frame == "4:5":
        res, h = "portrait", "1350"
    elif frame == "3:4":
        res, h = "portrait", "1440"
    elif frame.lower() in ("4k", "2160p") or frame.lower().endswith(("-4k", "2160p")):
        print(f"{NO} hf-init {frame}: 4K is a render flag (render --resolution 4k), not a frame. Scaffold landscape, portrait or square and write the composition at 1080p, so the size floors hold", file=sys.stderr)
        return 2
    else:
        print(f"{NO} hf-init: unknown frame {frame} (landscape | portrait | square | 4:5 | 3:4)", file=sys.stderr)
        return 2
    if not target.is_dir():
        print(f"{NO} hf-init: no such project: {target}", file=sys.stderr)
        return 2
    if (target / "hyperframes.json").is_file():
        print(f"{OK} HyperFrames already initialised in {_rel(target)}", file=out)
        if h:
            print(f"{WA} nothing was changed for {frame}: set the viewport, the CSS height and data-height in index.html to {h} by hand", file=out)
        return 0
    npx = platform_env.which("npx")
    npm = platform_env.which("npm")
    if not npx or not npm:
        print(f"{NO} hf-init needs npm/npx (Node 22+): bin/vh doctor", file=sys.stderr)
        return 1
    print(f"→ scaffolding HyperFrames {HYPERFRAMES_VERSION} ({f'1080x{h} from ' if h else ''}{res}) — pinned, no global skills, telemetry off", file=out)
    hf_env = {"HYPERFRAMES_SKIP_SKILLS": "1", "DO_NOT_TRACK": "1", "HYPERFRAMES_NO_UPDATE_CHECK": "1"}
    font = ""
    with tempfile.TemporaryDirectory(prefix="vh-hf-") as td:
        r = _run([npx, "--yes", f"hyperframes@{HYPERFRAMES_VERSION}", "init", "hf", "--non-interactive", "--resolution", res],
                 cwd=td, env=hf_env, capture=True)
        if r.returncode != 0:
            lines = ((r.stdout or "") + "\n" + (r.stderr or "")).strip().splitlines()[-6:]
            print(f"{NO} hyperframes init failed (offline?); npx said last:", file=sys.stderr)
            for ln in lines:
                print(f"   {ln}", file=sys.stderr)
            print(f"   retry later: bin/vh hf-init {_rel(target)} {frame}", file=sys.stderr)
            return 1
        hf_dir = Path(td) / "hf"
        idx = hf_dir / "index.html"
        if _run_py("tools/hfinit.py", ["fonts", str(idx)]) == 0:
            font = "local"
        _run_py("tools/hfinit.py", ["mark", str(idx)])
        if h and idx.is_file():
            s = idx.read_text(encoding="utf-8")
            t = s.replace("height=1920", f"height={h}").replace("height: 1920px", f"height: {h}px").replace('data-height="1920"', f'data-height="{h}"')
            if "1920" not in t and t.count(h) >= 3:
                idx.write_text(t, encoding="utf-8")
            else:
                print(f"{WA} could not set the composition to 1080x{h}: set the viewport, the CSS height and data-height in index.html by hand", file=out)
        if (target / "index.html").exists():
            font = "own"
        skip_names = {"CLAUDE.md", "AGENTS.md", ".claude", ".agents", "README.md", ".git"}
        for item in hf_dir.iterdir():
            if item.name in skip_names or (target / item.name).exists():
                continue
            if item.is_dir():
                shutil.copytree(item, target / item.name)
            else:
                shutil.copy2(item, target / item.name)
    r_pin = _run([npm, "i", "-D", "--save-exact", "--silent", "--no-fund", "--no-audit", f"hyperframes@{HYPERFRAMES_VERSION}"],
                 cwd=str(target), capture=True)
    if r_pin.returncode != 0:
        print(f"{WA} could not pin hyperframes locally (offline?)", file=out)
    _hf_chrome_mirror(target)
    html_files = sorted(target.glob("*.html"))
    gv = ""
    for hf in html_files:
        m = re.search(r"cdn\.jsdelivr\.net/npm/gsap@([0-9.]+)", hf.read_text(encoding="utf-8", errors="replace"))
        if m:
            gv = m.group(1)
            break
    if gv:
        rg = _run([npm, "i", "-D", "--save-exact", "--silent", "--no-fund", "--no-audit", f"gsap@{gv}"], cwd=str(target), capture=True)
        if rg.returncode == 0:
            for hf in html_files:
                txt = hf.read_text(encoding="utf-8", errors="replace")
                new_txt = txt.replace(f"https://cdn.jsdelivr.net/npm/gsap@{gv}/dist/gsap.min.js", "node_modules/gsap/dist/gsap.min.js")
                if new_txt != txt:
                    hf.write_text(new_txt, encoding="utf-8")
            print(f"   gsap     : {gv} vendored locally (node_modules/gsap), no CDN at render time", file=out)
    if font == "local":
        print("   font     : Helvetica Neue (macOS), Liberation Sans or DejaVu Sans (Linux) through local(), no Google Fonts at render time", file=out)
    elif font == "own":
        extra = f" and its height (set the viewport, the CSS height and data-height to {h})" if h else ""
        print(f"{WA} the project's own index.html was kept as it is: its fonts{extra} are yours to check", file=out)
    else:
        print(f"{WA} the scaffold's font was not rewritten: give each font in index.html a local() @font-face before rendering, or the render fetches it from Google Fonts", file=out)
    for hf in html_files:
        if re.search(r"https?://(?:cdn\.|unpkg\.com|cdnjs\.)", hf.read_text(encoding="utf-8", errors="replace")):
            print(f"{WA} still loads from a CDN (vendor it before rendering): {hf}", file=out)
    if font != "own" and (target / "index.html").is_file():
        try:
            import readcheck
            dur = readcheck.composition_duration(str(target / "index.html"))
            if dur:
                print(f"{WA} index.html's root is the scaffold's {dur:g} s (data-duration): set it, and the clips', to the film's length, or what comes later is cut (bin/vh captions leaves out the cards after it)", file=out)
        except Exception:
            pass
    print(f"{OK} HyperFrames scaffolded into {_rel(target)} (index.html, hyperframes.json …). Always prefix npx hyperframes with HYPERFRAMES_SKIP_SKILLS=1.", file=out)
    return 0


def cmd_new(args, act):
    if any(x in ("-h", "--help") for x in args):
        return _usage("new")
    usage_str = (
        "usage: bin/vh new <type> <slug> [--style <preset[,preset]>] [--effort quick|standard|studio] "
        "[--aspect 16:9|9:16|1:1|4:5|3:4] [--watch phone|feed|desktop] [--res 1080p|4k] [--lang zh|en] "
        "[--engine canvas-film [--three] | --engine page] [--from <project>] [--dir <folder>] [--no-install] [--json]"
    )
    if len(args) < 2:
        print(usage_str, file=sys.stderr)
        cmd_types([], act, out=sys.stderr)
        jsonerr.report("usage", usage_str)
        return 2
    if args[1].startswith("-"):
        return _fail("usage", f"bin/vh new: {args[1]} is no slug: bin/vh new <type> <slug> [options]")
    vtype = _type_key(args[0])
    if not vtype:
        print(f"unknown type: {args[0]}", file=sys.stderr)
        cmd_types([], act, out=sys.stderr)
        jsonerr.report("usage", f"unknown type: {args[0]}", "bin/vh types lists them")
        return 2
    doc = _type_doc(vtype)
    slug = args[1]
    t0 = time.time()
    typed = list(args)

    style = effort = aspect = res = parent = wh = watch = outres = lang = frameh = engine = from_arg = ""
    three = want_json = noinst = False
    i = 2
    opts_help = {
        "--style": "--style needs a preset or a comma list (bin/vh style list)",
        "--effort": "--effort needs quick, standard or studio",
        "--aspect": "--aspect needs 16:9, 9:16, 1:1, 4:5 or 3:4",
        "--dir": "--dir needs a folder: the project goes in <folder>/<date>-<slug>",
        "--watch": "--watch needs phone, feed or desktop",
        "--res": "--res needs 1080p or 4k",
        "--lang": "--lang needs zh or en",
        "--engine": "--engine needs canvas-film (engines/canvas-film/README.md) or page (engines/page/README.md)",
        "--from": "--from needs a project (a folder, or a name under the projects folder)",
    }
    while i < len(args):
        a = args[i]
        if a in opts_help:
            if i + 1 >= len(args) or not args[i + 1]:
                return _fail("usage", opts_help[a])
            val = args[i + 1]
            i += 2
            if a == "--style":
                style = val
            elif a == "--effort":
                effort = val
            elif a == "--aspect":
                aspect = val
            elif a == "--dir":
                parent = val
            elif a == "--watch":
                watch = val
            elif a == "--res":
                outres = val
            elif a == "--lang":
                lang = val
            elif a == "--engine":
                engine = val
            elif a == "--from":
                from_arg = val
        elif a == "--three":
            three = True
            i += 1
        elif a == "--json":
            want_json = True
            i += 1
        elif a == "--no-install":
            noinst = True
            i += 1
        else:
            return _fail("usage", f"unknown option: {a}")

    out = sys.stderr if want_json else sys.stdout
    fromdir = None
    given_list = []
    if from_arg:
        fromdir, err = _project_dir(from_arg)
        if not fromdir:
            return _fail("no_project", err)
        if not (fromdir / "BRIEF.md").is_file():
            return _fail("no_project", f"--from: {fromdir} is not a project (no BRIEF.md)")
        for name, val in (("aspect", aspect), ("watch", watch), ("res", outres), ("lang", lang),
                          ("effort", effort), ("engine", engine), ("style", style)):
            if val:
                given_list.append(name)
        fb = (fromdir / "BRIEF.md").read_text(encoding="utf-8", errors="replace")
        if not engine:
            if re.search(r"^- Engine: canvas-film", fb, re.M):
                engine = "canvas-film"
            elif re.search(r"^- Engine: page", fb, re.M):
                engine = "page"
        m_out = re.search(r"^- Output: (\d+x\d+)", fb, re.M)
        fwh = m_out.group(1) if m_out else ""
        wh_to_aspect = {"1920x1080": "16:9", "1080x1920": "9:16", "1080x1080": "1:1", "1080x1350": "4:5", "1080x1440": "3:4"}
        if not aspect and not engine and vtype in ("short", "promo", "data", "meme") and fwh in wh_to_aspect:
            aspect = wh_to_aspect[fwh]
        if not aspect and vtype == "recap" and fwh in wh_to_aspect and fwh != "1920x1080":
            aspect = wh_to_aspect[fwh]

    if not engine and vtype in ("long", "recap", "tutorial"):
        engine = "canvas-film"
    if lang not in ("", "zh", "en"):
        return _fail("usage", f"unknown --lang: {lang} (zh | en: the language of the review pages, from the user's first request)")
    if engine not in ("", "canvas-film", "page"):
        return _fail("usage", f"unknown --engine: {engine} (canvas-film | page; leave it out for the type's own engine)")
    if fromdir and engine == "canvas-film" and (fromdir / "three" / "layer.js").is_file():
        three = True
    if three and engine != "canvas-film":
        return _fail("usage", "--three is canvas-film's Three.js layer: add --engine canvas-film (engines/canvas-film/README.md, Three.js 层)")
    styles = []
    if style:
        styles = _parse_styles(style)
        if styles is None:
            subprocess.run([sys.executable, str(ROOT / "tools" / "styles.py"), "list"], stdout=sys.stderr, env=_child_env())
            jsonerr.report("usage", f"--style {style}: no such preset", "bin/vh style list shows the presets")
            return 2
    if (effort or "standard") not in ("quick", "standard", "studio"):
        return _fail("usage", f"unknown effort: {effort} (quick | standard | studio)")
    if watch not in ("", "phone", "feed", "desktop"):
        return _fail("usage", f"unknown --watch: {watch} (phone: a vertical phone · feed: landscape in a phone feed, not rotated · desktop: a computer, or a phone turned sideways)")
    if outres in ("4k", "4K", "2160p"):
        outres = "4k"
    elif outres not in ("", "1080p"):
        return _fail("usage", f"unknown --res: {outres} (1080p | 4k)")
    if outres == "4k" and not engine and vtype in ("handdrawn", "mv"):
        return _fail("usage", "--res 4k: the hand-drawn engine (ClaudeAnimationBase) has no 4K output yet; use 1080p, or another engine (engines/README.md)")

    if engine == "canvas-film":
        if aspect in ("", "16:9", "landscape"):
            res = "landscape"
        elif vtype == "recap" and aspect in ("9:16", "portrait"):
            res, aspect = "portrait", "9:16"
        elif vtype == "recap" and aspect in ("1:1", "square"):
            res, aspect = "square", "1:1"
        elif vtype == "recap" and aspect == "4:5":
            res, frameh = "portrait", "1350"
        elif vtype == "recap" and aspect == "3:4":
            res, frameh = "portrait", "1440"
        elif vtype == "recap":
            return _fail("usage", f"unknown aspect: {aspect} (16:9 | 9:16 | 1:1 | 4:5 | 3:4)")
        else:
            return _fail("usage", "--aspect: the canvas-film engine draws 16:9 (1920x1080); another frame means editing its template (engines/canvas-film/README.md, 局限)")
    elif engine == "page":
        if aspect in ("16:9", "landscape"):
            res, aspect = "landscape", "16:9"
        elif aspect in ("9:16", "portrait"):
            res, aspect = "portrait", "9:16"
        elif aspect in ("1:1", "square"):
            res, aspect = "square", "1:1"
        elif aspect == "4:5":
            res, frameh = "portrait", "1350"
        elif aspect == "3:4":
            res, frameh = "portrait", "1440"
        elif aspect:
            return _fail("usage", f"unknown aspect: {aspect} (16:9 | 9:16 | 1:1 | 4:5 | 3:4)")
        if not res:
            res = "portrait" if vtype in ("short", "edit") else "landscape"
    elif aspect:
        if aspect in ("16:9", "landscape"):
            res, aspect = "landscape", "16:9"
        elif aspect in ("9:16", "portrait"):
            res, aspect = "portrait", "9:16"
        elif aspect in ("1:1", "square"):
            res, aspect = "square", "1:1"
        elif aspect == "4:5":
            res, frameh = "portrait", "1350"
        elif aspect == "3:4":
            res, frameh = "portrait", "1440"
        else:
            return _fail("usage", f"unknown aspect: {aspect} (16:9 | 9:16 | 1:1 | 4:5 | 3:4)")
        if vtype in ("math", "paper"):
            return _fail("usage", "--aspect: Manim renders 16:9 here; for a vertical film set pixel_width/pixel_height in manim.cfg (engines/README.md, Manim 竖屏)")
        if vtype in ("handdrawn", "mv"):
            return _fail("usage", "--aspect: the hand-drawn engine (ClaudeAnimationBase) draws 1920x1080 only")
        if vtype not in ("short", "promo", "data", "meme"):
            return _fail("usage", f"--aspect works for short, promo, data and meme (HyperFrames); {vtype} follows its footage (video-types/09-editing-talking-head.md)")
        if frameh and outres == "4k":
            return _fail("usage", f"--res 4k: HyperFrames has no 4K preset for {aspect}; it renders 1080x{frameh} only")

    if not res:
        if vtype == "short":
            res = "portrait"
        elif vtype in ("promo", "data", "meme"):
            res = "landscape"
    wh = {"portrait": f"1080x{frameh or '1920'}", "square": "1080x1080", "landscape": "1920x1080"}.get(res, "")
    if not wh:
        wh = "1080x1920" if vtype == "edit" else "1920x1080" if vtype in ("math", "paper", "handdrawn", "mv") else ""
    res4k = "1080p, 4k" if outres == "4k" else ""
    if not watch:
        if res in ("portrait", "square") or (not res and vtype == "edit"):
            watch = "phone"
        elif res == "landscape" and vtype in ("meme", "recap"):
            watch = "feed"
        else:
            watch = "desktop"
    frame_kind = res or ("landscape" if vtype in ("math", "paper") else "")
    if watch == "feed" and frame_kind in ("portrait", "square"):
        return _fail("usage", f"--watch feed is for a landscape film shown in a phone feed; a {aspect or 'vertical'} frame is already --watch phone")
    if watch == "phone" and frame_kind == "landscape":
        return _fail("usage", "--watch phone is for a vertical or square frame; a landscape film watched on a phone is --watch feed (in a feed, not rotated) or desktop (turned sideways)")

    base = _projects_base(parent)
    try:
        base.mkdir(parents=True, exist_ok=True)
        base = base.resolve()
    except OSError:
        return _fail("failed", f"cannot create {base}", rc=1)
    today = datetime.date.today().strftime("%Y-%m-%d")
    proj = base / f"{today}-{slug}"
    if proj.exists():
        print(f"{proj} already exists", file=sys.stderr)
        if (proj / "BRIEF.md").is_file():
            print(f"   bin/vh status {_rel(proj)} says where it stands and what finishes it (a scaffold that did not finish: bin/vh hf-init, npm install); another slug makes a new project", file=sys.stderr)
        jsonerr.report("exists", f"{proj} already exists", "another slug makes a new project; bin/vh status says where this one stands")
        return 1

    todo = ""
    fromsaid = ""
    created = False
    try:
        proj.mkdir(parents=True)
        created = True
        if engine == "canvas-film":
            _copy_tree(ROOT / "engines" / "canvas-film" / "template", proj, exclude=("out",))
            shutil.copy2(ROOT / "engines" / "canvas-film" / "README.md", proj / "ENGINE_README.md")
            if three:
                _copy_tree(ROOT / "engines" / "canvas-film" / "three", proj / "three")
        elif engine == "page":
            shutil.copy2(ROOT / "engines" / "page" / "template" / "film.html", proj / "film.html")
            shutil.copy2(ROOT / "engines" / "page" / "README.md", proj / "ENGINE_README.md")
        elif vtype in ("handdrawn", "mv"):
            _copy_tree(ROOT / "engines" / "ClaudeAnimationBase", proj, exclude=("node_modules", "out"))
            shutil.move(str(proj / "README.md"), str(proj / "ENGINE_README.md"))
            if noinst:
                todo = f"(cd {_rel(proj)} && npm install)"
            else:
                npm = platform_env.which("npm")
                if not npm or _run([npm, "install", "--no-fund", "--no-audit", "--loglevel=error"], cwd=str(proj),
                                   stdout=sys.stderr if want_json else None).returncode != 0:
                    todo = f"(cd {_rel(proj)} && npm install)"

        for sub in ("audio", "assets", "out/check"):
            (proj / sub).mkdir(parents=True, exist_ok=True)
        for name in ("BRIEF", "STYLE", "STORYBOARD", "REVIEW", "DECISIONS", "NOTES", "LESSONS"):
            shutil.copy2(ROOT / "templates" / f"{name}.md", proj / f"{name}.md")

        brief_p = proj / "BRIEF.md"
        btxt = brief_p.read_text(encoding="utf-8")
        btxt = btxt.replace("- Type doc: {type doc}", f"- Type doc: `video-types/{doc}.md`", 1)
        btxt = btxt.rstrip("\n") + f"\n<!-- from {doc}.md -->\n"
        if wh:
            btxt = re.sub(r"(?m)^- Output: \{W\}x\{H\},", f"- Output: {wh},", btxt)
        fps_def = "24" if (not engine and vtype in ("handdrawn", "mv")) else "" if (not engine and vtype == "edit") else "30"
        if fps_def:
            btxt = re.sub(r"(?m)^(- Output: [^,]*,) \{fps\} fps,", rf"\1 {fps_def} fps,", btxt)
        eng_name = {"short": "HyperFrames", "promo": "HyperFrames", "data": "HyperFrames", "meme": "HyperFrames",
                    "edit": "HyperFrames", "math": "Manim CE", "paper": "Manim CE",
                    "handdrawn": "ClaudeAnimationBase (p5.brush)", "mv": "ClaudeAnimationBase (p5.brush)"}.get(vtype, "")
        if not engine and eng_name:
            btxt = re.sub(r"(?m)^- Engine: \{[^}]*\}", f"- Engine: {eng_name}", btxt)
        btxt = re.sub(r"(?m)^- Watch on: \{watch\}", f"- Watch on: {watch}", btxt)
        btxt = re.sub(r"(?m)^- Resolution: \{res\}", f"- Resolution: {res4k or '1080p'}", btxt)
        btxt = re.sub(r"(?m)^- Review language: zh ", f"- Review language: {lang or 'zh'} ", btxt)

        nframe = "类型文档 Prompt 增量块写的画幅，以及按它算的尺寸（安全框、每行字数、字号），以这一行为准按新画幅重算。"
        if engine == "canvas-film":
            if vtype in ("short", "edit"):
                btxt += f"\n> **画幅 16:9（{wh}，canvas-film 引擎）**：{nframe}\n"
            if vtype == "recap" and res != "landscape":
                btxt += f"\n> **画幅 {aspect or res}（{wh}，建项目时用 --aspect 选定）**：页面（`film.html`）还是 16:9，片子走 `edit.json`，`size` 按这一行（`video-types/11-photo-recap.md` 的\"竖屏\"）。{nframe}\n"
        elif engine == "page":
            is_default = (vtype in ("short", "edit") and res == "portrait" and not frameh) or (vtype not in ("short", "edit") and res == "landscape" and not frameh)
            if not is_default:
                btxt += f"\n> **画幅 {aspect}（{wh}，建项目时用 --aspect 选定）**：{nframe}\n"
        else:
            is_default = (not aspect and not frameh) or (vtype == "short" and res == "portrait" and not frameh) or (vtype in ("promo", "data", "meme") and res == "landscape" and not frameh)
            if not is_default:
                btxt += f"\n> **画幅 {aspect}（{wh}，建项目时用 --aspect 选定）**：{nframe}\n"

        if engine == "canvas-film":
            btxt = re.sub(r"(?m)^- Engine: \{[^}]*\}", "- Engine: canvas-film (ENGINE_README.md)", btxt)
            note = ("> **本项目用 canvas-film 引擎**（`ENGINE_README.md`，和 `engines/canvas-film/README.md` 是同一份）：镜头、字幕、章节的时间写成挂在旁白字上的 cue，"
                    "`src/50-shots.js` 是这支片子，其余 `src/` 是引擎。现在的 `src/50-shots.js` 和 `audio/timeline.zh.json` 是一支示例片，开工时一起换掉。\n"
                    "> 取帧 `bin/vh frames <项目> --at …`，查字 `bin/vh textcheck <项目>`，成片画面 `bin/vh render <项目>`。\n\n")
            btxt = btxt.replace("# BRIEF\n", "# BRIEF\n\n" + note, 1)
            print(f"   engine   : canvas-film (ENGINE_README.md) · the example film draws as it is: bin/vh frames {_rel(proj)} --at 1,5,9", file=out)
            if three:
                print("   three.js : the Three.js layer in three/ (a pinned three.js with it): FILM.three in src/50-shots.js turns it on (ENGINE_README.md, Three.js 层)", file=out)
        elif engine == "page":
            btxt = re.sub(r"(?m)^- Engine: \{[^}]*\}", "- Engine: page (ENGINE_README.md)", btxt)
            w_s, h_s = wh.split("x", 1)
            fp = proj / "film.html"
            ft = fp.read_text(encoding="utf-8").replace("width=1920, height=1080", f"width={w_s}, height={h_s}")
            ft = re.sub(r"(?m)^const W = 1920, H = 1080,", f"const W = {w_s}, H = {h_s},", ft)
            fp.write_text(ft, encoding="utf-8")
            note = ("> **本项目不用现成引擎（page）**（`ENGINE_README.md`，和 `engines/page/README.md` 是同一份）：片子就是 `film.html`，按页面合约交出 `window.film`，"
                    "画什么、怎么画、用什么库由你定；类型文档、playbook、配方和风格都按需查（`bin/vh know`）。档位、关卡和底线照旧。现在的 `film.html` 是一个占位的空页面，开工时换掉。\n"
                    "> 取帧 `bin/vh frames <项目> --at …`，查每一帧是不是 t 的函数 `bin/vh determinism <项目>`，成片画面 `bin/vh render <项目>`。\n\n")
            btxt = btxt.replace("# BRIEF\n", "# BRIEF\n\n" + note, 1)
            print(f"   engine   : page (ENGINE_README.md) · no engine: film.html is the film, an empty page to replace; bin/vh frames {_rel(proj)} --at 1,5,9 draws it", file=out)
        else:
            if vtype in ("short", "promo", "data", "meme"):
                x = aspect if frameh else res
                if noinst:
                    todo = f"bin/vh hf-init {_rel(proj)} {x}"
                elif cmd_hf_init([str(proj), x], act, out=out) != 0:
                    todo = f"bin/vh hf-init {_rel(proj)} {x}"
            elif vtype in ("math", "paper"):
                print(f"   engine   : Manim → cd {_rel(proj)} && uv init --bare --python 3.12 && uv add manim   (see engines/README.md)", file=out)
            elif vtype == "edit":
                print(f"   engine   : HyperFrames → bin/vh hf-init {_rel(proj)} portrait   (or landscape; see video-types/09-editing-talking-head.md)", file=out)
            if vtype in ("handdrawn", "mv"):
                note = ("> **本项目用 ClaudeAnimationBase：`ANIMATION_GUIDE.md` 的规则优先于 playbook/03 的运动默认值和 TASTE_CHECKLIST #12。**\n"
                        "> 卡通语域下，预备动作、挤压拉伸、overshoot、表情 take 和踩拍的 idle 动作都是必需的；不写字的影片可以删掉 Style 里的 Type 一行和 Text rules 一节。\n"
                        "> 成片输出为 `node render.mjs --clip --out=out/final.mp4`（长片用 `--frames` 再 `--encode --out=out/final.mp4`）。\n\n")
                btxt = btxt.replace("# BRIEF\n", "# BRIEF\n\n" + note, 1)

        if effort:
            btxt = re.sub(r"(?m)^- Effort: standard ", f"- Effort: {effort} ", btxt)
            if effort == "quick":
                rev = proj / "REVIEW.md"
                rev.write_text(rev.read_text(encoding="utf-8") + f"\n> **Effort: quick**（{today}，建项目时选定）：按 CLAUDE.md\"努力程度\"，人工关卡豁免，直接出片；人点名要拍板的事照样停（导演模式）；需求有歧义时最多问 1 个问题。\n", encoding="utf-8")
        if vtype in ("math", "paper", "long", "recap"):
            btxt = re.sub(r"(?m)^- Pace: normal ", "- Pace: relaxed ", btxt)
        elif vtype == "meme":
            btxt = re.sub(r"(?m)^- Pace: normal ", "- Pace: brisk ", btxt)
        brief_p.write_text(btxt, encoding="utf-8")

        for s in styles:
            _attach_style(proj, s, out=out)
        if fromdir:
            sr = _run([sys.executable, str(ROOT / "tools" / "series.py"), "carry", str(fromdir), str(proj), "--given", ",".join(given_list)], capture=True)
            if sr.returncode != 0:
                if sr.stderr:
                    print(sr.stderr.rstrip("\n"), file=sys.stderr)
                raise RuntimeError("series carry failed")
            fromsaid = sr.stdout.strip()
        if _run([sys.executable, str(ROOT / "tools" / "identity.py"), str(proj)], capture=True).returncode != 0:
            print(f"{WA} no .ovh/project.json was written: bin/vh projects --assign gives {_rel(proj)} its id", file=sys.stderr)

        m_eff = re.search(r"(?m)^- Effort: ([a-z]+)", brief_p.read_text(encoding="utf-8"))
        eff = m_eff.group(1) if m_eff else (effort or "standard")
        payload = None
        if want_json:
            st_r = _run([sys.executable, str(ROOT / "tools" / "status.py"), str(proj), "--json"], capture=True)
            if st_r.returncode != 0:
                detail = (st_r.stderr or st_r.stdout or f"exit {st_r.returncode}").strip()
                raise RuntimeError(f"status check failed: {detail}")
            try:
                st = json.loads(st_r.stdout)
                proj_id = st["project"]["id"]
                next_step = st["next_step"]
            except (ValueError, KeyError, TypeError) as ve:
                raise RuntimeError(f"status check returned invalid payload: {ve}") from ve
            own = {"short": "hyperframes", "promo": "hyperframes", "data": "hyperframes", "meme": "hyperframes",
                   "edit": "hyperframes", "math": "manim", "paper": "manim", "handdrawn": "ClaudeAnimationBase", "mv": "ClaudeAnimationBase"}
            payload = {
                "version": 1, "project": activity._text(str(proj)), "id": proj_id, "type": vtype,
                "doc": f"video-types/{doc}.md", "effort": eff, "lang": lang or "zh",
                "frame": wh or None, "watch": watch, "resolution": outres or "1080p",
                "engine": engine or own.get(vtype),
                "scaffold": {"ok": not todo, "finish": todo or None, "skipped": bool(noinst and todo)},
                "next": next_step,
            }
        created = False   # finalized: do not remove on exit
    except BaseException as exc:
        if created and proj.exists():
            shutil.rmtree(proj, ignore_errors=True)
            if proj.exists():
                print(f"{WA} could not fully remove the unfinished {_rel(proj)}", file=sys.stderr)
            else:
                print(f"{NO} removed the unfinished {_rel(proj)}", file=sys.stderr)
        act.log = None
        act.run_id = None
        if isinstance(exc, Exception):
            return _fail("failed", f"bin/vh new failed: {exc}", rc=1)
        raise

    left = "its engine left for later (--no-install)" if noinst else "the scaffold did not finish"
    act.summary = f"created {proj.name} · {vtype} · {eff}" + (f" · {left}" if todo else "")
    act.begin(proj, "new", typed, t0=t0)

    if todo and noinst:
        print(f"{OK} created {_rel(proj)} without its engine (--no-install); with the network, this installs it: {todo}", file=out)
    elif todo:
        print(f"{NO} created {_rel(proj)}, but its engine's scaffold did not finish; this finishes it: {todo}", file=out)
    else:
        print(f"{OK} created {_rel(proj)}", file=out)
    print(f"   type doc : video-types/{doc}.md", file=out)
    if wh:
        fdesc = f"{aspect}, {res}" if frameh else res
        print(f"   frame    : {wh}{f' ({fdesc})' if fdesc else ''}", file=out)
    if vtype == "recap" and res != "landscape":
        print(f"              its pages stay 16:9, and the film goes through edit.json at {wh} (video-types/11-photo-recap.md)", file=out)
    print(f"   watch on : {watch} · {outres or '1080p'}  (text-size floor and readability check: playbook/03 §4)", file=out)
    if styles:
        print(f"   style ref: {', '.join(f'styles/{s}' for s in styles)} (copies in style-refs/; references, not rules: note in DECISIONS.md what each lends)", file=out)
    if fromdir:
        extra_s = "" if style else ", style"
        extra_m = "" if style else " STYLE.md,"
        print(f"   from     : {_rel(fromdir)}: its BRIEF's spec (not its length, budget, effort or director){extra_s}, outline skeleton,{extra_m} recipes and sound (series.json); the content left behind", file=out)
    if fromsaid:
        print(fromsaid, file=out)
    print(f"   effort   : {eff}  (bin/vh effort {eff} shows what that means)", file=out)
    print(f"   review in: {lang or 'zh'}  (the review pages' language: --lang en for an English-speaking user)", file=out)
    if todo and noinst:
        print(f"   engine   : not installed (--no-install): {todo} with the network, before the scenes; bin/vh status names it there", file=out)
    elif todo:
        print(f"   first    : {todo}", file=out)
    if want_json:
        print(json.dumps(payload, ensure_ascii=False, indent=1))
    return 1 if (todo and not noinst) else 0


def cmd_check(args, _act):
    u = "usage: bin/vh check <video | project> [--allow t,t…] [--against <reference.mp4>] [--json]"
    if not args:
        _usage("check", sys.stderr)
        return 2
    if args[0].startswith("-"):
        return _fail("usage", f"bin/vh check: unknown option {args[0]} ({u})")
    v = args[0]
    allow = against = ""
    want_json = False
    i = 1
    while i < len(args):
        a = args[i]
        if a == "--allow":
            if i + 1 >= len(args):
                return _fail("usage", "bin/vh check: --allow needs the seconds of designed flashes, comma-separated (e.g. 1.0,3.2 or 12-15)")
            allow, i = args[i + 1], i + 2
        elif a.startswith("--allow="):
            allow, i = a[len("--allow="):], i + 1
        elif a == "--against":
            if i + 1 >= len(args):
                return _fail("usage", "bin/vh check: --against needs the reference video (the approved 1080p cut)")
            against, i = args[i + 1], i + 2
        elif a.startswith("--against="):
            against, i = a[len("--against="):], i + 1
        elif a == "--json":
            want_json, i = True, i + 1
        else:
            return _fail("usage", f"bin/vh check: unknown option {a} ({u})")
    if against and not os.path.isfile(against):
        return _fail("not_found", f"bin/vh check: no reference video at {against}")
    if not os.path.isfile(v):
        vp, err = _project_dir(v)
        if vp and (vp / "BRIEF.md").is_file():
            fs_enc = "utf-8" if sys.platform == "win32" else sys.getfilesystemencoding()
            fs_err = "replace" if sys.platform == "win32" else "surrogateescape"
            pr = _run([sys.executable, str(ROOT / "tools" / "proxy.py"), "film", str(vp)],
                      capture=True, encoding=fs_enc, errors=fs_err)
            if pr.returncode != 0:
                msg = (pr.stderr or pr.stdout or "").strip()
                return _fail("not_found", msg or f"bin/vh check: no film in {vp}")
            v = pr.stdout.strip()
        elif os.path.isdir(v):
            return _fail("no_project", f"bin/vh check: {v} is a folder with no BRIEF.md: give a video, or a project")
        elif err and "several projects match" in err:
            return _fail("no_project", f"bin/vh check: {err}")
        else:
            return _fail("not_found", f"bin/vh check: no such video: {v}")

    out = sys.stderr if want_json else sys.stdout
    ffprobe = platform_env.which("ffprobe")
    ffmpeg = platform_env.which("ffmpeg")
    if not ffprobe or not ffmpeg:
        return _fail("missing_tool", f"{NO} bin/vh check needs ffmpeg and ffprobe (bin/vh doctor)", rc=1)
    ck_env = {"OVH_FFMPEG": ffmpeg, "OVH_FFPROBE": ffprobe}

    fail = False
    iso_rc = 0
    jdir = None
    try:
        jdir = tempfile.mkdtemp(prefix="vh-check-")
    except OSError as e:
        print(f"{WA} bin/vh check: no scratch folder ({e}): the checks run, but no record is made", file=sys.stderr)
    J = Path(jdir) if jdir else None
    try:
        def ck_note(fname, line):
            if J is None:
                return
            with contextlib.suppress(OSError):
                with open(J / fname, "a", encoding="utf-8") as fh:
                    fh.write(line + "\n")

        if J is not None:
            with contextlib.suppress(OSError):
                st = os.stat(v)
                (J / "film.txt").write_text(f"{st.st_size} {st.st_mtime_ns}\n", encoding="utf-8")

        r_probe = _run([ffprobe, "-v", "error", "-show_entries", "format=duration:stream=codec_type,codec_name,width,height,r_frame_rate", "-of", "compact", v], capture=True)
        if r_probe.returncode != 0:
            if want_json:
                print(json.dumps({"version": 1, "tool": "bin/vh check", "video": activity._text(v), "exit": 1, "verdict": "fail", "error": "ffprobe cannot read it"}, ensure_ascii=False))
            else:
                if r_probe.stderr:
                    print(r_probe.stderr.rstrip("\n"), file=sys.stderr)
            activity.note(f"ffprobe cannot read {v}", level="error", code="failed")
            return r_probe.returncode
        if r_probe.stdout:
            print(r_probe.stdout.rstrip("\n"), file=out)

        has_video = bool(_run([ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_type", "-of", "csv=p=0", v], capture=True).stdout.strip())
        has_audio = bool(_run([ffprobe, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=codec_type", "-of", "csv=p=0", v], capture=True).stdout.strip())
        if has_video:
            sp_args = [sys.executable, str(ROOT / "tools" / "speccheck.py"), v] + (["--json", str(J / "spec.json")] if J else [])
            r_spec = _run(sp_args, env=ck_env, capture=True)
            spec = (r_spec.stdout or "").strip()
            if r_spec.returncode == 0:
                mark = WA if "\nWARN " in spec else OK
                print(f"{mark} {spec}", file=out)
            elif r_spec.returncode == 1:
                fail = True
                print(f"{NO} {spec}", file=out)
                print("   the render does not match the BRIEF: fix the render. Change the BRIEF's Output or Resolution line only when the spec itself changed", file=out)
            else:
                if r_spec.stderr:
                    print(r_spec.stderr.rstrip("\n"), file=sys.stderr)
                print(f"{WA} spec check failed (error above)", file=out)
                ck_note("skipped.txt", "spec\tthe spec check failed")

        gp = _project_of(v)
        if gp:
            gt_args = [sys.executable, str(ROOT / "tools" / "gatecheck.py"), str(gp), "--for", "check", "--film", v]
            if J:
                gt_args += ["--spec", str(J / "spec.json"), "--json", str(J / "gate.json")]
            r_gate = _run(gt_args, env=ck_env, capture=True)
            gr = ((r_gate.stdout or "") + (r_gate.stderr or "")).strip()
            if r_gate.returncode == 0:
                if "no gates" not in gr and "not checked" not in gr and gr:
                    print(f"{OK} {gr}", file=out)
            elif r_gate.returncode == 1 and gr.startswith("gate record"):
                fail = True
                lines = gr.splitlines()
                print(f"{NO} {lines[0]}", file=out)
                for ln in lines[1:]:
                    print(ln, file=out)
            else:
                print(f"{WA} gate record check failed: {gr}", file=out)
                ck_note("skipped.txt", "gate\tthe gate record check failed")

            tpl_args = [sys.executable, str(ROOT / "tools" / "templatecheck.py"), str(gp), "--film", v] + (["--json", str(J / "template.json")] if J else [])
            r_tpl = _run(tpl_args, env=ck_env, capture=True)
            tp = ((r_tpl.stdout or "") + (r_tpl.stderr or "")).strip()
            if r_tpl.returncode == 1:
                fail = True
                for ln in tp.splitlines():
                    print(f"{NO} template: {ln}", file=out)
            elif r_tpl.returncode != 0:
                print(f"{WA} template check failed: {tp}", file=out)
                ck_note("skipped.txt", "template\tthe template check failed")

        ed_args = [sys.executable, str(ROOT / "tools" / "edit.py"), "_film", v] + (["--json", str(J / "edit.json")] if J else [])
        r_ed = _run(ed_args, env=ck_env, capture=True)
        ed = ((r_ed.stdout or "") + (r_ed.stderr or "")).strip()
        if r_ed.returncode == 0 and ed:
            lines = ed.splitlines()
            print(f"{OK} {lines[0]}", file=out)
            for ln in lines[1:]:
                print(ln, file=out)
        elif r_ed.returncode == 1:
            fail = True
            lines = ed.splitlines()
            if lines:
                print(f"{NO} {lines[0]}", file=out)
                for ln in lines[1:]:
                    print(ln, file=out)
        elif r_ed.returncode != 0:
            print(f"{WA} edit list check failed: {ed}", file=out)
            ck_note("skipped.txt", "edit\tthe edit list check failed")

        det_cmd = [ffmpeg, "-xerror", "-err_detect", "explode", "-i", v, "-map", "0:v?", "-map", "0:a?"]
        if has_video:
            det_cmd += ["-vf", "blackdetect=d=0.3,freezedetect=d=3"]
        if has_audio:
            det_cmd += ["-af", "silencedetect=d=3"]
        det_cmd += ["-f", "null", "-"]
        r_det = _run(det_cmd, capture=True)
        det_lines = []
        for ln in (r_det.stderr or "").splitlines():
            if any(tok in ln for tok in ("black_", "freeze_", "silence_")):
                det_lines.append(re.sub(r".*\] ", "", ln))
        hits = "\n".join(det_lines)
        if J is not None:
            (J / "detect.txt").write_text(hits + ("\n" if hits else ""), encoding="utf-8")
        if r_det.returncode != 0:
            fail = True
            print(f"{NO} ffmpeg could not decode {activity._text(v)} (exit {r_det.returncode})", file=out)
            ck_note("errors.txt", f"check.decode\tfail\tffmpeg could not decode the video (exit {r_det.returncode})")
        elif not hits:
            print(f"{OK} no black/freeze/silence segments over threshold", file=out)
        else:
            r_dl = subprocess.run([sys.executable, str(ROOT / "tools" / "checkrec.py"), "--detect-lines"],
                                  input=hits + "\n", capture_output=True, text=True, encoding="utf-8", errors="replace", env=_child_env(ck_env))
            spans = r_dl.stdout.strip() if r_dl.returncode == 0 and r_dl.stdout.strip() else hits
            for ln in spans.splitlines():
                print(f"{WA} {ln}", file=out)

        uv = platform_env.which("uv")
        py_np = [uv, "run", "-q", "--no-project", "--with", "numpy", "python"] if uv else None
        if py_np is None and _run([sys.executable, "-c", "import numpy"], capture=True).returncode == 0:
            py_np = [sys.executable]
        if has_video:
            if not py_np:
                print(f"{WA} isolated-frame scan skipped: it needs numpy (install uv)", file=out)
                ck_note("skipped.txt", "iso\tit needs numpy (install uv)")
            else:
                ia = [v, "--motion"]
                if J:
                    ia += ["--json", str(J / "iso.json"), "--black", str(J / "detect.txt")]
                if allow:
                    ia += ["--allow", allow]
                if gp:
                    ia += ["--confirmed", str(gp / "confirmed.json")]
                r_iso = _run([*py_np, str(ROOT / "tools" / "isoframes.py"), *ia], env=ck_env, capture=True)
                iso_rc = r_iso.returncode
                if iso_rc in (130, -getattr(signal, "SIGINT", 2)):
                    raise KeyboardInterrupt
                iso_out = (r_iso.stdout or "").strip()
                if r_iso.stderr and iso_rc != 0:
                    print(r_iso.stderr.rstrip("\n"), file=sys.stderr)
                iso_fmt = []
                for ln in iso_out.splitlines():
                    if re.match(r"^  (?:static|cuts|ending|periodic|note):", ln):
                        iso_fmt.append(f"{WA} {ln[2:]}")
                    elif re.match(r"^  opening: .*, under [0-9]", ln):
                        iso_fmt.append(f"{WA} {ln[2:]}")
                    else:
                        iso_fmt.append(ln)
                iso_text = "\n".join(iso_fmt)
                if iso_rc == 0:
                    print(f"{OK} {iso_text}", file=out)
                elif iso_rc == 1 and re.match(r"^[0-9]+ isolated frame", iso_text):
                    print(f"{NO} {iso_text}", file=out)
                    print("   a flash you designed (a flash frame, a flicker) is listed too: confirm it in the project's confirmed.json (the confirm? line", file=out)
                    print("   above, with why and evidence), or declare it for this run only with --allow <s,s>. Otherwise snapshot", file=out)
                    print("   that time (HyperFrames: npx hyperframes snapshot --at <s> --describe false) and compare it with the mp4's frame", file=out)
                    print("   (ffmpeg -ss <s> -i <video> -frames:v 1 f.png).", file=out)
                    print("   A bad snapshot: the scene itself jumps there. A clean one: the render's capture glitched; for HyperFrames, re-render", file=out)
                    print("   with --no-browser-gpu --experimental-fast-capture=false and scan again (playbook/02-verification.md, 静默失败)", file=out)
                elif iso_rc == 3:
                    iso_rc = 1
                    print(f"{NO} isolated-frame scan: bad --allow or confirmed.json (error above); nothing was declared or confirmed", file=out)
                    ck_note("errors.txt", "check.iso\tfail\tthe isolated-frame scan did not run: a bad --allow or confirmed.json, so nothing was declared or confirmed")
                elif iso_rc == 2 and "could not decode" in (r_iso.stderr or ""):
                    iso_rc = 1
                    print(f"{NO} isolated-frame scan: video could not be decoded (error above)", file=out)
                    ck_note("errors.txt", "check.iso\tfail\tffmpeg could not decode the video during isolated-frame scan")
                else:
                    iso_rc = 2
                    print(f"{WA} isolated-frame scan failed (error above)", file=out)
                    ck_note("skipped.txt", "iso\tthe scan failed")

        sub_args = [sys.executable, str(ROOT / "tools" / "subcheck.py"), v] + (["--json", str(J / "subs.json")] if J else [])
        r_sub = _run(sub_args, env=ck_env, capture=True)
        sub = ((r_sub.stdout or "") + (r_sub.stderr or "")).strip()
        if r_sub.returncode == 0:
            if sub and not sub.startswith("subtitles: none"):
                for ln in sub.splitlines():
                    print(f"{OK} {ln}" if ln.startswith("subtitles") else ln, file=out)
        elif r_sub.returncode == 1 and sub.startswith("subtitles"):
            for ln in sub.splitlines():
                if ln.startswith("subtitles") and "shorter than" in ln:
                    print(f"{WA} {ln}", file=out)
                elif ln.startswith("subtitles · ") and "long enough" in ln:
                    print(f"{OK} {ln}", file=out)
                else:
                    print(ln, file=out)
        else:
            print(f"{WA} subtitle check failed: {sub}", file=out)
            ck_note("skipped.txt", "subtitles\tthe subtitle check failed")

        if gp:
            cs_args = [sys.executable, str(ROOT / "tools" / "audio" / "capstate.py"), str(gp)] + (["--json", str(J / "captions.json")] if J else [])
            r_cs = _run(cs_args, env=ck_env, capture=True)
            cs = ((r_cs.stdout or "") + (r_cs.stderr or "")).strip()
            if r_cs.returncode == 0 and cs:
                print(f"{WA} {cs}", file=out)
            elif r_cs.returncode != 0:
                print(f"{WA} captions check failed: {cs}", file=out)
                ck_note("skipped.txt", "captions\tthe captions check failed")

        col = _run([ffprobe, "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=pix_fmt,color_range,color_space,color_transfer,color_primaries",
                    "-of", "csv=p=0", v], capture=True).stdout.strip()
        if J is not None:
            (J / "colour.txt").write_text(col + ("\n" if col else ""), encoding="utf-8")
        if col == "yuv420p,tv,bt709,bt709,bt709":
            print(f"{OK} colour: yuv420p, limited range, BT.709 with all four tags", file=out)
        elif col:
            print(f"{WA} colour: {col} (pix_fmt,range,matrix,transfer,primaries); deliver yuv420p, tv, bt709 ×3 — re-encode with the command in playbook/02-verification.md (色彩标签)", file=out)

        ld_args = [sys.executable, str(ROOT / "tools" / "loudcheck.py"), v] + (["--json", str(J / "loud.json")] if J else [])
        if gp:
            ld_args += ["--project", str(gp)]
        r_ld = _run(ld_args, env=ck_env, capture=True)
        ld = ((r_ld.stdout or "") + (r_ld.stderr or "")).strip()
        if r_ld.returncode == 0:
            if "no sound" not in ld and ld:
                if ld.startswith("WARN "):
                    lines = ld[5:].splitlines()
                    print(f"{WA} {lines[0]}", file=out)
                    for ln in lines[1:]:
                        print(ln, file=out)
                else:
                    print(f"{OK} {ld}", file=out)
        else:
            print(f"{WA} loudness check failed: {ld}", file=out)
            ck_note("skipped.txt", "loudness\tthe loudness check failed")

        if gp and (gp / "PACKAGING.md").is_file():
            pk_args = [sys.executable, str(ROOT / "tools" / "packcheck.py"), str(gp / "PACKAGING.md")] + (["--json", str(J / "pack.json")] if J else [])
            r_pk = _run(pk_args, env=ck_env, capture=True)
            pk = ((r_pk.stdout or "") + (r_pk.stderr or "")).strip()
            if r_pk.returncode == 0:
                if "no 发布文案" in pk:
                    for ln in pk.splitlines():
                        if ln.startswith("  !"):
                            print(ln, file=out)
                else:
                    for ln in pk.splitlines():
                        print(f"{OK} {ln}" if ln.startswith("packaging") else ln, file=out)
            elif r_pk.returncode == 1:
                print(f"{WA} the publishing copy in PACKAGING.md is over a platform's limit (playbook/10, 发布文案的长度):", file=out)
                for ln in pk.splitlines():
                    print(f"   {ln}", file=out)
            else:
                print(f"{WA} packaging check failed: {pk}", file=out)
                ck_note("skipped.txt", "packaging\tthe packaging check failed")

        if against:
            if not py_np:
                fail = True
                print(f"{NO} --against needs numpy (install uv)", file=out)
                ck_note("errors.txt", "check.scale\tfail\t--against needs numpy (install uv)")
            else:
                sc_args = [*py_np, str(ROOT / "tools" / "scalecheck.py"), v, against, "--sheet", str(Path(v).parent / "check")]
                if J:
                    sc_args += ["--json", str(J / "scale.json")]
                r_sc = _run(sc_args, env=ck_env, capture=True)
                if r_sc.returncode in (130, -getattr(signal, "SIGINT", 2)):
                    raise KeyboardInterrupt
                sc = (r_sc.stdout or "").strip()
                if r_sc.stderr and r_sc.returncode != 0:
                    print(r_sc.stderr.rstrip("\n"), file=sys.stderr)
                if r_sc.returncode == 0:
                    print(f"{WA if 'WARN ' in sc else OK} {sc}", file=out)
                elif r_sc.returncode == 1 and "the picture differs" in sc:
                    fail = True
                    print(f"{NO} {sc}", file=out)
                    print("   the two renders differ for half a second or more: look at the comparison images above. A label or panel at twice the", file=out)
                    print("   size or shifted is code reading canvas or image pixel sizes at devicePixelRatio 2 (engines/README.md, 出 4K)", file=out)
                elif r_sc.returncode == 1 and "FAIL " in sc:
                    fail = True
                    print(f"{NO} {sc}", file=out)
                else:
                    fail = True
                    print(f"{NO} scale check failed (error above)", file=out)
                    ck_note("errors.txt", "check.scale\tfail\tthe scale check failed")

        status = 1 if (iso_rc == 1 or fail) else 0
        verdict = "pass" if status == 0 else "fail"
        if J is None:
            if want_json:
                print(json.dumps({"version": 1, "tool": "bin/vh check", "exit": status, "verdict": verdict,
                                  "error": "no scratch folder (mkdtemp failed): no record was made"}, ensure_ascii=False))
        else:
            ra = [v, "--dir", str(J), "--exit", str(status)]
            if allow:
                ra += ["--allow", allow]
            if against:
                ra += ["--against", against]
            if want_json:
                r_rec = _run([sys.executable, str(ROOT / "tools" / "checkrec.py"), *ra, "--print", "--remedies"], env=ck_env, capture=True)
                if r_rec.returncode == 0 and r_rec.stdout.strip():
                    sys.stdout.write(r_rec.stdout)
                    if r_rec.stderr:
                        sys.stderr.write(r_rec.stderr)
                else:
                    print(json.dumps({"version": 1, "tool": "bin/vh check", "exit": status, "verdict": verdict, "error": "the record could not be made"}, ensure_ascii=False))
            else:
                _run_py("tools/checkrec.py", [*ra, "--remedies"], env=ck_env)
        return status
    finally:
        if jdir:
            shutil.rmtree(jdir, ignore_errors=True)


def cmd_film_tool(tool, args, act):
    if not args:
        _usage(tool, sys.stderr)
        return 2
    if tool == "render" and not any(a in ("-h", "--help", "--range", "--frames") or a.startswith(("--range=", "--frames=")) for a in args):
        r = _run([sys.executable, str(ROOT / "tools" / "gatecheck.py"), _arg_dir(args), "--for", "render"], capture=True)
        if r.returncode == 1:
            lines = ((r.stdout or "") + (r.stderr or "")).strip().splitlines()
            if lines:
                print(f"{NO} {lines[0]}", file=sys.stderr)
                for ln in lines[1:]:
                    print(ln, file=sys.stderr)
            print("   (a part of the film renders before that: --range a:b)", file=sys.stderr)
            act.summary = "refused: no record of gate ① (REVIEW.md)"
            return 1
    b, err = _film_browser(tool, _arg_dir(args))
    if not b:
        return _fail("missing_tool", err)
    return _run_node(f"tools/film/{tool}.mjs", ["--browser", b, *args])


def cmd_textcheck(args, _act):
    if not args:
        _usage("textcheck", sys.stderr)
        return 2
    b = os.environ.get("CHROME_PATH") or ""
    if not b or not os.path.isfile(b):
        d = _arg_dir(args)
        b, err = _film_browser("textcheck", d)
        if not b:
            return _fail("missing_tool", err)
        if not _hf_chrome(d):
            print(f"{WA} not the chrome-headless-shell hyperframes render uses for this project, so text can lay out a little differently in the film ({_chrome_hint(d)} fetches it)", file=sys.stderr)
    return _run_node("tools/textcheck/textcheck.mjs", ["--browser", b, *args])


def cmd_readcheck(args, _act):
    b, _ = _film_browser("readcheck", _arg_dir(args))
    return _run_py("tools/readcheck.py", ["--browser", b or "", *args])


def cmd_fonts(args, act):
    if not args:
        _usage("fonts", sys.stderr)
        return 2
    if args[0] == "check":
        return cmd_film_tool("fonts", args[1:], act)
    if args[0] in ("list", "subset"):
        if not platform_env.which("uv"):
            print(f"{NO} bin/vh fonts {args[0]} needs uv (it brings fontTools): bin/vh doctor says how to install it", file=sys.stderr)
            return 2
        return _run_uv(["fonttools", "brotli"], "tools/fonts.py", args)
    _usage("fonts", sys.stderr)
    return 2


def _first_use(kinds):
    """Show first-download notice on Apple Silicon when packages are not yet cached; returns quiet bool."""
    if not kinds or not _is_darwin_arm64() or not platform_env.which("uv"):
        return True
    missing = []
    for k in kinds:
        r = _run([sys.executable, str(ROOT / "tools" / "audio" / "firstuse.py"), "--package", k], capture=True)
        pk = r.stdout.strip() if r.returncode == 0 else ""
        if not pk:
            continue
        if _run([platform_env.which("uv"), "run", "-q", "--no-project", "--offline", "--with", pk, "python", "-c", ""], capture=True).returncode != 0:
            missing.append(k)
    fu_args = [",".join(kinds)]
    if missing:
        fu_args += ["--packages-missing", ",".join(missing)]
    _run_py("tools/audio/firstuse.py", fu_args)
    return not missing


def _tts_provider_deps(prov):
    r = _run([sys.executable, str(ROOT / "tools" / "audio" / "tts.py"), "--provider-deps", prov], capture=True)
    return r.stdout.split() if r.returncode == 0 and r.stdout.strip() else []


def _tts_resume_provider(proj, explicit_lang):
    argv = [sys.executable, str(ROOT / "tools" / "audio" / "tts.py"), "--resume-provider", str(proj)]
    if explicit_lang:
        argv.append(explicit_lang)
    r = _run(argv, capture=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def cmd_tts(args, _act):
    if not args:
        _usage("tts", sys.stderr)
        return 2
    if args == ["--default-provider"]:
        return _run_py("tools/audio/tts.py", ["--default-provider"])
    proj = args[0]
    if not os.path.isdir(proj):
        print(f"{NO} bin/vh tts: no such project: {proj}", file=sys.stderr)
        return 2
    rest = list(args[1:])
    pos = []
    while rest and len(pos) < 4 and not rest[0].startswith("--"):
        pos.append(rest.pop(0))
    pos_prov = pos[0] if len(pos) > 0 else ""
    voice = pos[1] if len(pos) > 1 else ""
    lang = pos[2] if len(pos) > 2 else ""
    instruct = pos[3] if len(pos) > 3 else ""
    flag_prov = ""
    flag_lang = ""
    is_resume = False
    extra_pkgs, kinds = [], []
    prev = ""
    for a in rest:
        if prev == "--provider":
            flag_prov = a
        elif a.startswith("--provider="):
            flag_prov = a.split("=", 1)[1]
        if prev == "--lang":
            flag_lang = a
        elif a.startswith("--lang="):
            flag_lang = a.split("=", 1)[1]
        if a == "--resume":
            is_resume = True
        if a == "--candidates" or a.startswith("--candidates="):
            extra_pkgs.append("numpy")
        if a == "--align=local" or (prev == "--align" and a == "local"):
            extra_pkgs.append("mlx-whisper")
            kinds.append("whisper")
        prev = a
    voice = "" if voice == "-" else voice
    lang = "" if lang == "-" else lang
    instruct = "" if instruct == "-" else instruct
    dep_prov = flag_prov or pos_prov
    if not dep_prov and is_resume:
        dep_prov = _tts_resume_provider(proj, flag_lang or lang)
    if not dep_prov:
        dep_prov = _run([sys.executable, str(ROOT / "tools" / "audio" / "tts.py"), "--default-provider"], capture=True).stdout.strip()
    if not (Path(proj) / "audio" / "script.txt").is_file():
        return _run_py("tools/audio/tts.py", [proj] + (["--provider", dep_prov] if dep_prov else []))
    pkgs = _tts_provider_deps(dep_prov) + extra_pkgs
    if dep_prov == "qwen":
        kinds.append("qwen")
    quiet = _first_use(kinds)
    targs = [proj]
    if pos_prov:
        targs += ["--provider", pos_prov]
    if lang:
        targs += ["--lang", lang]
    if voice:
        targs += ["--voice", voice]
    if instruct:
        targs += ["--instruct", instruct]
    targs += rest
    return _run_uv(pkgs, "tools/audio/tts.py", targs, quiet=quiet)


def cmd_voices(args, _act):
    if not args:
        args = ["list"]
    if args[0] != "audition":
        return _run_py("tools/audio/tts.py", ["voices", *args])
    prov = "gemini"
    pkgs = ["numpy"]
    kinds = []
    prev = ""
    for a in args:
        if prev == "--provider":
            prov = a
        elif a.startswith("--provider="):
            prov = a.split("=", 1)[1]
        if a == "--align=local" or (prev == "--align" and a == "local"):
            pkgs.append("mlx-whisper")
            kinds.append("whisper")
        prev = a
    pkgs.extend(_tts_provider_deps(prov))
    if prov == "qwen":
        kinds.append("qwen")
    quiet = _first_use(kinds)
    return _run_uv(pkgs, "tools/audio/tts.py", ["voices", *args], quiet=quiet)


def cmd_pace(args, _act):
    pkgs, kinds = ["numpy"], []
    prev = ""
    for a in args:
        if a in ("--align=whisper", "--align=local") or (prev == "--align" and a in ("whisper", "local")):
            pkgs.append("mlx-whisper")
            kinds = ["whisper"]
        prev = a
    quiet = _first_use(kinds)
    return _run_uv(pkgs, "tools/audio/pace.py", args, quiet=quiet)


def cmd_captions(args, _act):
    u = "usage: bin/vh captions <project> [zh|en] [zh-max] [--en-max 42] [--cards] [--cps 9] [--media-end S] [--skip-lint]"
    if any(x in ("-h", "--help") for x in args):
        return _usage("captions")
    if not args:
        _usage("captions", sys.stderr)
        return 2
    proj = args[0]
    pos, end = [], []
    i = 1
    while i < len(args):
        a = args[i]
        if a in ("--media-end", "--cps", "--en-max"):
            if i + 1 >= len(args):
                print(f"bin/vh captions: {a} needs a value ({u})", file=sys.stderr)
                return 2
            end += [a, args[i + 1]]
            i += 2
        elif a in ("--skip-lint", "--cards"):
            end.append(a)
            i += 1
        elif a.startswith("-"):
            print(f"bin/vh captions: unknown option {a} ({u})", file=sys.stderr)
            return 2
        else:
            pos.append(a)
            i += 1
    if not os.path.isdir(proj):
        print(f"bin/vh captions: no such project: {proj}", file=sys.stderr)
        return 2
    lang = pos[0] if len(pos) > 0 else ""
    zh_max = pos[1] if len(pos) > 1 else ""
    tl = Path(proj) / "audio" / f"timeline{'.' + lang if lang else ''}.json"
    if not tl.is_file() and not (Path(proj) / "edit.json").is_file():
        print(f"bin/vh captions: no timeline at {tl} (bin/vh tts makes it)", file=sys.stderr)
        return 2
    cargs = [proj]
    if lang:
        cargs += ["--lang", lang]
    if zh_max:
        cargs += ["--zh-max", zh_max]
    cargs += end
    uv = platform_env.which("uv")
    if uv:
        if _run([uv, "run", "-q", "--no-project", "--offline", "--with", "jieba", "python", "-c", "import jieba"], capture=True).returncode == 0:
            return _run_uv(["jieba"], "tools/audio/captions.py", cargs, offline=True, env={"PYTHONWARNINGS": "ignore"})
        if _run([uv, "run", "-q", "--no-project", "--with", "jieba", "python", "-c", "import jieba"],
                capture=True, env={"UV_HTTP_TIMEOUT": "8", "UV_HTTP_RETRIES": "0"}).returncode == 0:
            return _run_uv(["jieba"], "tools/audio/captions.py", cargs, offline=True, env={"PYTHONWARNINGS": "ignore"})
    return _run_py("tools/audio/captions.py", cargs, env={"PYTHONWARNINGS": "ignore"})


def cmd_sheet(args, _act):
    if not args:
        _usage("sheet", sys.stderr)
        return 2
    gray = False
    pos = []
    for a in args:
        if a == "--gray":
            gray = True
        elif a.startswith("-"):
            print(f"{NO} bin/vh sheet takes one option, --gray ({a}): cols, fps and out go by position", file=sys.stderr)
            _usage("sheet", sys.stderr)
            return 2
        else:
            pos.append(a)
    if not pos:
        _usage("sheet", sys.stderr)
        return 2
    if len(pos) >= 2 and not pos[1].isdigit():
        print(f"{NO} bin/vh sheet: cols is a whole number, not {pos[1]}", file=sys.stderr)
        _usage("sheet", sys.stderr)
        return 2
    v = Path(pos[0])
    cols = pos[1] if len(pos) >= 2 else "6"
    fps = pos[2] if len(pos) >= 3 else "1"
    tag = "sheet-gray" if gray else "sheet"
    env = {"VH_SHEET_GRAY": "1" if gray else ""}
    stamp = datetime.datetime.now().strftime("%H%M%S")
    if v.is_dir():
        if not platform_env.which("uv"):
            print(f"{NO} bin/vh sheet: a folder of pictures needs uv (pillow)", file=sys.stderr)
            return 2
        base = _project_of(v) or v.resolve()
        out = Path(pos[3]) if len(pos) >= 4 else base / "out" / "check" / f"{v.stem}-{tag}-{stamp}.png"
        out.parent.mkdir(parents=True, exist_ok=True)
        return _run_uv(["pillow"], "tools/sheet.py", [str(v), str(out), pos[1] if len(pos) >= 2 else "5"], env=env)
    if not v.is_file():
        print(f"{NO} bin/vh sheet: no such video or folder: {v}", file=sys.stderr)
        return 2
    base = _project_of(v) or v.parent.resolve()
    out = Path(pos[3]) if len(pos) >= 4 else base / "out" / "check" / f"{v.stem}-{tag}-{stamp}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    why = "install uv"
    if platform_env.which("uv"):
        if _run_uv(["pillow"], "tools/sheet.py", [str(v), str(out), cols, fps], env=env) == 0:
            return 0
        why = "tools/sheet.py failed, error above"
    ffprobe, ffmpeg = platform_env.which("ffprobe"), platform_env.which("ffmpeg")
    if not ffprobe or not ffmpeg:
        print(f"{NO} no contact sheet written: ffmpeg/ffprobe not found ({why})", file=sys.stderr)
        return 1
    dur = float(_run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(v)], capture=True).stdout.strip() or 0)
    rows = max(1, math.ceil(dur * float(fps) / int(cols)))
    with contextlib.suppress(OSError):
        out.unlink()
    vf = f"fps={fps},scale=480:-1{',format=gray' if gray else ''},tile={cols}x{rows}"
    _run([ffmpeg, "-v", "error", "-y", "-i", str(v), "-vf", vf, "-frames:v", "1", str(out)])
    if not out.is_file() or out.stat().st_size == 0:
        print(f"{NO} no contact sheet written: the ffmpeg fallback produced no frame ({why})", file=sys.stderr)
        return 1
    print(f"{out} (no timestamps: {why})")
    return 0


def cmd_gif(args, _act):
    if not args:
        _usage("gif", sys.stderr)
        return 2
    v = Path(args[0])
    w = args[1] if len(args) > 1 else "640"
    fps = args[2] if len(args) > 2 else "15"
    if not v.is_file():
        print(f"{NO} bin/vh gif: no such video: {v}", file=sys.stderr)
        return 2
    ffmpeg = platform_env.which("ffmpeg")
    if not ffmpeg:
        print(f"{NO} bin/vh gif needs ffmpeg (bin/vh doctor)", file=sys.stderr)
        return 1
    out = v.with_suffix(".gif")
    vf = f"fps={fps},scale={w}:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4"
    r = _run([ffmpeg, "-v", "error", "-y", "-i", str(v), "-vf", vf, str(out)])
    if r.returncode != 0:
        return r.returncode
    sz = out.stat().st_size
    hsz = f"{sz / 1048576:.1f}M" if sz >= 1048576 else f"{sz / 1024:.0f}K"
    print(f"{hsz} {out}")
    return 0


def cmd_web(args, _act):
    if not args:
        _usage("web", sys.stderr)
        return 2
    env = {}
    if args[0] in ("fetch", "shot"):
        b, _ = _film_browser("web", args[1] if len(args) > 1 else "")
        if b:
            env["CHROME_PATH"] = b
    proc = subprocess.Popen([sys.executable, str(ROOT / "tools" / "web" / "web.py"), *args], env=_child_env(env), **_spawn_kwargs())
    cpgid = procutil.child_pgid(proc.pid)
    installed = []
    if sys.platform != "win32" and threading.current_thread() is threading.main_thread():
        def _fwd(signum, _frame):
            if signum == signal.SIGINT:
                raise KeyboardInterrupt
            raise _SignalExit(signum)
        for sname in ("SIGINT", "SIGTERM", "SIGHUP"):
            sig = getattr(signal, sname, None)
            if sig is not None and signal.getsignal(sig) != signal.SIG_IGN:
                prev = signal.getsignal(sig)
                signal.signal(sig, _fwd)
                installed.append((sig, prev))
    try:
        _wait_proc(proc, capture=False)
        return proc.returncode
    except KeyboardInterrupt:
        pre_kids = procutil.descendants_info(proc.pid) or []
        _stop_child(proc, getattr(signal, "CTRL_BREAK_EVENT" if sys.platform == "win32" else "SIGTERM", 2), wait_s=10, child_pgid=cpgid, pre_kids=pre_kids)
        raise
    except _CancelMarkExit:
        pre_kids = procutil.descendants_info(proc.pid) or []
        _stop_child(proc, getattr(signal, "CTRL_BREAK_EVENT", 2), wait_s=10, child_pgid=cpgid, pre_kids=pre_kids)
        raise
    except _SignalExit as e:
        pre_kids = procutil.descendants_info(proc.pid) or []
        _stop_child(proc, e.signum, wait_s=10, child_pgid=cpgid, pre_kids=pre_kids)
        raise
    finally:
        for sig, prev in installed:
            with contextlib.suppress(OSError, ValueError):
                signal.signal(sig, prev)


def cmd_settings(args, _act):
    if args[:1] == ["chrome"]:
        if len(args) > 2:
            print("usage: bin/vh settings chrome [project]", file=sys.stderr)
            return 2
        if os.environ.get("OVH_MIRROR") != "cn":
            print("the mirrors are not on (bin/vh settings mirror cn): HyperFrames downloads its own Chrome at the first render")
            return 0
        w = args[1] if len(args) == 2 else str(ROOT / "styles" / "_swatch")
        if not _hf_mods(w):
            hint = f"bin/vh hf-init {args[1]}, or " if len(args) == 2 else ""
            print(f"{WA} no HyperFrames installed for {args[1] if len(args) == 2 else 'styles/_swatch'} yet ({hint}cd {args[1] if len(args) == 2 else 'styles/_swatch'} && npm ci): nothing to fetch Chrome for", file=sys.stderr)
            return 1
        return 0 if _hf_chrome_mirror(w) else 1
    if args[:1] == ["keys"]:
        if args[1:2] in (["-h"], ["--help"]):
            return _run_py("tools/settings.py", ["-h"])
        return _run_py("tools/keys.py", ["settings", *args[1:]])
    rc = _run_py("tools/settings.py", args)
    if rc != 0:
        return rc
    no_chrome = any(a == "--no-chrome" and (i == 0 or args[i - 1] != "--why") for i, a in enumerate(args))
    if not no_chrome and args[:2] == ["mirror", "cn"] and (ROOT / "styles" / "_swatch" / "node_modules" / "hyperframes").is_dir():
        os.environ["OVH_MIRROR"] = "cn"
        _hf_chrome_mirror(ROOT / "styles" / "_swatch")
    return 0


def _swatch_deps(target):
    d = Path(target) if ("/" in target or "\\" in target) else (ROOT / "styles" / target)
    if (d / "swatch.py").is_file() and not (d / "swatch.js").is_file():
        return 0
    hf_bin = ROOT / "styles" / "_swatch" / "node_modules" / ".bin" / ("hyperframes.cmd" if sys.platform == "win32" else "hyperframes")
    if hf_bin.is_file() and (sys.platform == "win32" or os.access(hf_bin, os.X_OK)):
        return 0
    npm = platform_env.which("npm")
    if not npm:
        print(f"{NO} style swatch rendering needs npm (Node 22+): bin/vh doctor", file=sys.stderr)
        return 1
    return _run([npm, "ci", "--silent"], cwd=str(ROOT / "styles" / "_swatch")).returncode


def cmd_style(args, _act):
    sw = ROOT / "styles" / "_swatch"
    sub = args[0] if args else "list"
    rest = args[1:] if args else []
    if sub == "list":
        if rest[:1] in (["-h"], ["--help"]):
            print("usage: bin/vh style list [--family F] [--type NN] [--pace calm|medium|fast] [--aspect landscape|portrait|both] [--cost seconds|minutes|blender] [--source masterwork|community|own-film] [--json]")
            return 0
        return _run_py("tools/styles.py", ["list", *rest])
    if sub == "gallery":
        return _run_uv(["pillow"], "styles/_swatch/gallery.py", rest)
    if sub == "check":
        u = ("usage: bin/vh style check [<preset>…] [--meta] [--text] [--json]   metadata (family, video types, tags, card) and the swatch: length, size, loudness, budget, poster, preview, portrait, loop; --meta: metadata only; --text: text inside the safe frame (textcheck, readcheck)\n"
             "       bin/vh style check <preset> --determinism [workers_b=3] [--aspect portrait]   frames from 1 and N render workers must match (styles/_swatch/determinism.sh)")
        if any(x in ("-h", "--help") for x in rest):
            print(u)
            return 0
        if "--determinism" in rest:
            dargs = [x for x in rest if x != "--determinism"]
            if not dargs:
                print(u, file=sys.stderr)
                return 2
            if sys.platform == "win32":
                print(f"{NO} style check --determinism currently requires POSIX bash (styles/_swatch/determinism.sh)", file=sys.stderr)
                return 1
            rc = _swatch_deps(dargs[0])
            if rc != 0:
                return rc
            return _run([str(sw / "determinism.sh"), *dargs]).returncode
        if sys.platform == "win32" and "--text" in rest:
            print(f"{NO} style check --text currently requires POSIX bash (styles/_swatch/render.sh)", file=sys.stderr)
            return 1
        return _run_py("tools/styles.py", ["check", *rest])
    if sub == "register":
        u = "usage: bin/vh style register <preset>… [--dry-run]   its spec-2 swatch videos into tools/media.txt (release styles-media) and the upload commands; uploads nothing"
        if not rest or rest[0] in ("-h", "--help"):
            print(u, file=sys.stdout if rest else sys.stderr)
            return 0 if rest else 2
        return _run_py("tools/styles.py", ["register", *rest])
    if sub == "readme":
        if rest[:1] in (["-h"], ["--help"]):
            print("usage: bin/vh style readme [--check]   styles/README.md's tables from styles/families.json and the tokens.json files")
            return 0
        return _run_py("tools/styles.py", ["readme", *rest])
    if sub == "compare":
        if not rest:
            print("usage: bin/vh style compare a,b,c [--frame t] [--out file.png]", file=sys.stderr)
            return 2
        return _run_uv(["pillow"], "tools/style_compare.py", rest)
    if sub == "apply":
        u = "usage: bin/vh style apply <preset[,preset]> <project>   (bin/vh style list shows the presets)"
        if any(x in ("-h", "--help") for x in rest):
            print(u)
            return 0
        if len(rest) != 2:
            print(u, file=sys.stderr)
            return 2
        styles = _parse_styles(rest[0])
        if styles is None:
            subprocess.run([sys.executable, str(ROOT / "tools" / "styles.py"), "list"], stdout=sys.stderr, env=_child_env())
            return 2
        proj, err = _project_dir(rest[1])
        if not proj:
            print(err, file=sys.stderr)
            return 2
        if not ((proj / "BRIEF.md").is_file() and (proj / "STYLE.md").is_file()):
            print(f"{_rel(proj)} has no BRIEF.md and STYLE.md: not a bin/vh project", file=sys.stderr)
            return 2
        for s in styles:
            _attach_style(proj, s)
            print(f"{OK} styles/{s} attached to {_rel(proj)} as a reference (style-refs/{s}/, BRIEF Style refs, a DECISIONS line to fill in)")
        return 0
    if sys.platform == "win32":
        print(f"{NO} style swatch rendering currently requires styles/_swatch/render.sh (POSIX bash)", file=sys.stderr)
        return 1
    rc = _swatch_deps(args[0])
    if rc != 0:
        return rc
    one = any(x in ("--aspect", "--png", "--stage-only", "--stamp", "-h", "--help") or x.startswith("--aspect=") for x in args)
    aspects = []
    if not one:
        d = args[0] if ("/" in args[0] or "\\" in args[0]) else str(sw / args[0]) if args[0] in ("demo", "catalog", "fontprobe") else str(ROOT / "styles" / args[0])
        rs = _run([sys.executable, str(ROOT / "tools" / "styles.py"), "spec", d, "--shell"], capture=True)
        m = re.search(r"(?m)^ASPECTS='([^']*)'$", rs.stdout or "")
        if m:
            aspects = m.group(1).split()
    if len(aspects) > 1:
        for x in aspects:
            rc = _run([str(sw / "render.sh"), *args, "--aspect", x]).returncode
            if rc != 0:
                return rc
        return 0
    return _run([str(sw / "render.sh"), *args]).returncode


def _norm_bytes(path_obj):
    raw = path_obj.read_bytes()
    return raw.replace(b"\r\n", b"\n") if b"\0" not in raw else raw


def cmd_sync_agents(args, _act):
    if args and args != ["--check"]:
        return _fail("usage", "usage: bin/vh sync-agents [--check]")
    check_only = args == ["--check"]
    header = (
        "<!-- AGENTS.md is generated from CLAUDE.md by `bin/vh sync-agents`. Edit CLAUDE.md, then re-run. -->\n"
        "<!-- Same instructions for every coding agent (Claude Code reads CLAUDE.md; Codex and others read AGENTS.md). -->\n\n"
    )
    plug = ROOT / "plugins" / "open-video-harness" / "skills"
    if check_only:
        stale = []
        if _run([sys.executable, str(ROOT / "tools" / "commands.py"), "claude-line", "--check", str(ROOT / "CLAUDE.md")], capture=True).returncode != 0:
            stale.append("CLAUDE.md's 命令行 line")
        want_agents = header + (ROOT / "CLAUDE.md").read_text(encoding="utf-8").replace("\r\n", "\n")
        got_agents = (ROOT / "AGENTS.md").read_text(encoding="utf-8").replace("\r\n", "\n") if (ROOT / "AGENTS.md").is_file() else ""
        if got_agents != want_agents:
            stale.append("AGENTS.md")
        if (ROOT / "plugins" / "open-video-harness").is_dir():
            for sk in sorted((ROOT / "skills").glob("*/SKILL.md")):
                name = sk.parent.name
                src_files = {p.relative_to(sk.parent).as_posix(): _norm_bytes(p) for p in sorted(sk.parent.rglob("*")) if p.is_file()}
                dst_dir = plug / name
                dst_files = {p.relative_to(dst_dir).as_posix(): _norm_bytes(p) for p in sorted(dst_dir.rglob("*")) if p.is_file()} if dst_dir.is_dir() else None
                if src_files != dst_files:
                    stale.append(f"the plugin's copy of skills/{name}")
            if plug.is_dir():
                for d in sorted(p for p in plug.iterdir() if p.is_dir()):
                    if not (ROOT / "skills" / d.name / "SKILL.md").is_file():
                        stale.append(f"the plugin's skills/{d.name} (not in skills/)")
            if _run([sys.executable, str(ROOT / "tools" / "plugin_version.py"), "--check"], capture=True).returncode != 0:
                stale.append("the plugin's version")
        if stale:
            print(f"{NO} out of date: {'; '.join(stale)} (bin/vh sync-agents writes them)")
            return 1
        print(f"{OK} CLAUDE.md's 命令行 line, AGENTS.md and the plugin's skills match (nothing to write)")
        return 0
    r = _run([sys.executable, str(ROOT / "tools" / "commands.py"), "claude-line", "--write", str(ROOT / "CLAUDE.md")], capture=True)
    if r.returncode != 0:
        if r.stderr:
            sys.stderr.write(r.stderr)
        return 1
    print(f"{OK} {r.stdout.strip()}")
    with open(ROOT / "AGENTS.md", "w", encoding="utf-8", newline="\n") as fh:
        fh.write(header + (ROOT / "CLAUDE.md").read_text(encoding="utf-8").replace("\r\n", "\n"))
    print(f"{OK} AGENTS.md regenerated from CLAUDE.md")
    if (ROOT / "plugins" / "open-video-harness").is_dir():
        plug.mkdir(parents=True, exist_ok=True)
        for sk in sorted((ROOT / "skills").glob("*/SKILL.md")):
            name = sk.parent.name
            dst = plug / name
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(sk.parent, dst)
        for d in sorted(p for p in plug.iterdir() if p.is_dir()):
            if not (ROOT / "skills" / d.name / "SKILL.md").is_file():
                shutil.rmtree(d)
        rv = _run([sys.executable, str(ROOT / "tools" / "plugin_version.py"), "--write"], capture=True)
        if rv.returncode != 0:
            if rv.stderr:
                sys.stderr.write(rv.stderr)
            return 1
        print(f"{OK} plugins/open-video-harness/skills/ copied from skills/ (the plugin the marketplaces install; version {rv.stdout.strip()})")
    return 0


def cmd_install_skill(args, _act):
    which = args[0] if args else "all"
    h = Path.home()
    if which == "claude":
        dests = [h / ".claude" / "skills"]
    elif which == "codex":
        dests = [h / ".agents" / "skills"]
    elif which == "all":
        dests = [h / ".claude" / "skills", h / ".agents" / "skills"]
    else:
        print(f"usage: bin/vh install-skill [claude|codex|all]   (unknown target: {which})", file=sys.stderr)
        return 2
    line = f"Harness path (set by install.sh): {ROOT}"
    rc = 0
    for d in dests:
        for sk in sorted((ROOT / "skills").glob("*/SKILL.md")):
            name = sk.parent.name
            target = d / name / "SKILL.md"
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
                r = _run([sys.executable, str(ROOT / "tools" / "doctor.py"), "--stub", name, str(ROOT)], capture=True)
                if r.returncode != 0:
                    raise OSError("stub render failed")
                fd, tmp = tempfile.mkstemp(prefix=".SKILL.md.", dir=str(target.parent))
                try:
                    with os.fdopen(fd, "w", encoding="utf-8") as fh:
                        fh.write(r.stdout)
                    os.replace(tmp, target)
                finally:
                    if os.path.exists(tmp):
                        os.unlink(tmp)
                print(f"{OK} skill → {target} (a stub that reads {ROOT / 'skills' / name / 'SKILL.md'})")
            except OSError:
                print(f"{NO} {target} could not be written (is {d} writable?)", file=sys.stderr)
                rc = 1
        if d.is_dir():
            for f in sorted(d.glob("*/SKILL.md")):
                name = f.parent.name
                if (ROOT / "skills" / name / "SKILL.md").is_file():
                    continue
                try:
                    lines = f.read_text(encoding="utf-8", errors="replace").splitlines()
                except OSError:
                    continue
                if line not in lines:
                    continue
                if [p.name for p in f.parent.iterdir()] != ["SKILL.md"]:
                    print(f"! {f} was written for this clone, but skills/ has no {name} now; other files are beside it, so it is left: remove it yourself", file=sys.stderr)
                    continue
                try:
                    f.unlink()
                    f.parent.rmdir()
                    print(f"{OK} removed {f.parent} (skills/ has no {name} now)")
                except OSError:
                    rc = 1
    print("   restart Claude Code / Codex so it picks up the skill; then ask for a video from any folder.")
    print("   a git pull here updates the skill; run this again only when bin/vh doctor's skills line says so (a renamed skill, a new one, a changed description).")
    return rc


def cmd_setup(_args, _act):
    npm = platform_env.which("npm")
    node = platform_env.which("node")
    if not npm or not node:
        print(f"{NO} setup needs Node 22+ and npm (bin/vh doctor)", file=sys.stderr)
        return 1
    print("→ installing ClaudeAnimationBase deps")
    if _run([npm, "install", "--silent"], cwd=str(ROOT / "engines" / "ClaudeAnimationBase")).returncode != 0:
        return 1
    if sys.platform != "win32" and (ROOT / "references" / "fetch.sh").is_file():
        print("→ fetching reference repos")
        _run(["bash", str(ROOT / "references" / "fetch.sh")])
    print("→ installing the style swatch renderer")
    _run([npm, "ci", "--silent"], cwd=str(ROOT / "styles" / "_swatch"))
    if not (ROOT / "LOCAL.md").exists() and (ROOT / "LOCAL.example.md").is_file():
        shutil.copy2(ROOT / "LOCAL.example.md", ROOT / "LOCAL.md")
    print("→ smoke test")
    smoke_out = ROOT / ".reel-smoke.jpg"
    r = _run([node, "render.mjs", "--sheet=0.5,4,8", "--cols=3", "--w=320", f"--out={smoke_out}"],
             cwd=str(ROOT / "engines" / "ClaudeAnimationBase"))
    if r.returncode != 0:
        print("   retrying with --soft-gl (software WebGL)")
        r = _run([node, "render.mjs", "--sheet=0.5,4,8", "--cols=3", "--w=320", f"--out={smoke_out}", "--soft-gl"],
                 cwd=str(ROOT / "engines" / "ClaudeAnimationBase"))
        if r.returncode != 0:
            return r.returncode
        print(f"{WA} this machine has no usable GPU: pass --soft-gl to render.mjs here (engines/ClaudeAnimationBase/README.md)")
    with contextlib.suppress(OSError):
        smoke_out.unlink()
    print(f"{OK} setup done. Next: bin/vh new <type> <slug>   (types: bin/vh types)")
    return 0


# ── Thin command wrappers matching bin/vh ────────────────────────────────────

def _need_args(name, args):
    if args:
        return True
    _usage(name, sys.stderr)
    return False


def _simple_py(script, *, require_args=True, prefix=()):
    def _fn(args, _act, _name=""):
        if require_args and not args:
            _usage(_name, sys.stderr)
            return 2
        return _run_py(script, [*prefix, *args])
    return _fn


def _cmd_timeline(args, _act):
    if not _need_args("timeline", args):
        return 2
    if "--resolved" in args:
        return _run_py("tools/resolved.py", args)
    return _run_py("tools/audio/timeline_lint.py", args)


def _cmd_beats(args, _act):
    pkgs = ["librosa"] + (["pillow"] if "--png" in args else [])
    return _run_uv(pkgs, "tools/audio/beats.py", args)


def _cmd_music(args, _act):
    prev = ""
    for a in args:
        if a == "--provider=lyria" or (prev == "--provider" and a == "lyria"):
            return _run_py("tools/audio/lyria.py", args)
        prev = a
    pkgs = ["numpy", "scipy"] + (["pillow"] if "--roll" in args else [])
    return _run_uv(pkgs, "tools/audio/music.py", args)


def _cmd_sfx(args, _act):
    if args[:1] in (["search"], ["pick"]):
        return _run_py("tools/audio/library.py", ["sfx", *args])
    pkgs = ["numpy", "scipy"] + (["pillow"] if "--png" in args else [])
    return _run_uv(pkgs, "tools/audio/sfx.py", args)


def _cmd_mix(args, _act):
    if not _need_args("mix", args):
        return 2
    if any(a.startswith("profile=") and a != "profile=none" for a in args):
        return _run_uv(["numpy", "scipy"], "tools/audio/mix.py", args)
    return _run_py("tools/audio/mix.py", args)


def _cmd_qa(args, _act):
    if any(a in ("--listen", "--picture") or a.startswith(("--listen=", "--picture=")) for a in args):
        return _run_uv(["numpy", "scipy", "pillow"], "tools/audio/listen.py", args)
    return _run_uv(["librosa"], "tools/audio/qa.py", args)


def _cmd_hf(args, _act):
    if not _need_args("hf", args):
        return 2
    if args[0] not in ("-h", "--help"):
        _hf_chrome_mirror(_arg_dir(args[1:]))
    return _run_py("tools/hf.py", args)


def _cmd_breakdown(args, _act):
    if not _need_args("breakdown", args):
        return 2
    if platform_env.which("uv"):
        return _run_uv(["pillow"], "tools/breakdown.py", args)
    return _run_py("tools/breakdown.py", args)


def _cmd_storyboard(args, _act):
    if not args:
        print("usage: bin/vh storyboard <project> [--shots shots.json|edit.json|film.html] [--video v.mp4 | --snapshot] [--unsure S02,S04] [--per 6]   (-h: the shots.json schema)", file=sys.stderr)
        return 2
    b, _ = _film_browser("storyboard", _arg_dir(args))
    return _run_uv(["pillow"], "tools/storyboard.py", ["--browser", b or "", *args])


def _cmd_rhythm(args, _act):
    if not args:
        print("usage: bin/vh rhythm <project> [--shots shots.json|edit.json|film.html] [--segment NAME | --from s --to s] [--max s] [--out file.png]", file=sys.stderr)
        return 2
    b, _ = _film_browser("rhythm", _arg_dir(args))
    return _run_uv(["pillow"], "tools/rhythm.py", ["--browser", b or "", *args])


def _cmd_edit(args, _act):
    if not _need_args("edit", args):
        return 2
    extra = []
    if args[0] == "check":
        b, _ = _film_browser("edit", args[1] if len(args) > 1 else ".")
        if b:
            extra = ["--browser", b]
    return _run_py("tools/edit.py", [*args, *extra])


def _cmd_cover_preview(args, _act):
    if not args:
        print("usage: bin/vh cover-preview <image> [more…] [--text-px N] [--out file.png|folder]", file=sys.stderr)
        return 2
    return _run_uv(["pillow", "numpy", "scipy"], "tools/cover_preview.py", args)


def _cmd_concept(args, _act):
    if not _need_args("concept", args):
        return 2
    if args[0] == "board":
        return _run_uv(["pillow"], "tools/concept.py", args)
    return _run_py("tools/concept.py", args)


def _cmd_thumbs(args, _act):
    if not _need_args("thumbs", args):
        return 2
    b, _ = _film_browser("thumbs", _arg_dir(args))
    return _run_py("tools/proxy.py", ["thumbs", *(["--browser", b] if b else []), *args])


DISPATCH = {
    "doctor": cmd_doctor,
    "setup": cmd_setup,
    "settings": cmd_settings,
    "install-skill": cmd_install_skill,
    "sync-agents": cmd_sync_agents,
    "commands": lambda a, act: _run_py("tools/commands.py", ["list", *a]),
    "status": lambda a, act: _simple_py("tools/status.py")(a, act, "status"),
    "projects": lambda a, act: _run_py("tools/projects.py", a),
    "cancel": lambda a, act: _simple_py("tools/cancel.py")(a, act, "cancel"),
    "history": lambda a, act: _simple_py("tools/history.py")(a, act, "history"),
    "activity": lambda a, act: _simple_py("tools/activity.py")(a, act, "activity"),
    "know": lambda a, act: _simple_py("tools/know.py")(a, act, "know"),
    "artifacts": lambda a, act: _run_py("tools/artifacts.py", a),
    "studio": lambda a, act: _run_py("tools/studio_link.py", a),
    "version": lambda a, act: _run_py("tools/version.py", a),
    "types": cmd_types,
    "effort": cmd_effort,
    "new": cmd_new,
    "footage": lambda a, act: _simple_py("tools/assets/footage.py")(a, act, "footage"),
    "image": lambda a, act: _simple_py("tools/assets/image.py")(a, act, "image"),
    "model3d": lambda a, act: _simple_py("tools/model3d/model3d.py")(a, act, "model3d"),
    "hdri": lambda a, act: _simple_py("tools/assets/hdri.py")(a, act, "hdri"),
    "bgm": lambda a, act: _simple_py("tools/audio/library.py", prefix=("bgm",))(a, act, "bgm"),
    "sound": lambda a, act: _simple_py("tools/audio/library.py", prefix=("sound",))(a, act, "sound"),
    "assets": lambda a, act: _simple_py("tools/assets/assets.py")(a, act, "assets"),
    "cast": lambda a, act: _simple_py("tools/cast.py")(a, act, "cast"),
    "scout": lambda a, act: _simple_py("tools/scout/scout.py")(a, act, "scout"),
    "ref": lambda a, act: _simple_py("tools/scout/refs.py")(a, act, "ref"),
    "web": cmd_web,
    "review": lambda a, act: _run_py("tools/review.py", a),
    "gate": lambda a, act: _simple_py("tools/gate.py")(a, act, "gate"),
    "style": cmd_style,
    "concept": _cmd_concept,
    "recipes": lambda a, act: _run_py("tools/recipes.py", a),
    "breakdown": _cmd_breakdown,
    "storyboard": _cmd_storyboard,
    "rhythm": _cmd_rhythm,
    "words": lambda a, act: _run_py("tools/words.py", a),
    "edit": _cmd_edit,
    "tts": cmd_tts,
    "pace": cmd_pace,
    "voices": cmd_voices,
    "captions": cmd_captions,
    "timeline": _cmd_timeline,
    "remap": lambda a, act: _simple_py("tools/audio/remap.py")(a, act, "remap"),
    "timemap": lambda a, act: _simple_py("tools/audio/time_map.py")(a, act, "timemap"),
    "beats": _cmd_beats,
    "music": _cmd_music,
    "sfx": _cmd_sfx,
    "hf": _cmd_hf,
    "components": lambda a, act: _run_py("tools/components.py", a),
    "hf-init": cmd_hf_init,
    "determinism": lambda a, act: cmd_film_tool("determinism", a, act),
    "frames": lambda a, act: cmd_film_tool("frames", a, act),
    "cues": lambda a, act: cmd_film_tool("cues", a, act),
    "readcheck": cmd_readcheck,
    "textcheck": cmd_textcheck,
    "fonts": cmd_fonts,
    "sheet": cmd_sheet,
    "proxy": lambda a, act: _simple_py("tools/proxy.py", prefix=("proxy",))(a, act, "proxy"),
    "thumbs": _cmd_thumbs,
    "peaks": lambda a, act: _simple_py("tools/peaks.py")(a, act, "peaks"),
    "render": lambda a, act: cmd_film_tool("render", a, act),
    "patch": lambda a, act: cmd_film_tool("patch", a, act),
    "versions": lambda a, act: _simple_py("tools/versions.py")(a, act, "versions"),
    "check": cmd_check,
    "mix": _cmd_mix,
    "qa": _cmd_qa,
    "mux": lambda a, act: _run_py("tools/audio/mux.py", a),
    "deliver": lambda a, act: _simple_py("tools/deliver.py")(a, act, "deliver"),
    "looks": lambda a, act: _simple_py("tools/looks.py")(a, act, "looks"),
    "clean": lambda a, act: _simple_py("tools/clean.py")(a, act, "clean"),
    "gif": cmd_gif,
    "cover-preview": _cmd_cover_preview,
}


def main(argv=None):
    _configure_stdio()
    args = list(sys.argv[1:] if argv is None else argv)
    _apply_settings_env()

    if not args or args[0] in ("help", "-h", "--help"):
        return cmd_help([], None)

    cmd, rest = args[0], args[1:]

    # `<command> -h` / `--help` handling (exact parity with bin/vh)
    if rest and rest[0] in ("-h", "--help"):
        if cmd in COMBO_HELP_CMDS:
            _usage(cmd)
            print()
            return _run_py(COMBO_HELP_CMDS[cmd], ["-h"])
        if cmd not in OWN_HELP_CMDS and cmd in DISPATCH:
            if _usage(cmd) == 0:
                return 0

    fn = DISPATCH.get(cmd)
    if fn is None:
        uargs = ["unknown", cmd] + (["--json"] if "--json" in rest else [])
        _run_py("tools/commands.py", uargs)
        return 2

    act = ActivityRun()
    installed = []
    if threading.current_thread() is threading.main_thread():
        def _on_term(signum, _frame):
            raise _SignalExit(signum)
        sigs = ("SIGBREAK",) if sys.platform == "win32" else ("SIGTERM", "SIGHUP")
        for sname in sigs:
            sig = getattr(signal, sname, None)
            if sig is not None and signal.getsignal(sig) == signal.SIG_DFL:
                prev = signal.getsignal(sig)
                signal.signal(sig, _on_term)
                installed.append((sig, prev))

    try:
        if _should_log(cmd, rest):
            proj = _act_project(cmd, rest)
            if proj is not None:
                act.begin(proj, cmd, rest)
        rc = fn(rest, act)
        act.end(rc)
        return rc
    except (KeyboardInterrupt, _CancelMarkExit):
        act.end(130)
        return 130
    except _SignalExit as e:
        for sig, prev in installed:
            with contextlib.suppress(OSError, ValueError):
                signal.signal(sig, prev)
        installed = []
        if sys.platform == "win32":
            act.end(143)
            return 143
        with contextlib.suppress(OSError, ValueError):
            signal.signal(e.signum, signal.SIG_DFL)
            os.kill(os.getpid(), e.signum)
        return 128 + e.signum
    except Exception as e:
        traceback.print_exc(file=sys.stderr)
        if jsonerr.wanted(rest):
            jsonerr.report("failed", f"bin/vh {cmd} failed: {type(e).__name__}: {e}")
        act.end(1)
        return 1
    finally:
        for sig, prev in installed:
            with contextlib.suppress(OSError, ValueError):
                signal.signal(sig, prev)


if __name__ == "__main__":
    sys.exit(main())
