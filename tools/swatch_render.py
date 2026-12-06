"""Stage and render a style swatch with the pinned HyperFrames or Blender."""
import argparse
import ast
import binascii
import errno
from contextlib import ExitStack, contextmanager, suppress
import json
import os
from pathlib import Path
import platform
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time

from platform_env import resolve_exe, which
import procutil
import styles


ROOT = Path(__file__).resolve().parent.parent
SWATCH = ROOT / "styles" / "_swatch"
BUILTINS = ("demo", "catalog", "fontprobe")
SHELL_FILES = ("index.html", "boot.js", "lib.js", "fonts.css", "hyperframes.json", "meta.json", "package.json")
OK, NO, WARN = "✓", "✗", "!"


class RenderError(Exception):
    pass


class SwatchParser(argparse.ArgumentParser):
    def error(self, message):
        raise RenderError(f"{message}\n{self.format_usage().rstrip()}")


def parse_args(argv):
    parser = SwatchParser(
        description=__doc__,
        epilog="SWATCH_STALL sets the log-stall limit (120 s for HyperFrames, 300 s for Blender by default).",
        allow_abbrev=False,
    )
    parser.add_argument("slug", help="a style slug, demo, catalog, fontprobe, or a path to a scene directory")
    parser.add_argument("--aspect", choices=("landscape", "portrait"), default="landscape",
                        help="landscape by default; portrait needs a spec-2 swatch tagged portrait or both")
    parser.add_argument("--draft", action="store_true",
                        help="draft quality (Blender: GPU with fewer samples); library styles go under out/<slug>/media")
    parser.add_argument("--workers", metavar="N",
                        help="HyperFrames: 2 workers by default, 1 when busy; Blender: 1 process by default")
    parser.add_argument("--hud", action="store_true", help="draw the time and frame number for review")
    parser.add_argument("--png", action="store_true", help="render a lossless PNG sequence under out/<slug>/png-w<N>")
    parser.add_argument("--frames", metavar="L", help="frame numbers and ranges, comma-separated (Blender --png)")
    parser.add_argument("--stage-only", action="store_true", help="prepare the HyperFrames stage and print preview commands")
    parser.add_argument("--stamp", action="store_true", help="print the Blender frame inputs' checksum")
    parser.add_argument("--timeout", metavar="S",
                        help="render timeout in seconds (HyperFrames 300 draft / 600 final; Blender 1800 / 7200)")
    args = parser.parse_args(argv)
    if args.workers and not re.fullmatch(r"[1-9][0-9]*", args.workers):
        raise RenderError(f"--workers takes a whole number ≥ 1, not {args.workers!r}")
    return args


def is_path(target):
    """A folder given by its path, not a slug. A backslash separates folders on Windows only (elsewhere it is part
    of a name, as render.sh took it)."""
    return "/" in target or (os.name == "nt" and "\\" in target)


def scene_dir(target):
    if is_path(target):
        # Absolute but not resolved: a symlinked scene keeps the link's name as its slug, as render.sh's `cd; pwd` did.
        # When that logical path is another folder or none (link/../scene), take the folder the system finds, as cd does.
        logical = os.path.abspath(target)
        try:
            if os.path.samefile(logical, target):
                return Path(logical)
        except OSError:
            pass
        return Path(os.path.realpath(target))
    return (SWATCH if target in BUILTINS else ROOT / "styles") / target


def move_into(src, dst):
    """Put a finished file in place in one step (os.replace also overwrites on Windows). Onto another volume it is
    copied beside the old file first and then replaced, so an interrupted copy never leaves a cut-short file."""
    try:
        os.replace(src, dst)
        return
    except OSError as e:
        if e.errno != errno.EXDEV:
            raise
    part = dst.with_name(f".{dst.name}.part")
    try:
        shutil.copyfile(src, part)
        os.replace(part, dst)
    finally:
        with suppress(FileNotFoundError):
            part.unlink()
    src.unlink()


def hyperframes_exe():
    base = SWATCH / "node_modules" / ".bin"
    names = ("hyperframes.cmd", "hyperframes.exe") if sys.platform == "win32" else ("hyperframes",)
    return next((exe for name in names if (exe := which(str(base / name)))), None)


def blender_exe():
    override = os.environ.get("BLENDER", "").strip()
    if override:
        path = Path(override).expanduser()
        return which(str(path.resolve())) if path.is_file() else resolve_exe(override, fallback_bare=False)
    found = resolve_exe("blender", fallback_bare=False)
    if found:
        return found
    if sys.platform == "darwin":
        return which("/Applications/Blender.app/Contents/MacOS/Blender")
    if sys.platform == "win32":
        roots = {os.environ.get(key) for key in ("ProgramW6432", "ProgramFiles", "ProgramFiles(x86)")}
        candidates = [p for root in sorted(roots - {None, ""}) if Path(root).is_absolute()
                      for p in (Path(root) / "Blender Foundation").glob("*/blender.exe")]
        candidates.sort(key=lambda p: tuple(map(int, re.findall(r"\d+", p.parent.name))), reverse=True)
        return next((exe for p in candidates if (exe := which(str(p)))), None)
    return None


def rel(path):
    return (path.relative_to(ROOT) if path.is_relative_to(ROOT) else path).as_posix()


def seconds(value, label):
    if not re.fullmatch(r"[0-9]+", value):
        raise RenderError(f"{label} takes a whole number of seconds, not {value!r}")
    return int(value)


def frame_list(text, count):
    frames = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part[1:]:
            first, last = map(int, part.split("-", 1))
        else:
            first = last = int(part)
        if first < 0 or last >= count:
            raise RenderError(f"--frames must select frames from 0 to {count - 1}")
        frames.extend(range(first, last + 1))
    if not frames:
        raise RenderError(f"--frames must select frames from 0 to {count - 1}")
    return frames


def stamp_parts(blender, source):
    version = subprocess.run([blender, "--version"], check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    yield b"".join(version.stdout.splitlines(keepends=True)[:4])
    inputs = []
    for path in source.rglob("*"):
        relative = path.relative_to(source)
        if (relative.parts[0] == "media" or "__pycache__" in relative.parts[:-1]
                or path.name in ("score.json", "events.json", ".DS_Store") or path.suffix in (".md", ".wav")
                or path.is_symlink() or not path.is_file()):
            continue
        inputs.append((os.fsencode(relative.as_posix()), path))
    # C-locale byte order and the original file names/contents keep existing inputs.txt stamps usable.
    inputs.sort()
    inputs.extend((b"", SWATCH / name) for name in ("blender_render.py", "blender_prep.py"))
    for name, path in inputs:
        if name:
            yield name + b"\n"
        with path.open("rb") as f:
            yield from iter(lambda: f.read(1 << 20), b"")


def blender_stamp(blender, source):
    """POSIX cksum: CRC-32 with unreflected bits and the length appended low byte first."""
    reverse_bits = bytes(int(f"{byte:08b}"[::-1], 2) for byte in range(256))
    crc, size = 0xFFFFFFFF, 0
    for part in stamp_parts(blender, source):
        crc = binascii.crc32(part.translate(reverse_bits), crc)
        size += len(part)
    length = size.to_bytes((size.bit_length() + 7) // 8, "little")
    crc = binascii.crc32(length.translate(reverse_bits), crc)
    return str(int.from_bytes(crc.to_bytes(4, "little").translate(reverse_bits), "big"))


@contextmanager
def blender_command(blender, source, out, draft):
    """Isolate Blender's environment everywhere, and use the original sandbox policy on macOS."""
    out = out.resolve()
    home, scratch = out / ".blender" / "home", out / ".blender" / "tmp"
    for p in (home, scratch):
        p.mkdir(parents=True, exist_ok=True)
    env = dict(PATH=os.environ.get("PATH", ""), HOME=str(home), TMPDIR=str(scratch) + os.sep,
               LANG="en_US.UTF-8", PYTHONDONTWRITEBYTECODE="1")
    if sys.platform == "win32":
        env.update({k: os.environ[k] for k in ("SystemRoot", "WINDIR") if k in os.environ})
        env.update(USERPROFILE=str(home), APPDATA=str(home), LOCALAPPDATA=str(home), TEMP=str(scratch), TMP=str(scratch))
    sandbox = which("sandbox-exec") if sys.platform == "darwin" else None
    if not sandbox:
        yield [blender], env
        return
    cache = Path(subprocess.check_output(["getconf", "DARWIN_USER_CACHE_DIR"], text=True).strip()).resolve(strict=True)
    user_home = Path.home().resolve()
    exe = Path(blender)
    real = exe.resolve()
    app = real.parents[2] if real.parent.name == "MacOS" and real.parent.parent.name == "Contents" else real.parent
    if user_home.is_relative_to(app):
        raise RenderError(f"Blender's install folder ({app}) holds the home folder; install Blender elsewhere for the sandbox")

    def rule(kind, rights, paths, literals=()):
        clauses = [f"(subpath {json.dumps(str(p), ensure_ascii=False)})" for p in paths]
        clauses += [f"(literal {json.dumps(str(p), ensure_ascii=False)})" for p in literals]
        return f"({kind} {rights} {' '.join(clauses)})"

    lines = ["(version 1)", "(allow default)", "(deny network*)", "(deny lsopen)", "(deny appleevent-send)",
             "(deny file-write*)", rule("allow", "file-write*", [out, cache / "org.blenderfoundation.blender"],
                                         ["/dev/null", "/dev/dtracehelper"])]
    if not draft:
        # Metal needs more of the original home for its cached kernels. CPU finals can restrict reads.
        lines += [rule("deny", "file-read*", [user_home]),
                  rule("allow", "file-read*", [ROOT, source.resolve(), out, app, user_home / "Library" / "Fonts"],
                       [exe.parent.resolve() / exe.name])]
    with tempfile.TemporaryDirectory(prefix="vh-sandbox.") as folder:
        profile = Path(folder) / "blender.sb"
        profile.write_text("\n".join(lines) + "\n", encoding="utf-8")
        yield [sandbox, "-f", str(profile), blender], env


def stop_render_children(children):
    if sys.platform == "win32":
        for proc, guard in children:
            if proc.poll() is None:
                guard.kill()
    else:
        # These children started new sessions, so the group ID stays their PID even after a leader exits.
        groups = [proc.pid for proc, _ in children if procutil.signal_pgrp(proc.pid, signal.SIGTERM)]
        deadline = time.monotonic() + 3
        while groups and time.monotonic() < deadline:
            for proc, _ in children:
                proc.poll()
            groups = [pgid for pgid in groups if procutil.pgrp_alive(pgid)]
            if groups:
                time.sleep(0.1)
        for pgid in groups:
            procutil.signal_pgrp(pgid, signal.SIGKILL)
    for proc, _ in children:
        with suppress(subprocess.TimeoutExpired):
            proc.wait(timeout=3)


def watch_render(commands, log, timeout, stall, *, cwd, env):
    """Watch one HyperFrames run or all Blender chunks through a common append-only log."""
    children = []
    with log.open("ab") as output, ExitStack() as stack:
        try:
            start = last_change = time.monotonic()
            size = os.fstat(output.fileno()).st_size
            for command in commands:
                proc = subprocess.Popen(command, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=output,
                                        stderr=subprocess.STDOUT, **procutil.popen_group_kwargs())
                guard = stack.enter_context(procutil.ProcessTreeGuard(proc))
                children.append((proc, guard))
            while True:
                statuses = [proc.poll() for proc, _ in children]
                failure = next((code for code in statuses if code), None)
                if failure is not None:
                    return failure
                if all(code is not None for code in statuses):
                    return 0
                now = time.monotonic()
                log_size = os.fstat(output.fileno()).st_size
                if size != log_size:
                    size, last_change = log_size, now
                if now - start > timeout:
                    print(f"{NO} render timed out after {timeout}s (log: {rel(log)})")
                    return 124
                if now - last_change > stall:
                    print(f"{NO} render log silent for {stall}s: treated as hung (CDN fetch? infinite loop in renderAt or apply?)")
                    return 125
                time.sleep(1)
        finally:
            stop_render_children(children)


class Swatch:
    def __init__(self, args):
        self.args = args
        self.external = is_path(args.slug)
        self.src = scene_dir(args.slug)
        if self.external and not self.src.is_dir():
            raise RenderError(f"no such directory: {args.slug}")
        self.slug = self.src.name if self.external else args.slug
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", self.slug):
            raise RenderError(f"slug must be lowercase letters, digits and dashes: {self.slug}")
        self.builtin = not self.external and self.slug in BUILTINS
        self.suffix = "-portrait" if args.aspect == "portrait" else ""
        self.label = self.slug + self.suffix
        self.out = SWATCH / "out" / self.label
        self.stage = SWATCH / "out" / "stage" / self.label
        self.media = self.src / "media"
        if self.builtin or (args.draft and not self.external):
            self.media = SWATCH / "out" / self.slug / "media"
        self.hfmp4 = self.out / "hf.mp4"
        self.log = self.out / "render.log"
        self.js = self.src / "swatch.js"
        self.py = self.src / "swatch.py"

        self.ffmpeg = resolve_exe("ffmpeg", "OVH_FFMPEG", fallback_bare=False)
        self.ffprobe = resolve_exe("ffprobe", "OVH_FFPROBE", fallback_bare=False)
        self.uv = resolve_exe("uv", fallback_bare=False)
        if not self.ffmpeg or not self.ffprobe:
            raise RenderError("ffmpeg/ffprobe not found")
        tokens = self.src / "tokens.json"
        if not tokens.is_file():
            raise RenderError(f"missing {tokens}")
        try:
            data = json.loads(tokens.read_text(encoding="utf-8"))
        except ValueError:
            raise RenderError(f"{tokens} is not valid JSON") from None
        if not isinstance(data, dict):
            raise RenderError(f"{tokens} must hold a JSON object")
        self.spec = styles.spec_of(data, args.aspect)
        self.page = json.dumps(styles.page_spec(self.spec), separators=(",", ":"))
        self.fps = self.spec["fps"]
        self.duration = f'{self.spec["duration"]:g}'
        self.frames = self.spec["frames"]
        self.blender = None

    def prepare(self):
        args = self.args
        if not self.builtin and not self.js.is_file() and self.py.is_file():
            self.blender = blender_exe()
            if not self.blender:
                raise RenderError("Blender not found: install it (macOS: brew install --cask blender) or set BLENDER=/path/to/blender")
            try:
                ast.parse(self.py.read_bytes(), filename=str(self.py))
            except SyntaxError as e:
                print(e, file=sys.stderr)
                raise RenderError(f"syntax error in {self.py}") from None
            if subprocess.run([sys.executable, str(SWATCH / "blender_prep.py"), "scan", str(self.py)]).returncode:
                raise RenderError(f"{self.py} uses something a Blender scene may not (above)")
            if args.stage_only:
                raise RenderError("--stage-only is for HyperFrames scenes: a Blender scene has no stage (use --png --frames)")
            if args.frames and not args.png:
                raise RenderError("--frames goes with --png")
            return

        if not self.js.is_file():
            raise RenderError(f"missing {self.js} (or swatch.py for a Blender scene)")
        self.hf = hyperframes_exe()
        if not self.hf:
            raise RenderError("HyperFrames not installed: (cd styles/_swatch && npm ci)")
        self.node = resolve_exe("node", fallback_bare=False)
        if not self.node:
            raise RenderError("node not found (HyperFrames needs Node 22+)")
        # Plain node --check misses ESM errors in Node 22; pass the module on stdin.
        check = subprocess.run([self.node, "--input-type=module", "--check"], input=self.js.read_bytes(), capture_output=True)
        if check.returncode:
            lines = check.stderr.decode("utf-8", errors="replace").splitlines()
            for line in [s for s in lines if s.startswith("[stdin]:") or "SyntaxError" in s][:3]:
                print(line, file=sys.stderr)
            raise RenderError(f"syntax error in {self.js}")
        if args.frames or args.stamp:
            raise RenderError("--frames and --stamp are for Blender scenes (swatch.py)")
        if sys.platform != "darwin":
            print(f"{WARN} swatch fonts use macOS system faces (fonts.css): on {platform.system()} some fall back, "
                  "so output can differ from the published media (see styles/_swatch/README.md or render fontprobe)",
                  file=sys.stderr)

    def stage_project(self):
        source, stage = self.src.resolve(), self.stage.resolve()
        if source.is_relative_to(stage) or stage.is_relative_to(source):
            raise RenderError(f"the scene directory and stage overlap: {source} and {stage}")
        if self.stage.exists():
            shutil.rmtree(self.stage)
        self.stage.mkdir()
        for name in SHELL_FILES:
            shutil.copy2(SWATCH / name, self.stage / name)
        preserve_symlinks = sys.platform != "win32"
        for name in (*BUILTINS, "vendor"):
            if (SWATCH / name).is_dir():
                shutil.copytree(SWATCH / name, self.stage / name, symlinks=preserve_symlinks)

        components = ROOT / "components"
        (self.stage / "components").mkdir()
        for path in components.rglob("*"):
            if path.suffix in (".js", ".json") and (path.is_symlink() or path.is_file()):
                dest = self.stage / "components" / path.relative_to(components)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, dest, follow_symlinks=not preserve_symlinks)
        if not self.builtin and "three/build/three.module.js" in self.js.read_text(encoding="utf-8"):
            shutil.copytree(ROOT / "engines" / "canvas-film" / "three" / "build", self.stage / "three" / "build",
                            symlinks=preserve_symlinks)
        if not self.builtin:
            scene = self.stage / "scenes" / self.slug
            shutil.copytree(self.src, scene, symlinks=preserve_symlinks,
                            ignore=shutil.ignore_patterns("media", "*.md", ".DS_Store"))
            if any(p.name.endswith(".html") for p in scene.rglob("*")):
                raise RenderError(f"styles/{self.slug}/ must not contain .html files (one composition per root)")
        if subprocess.run([sys.executable, str(ROOT / "tools" / "styles.py"), "page",
                           str(self.stage / "index.html"), self.slug, self.page]).returncode:
            raise RenderError("could not set the style default and the spec in the staged index.html")

    def stage_instructions(self):
        at = ",".join(f"{f / self.fps:.1f}" for f in self.spec["samples"])
        print(f"{OK} stage ready: {rel(self.stage)}")
        if sys.platform == "win32":
            quote = lambda s: "'" + str(s).replace("'", "''") + "'"  # noqa: E731
            prefix = f"$env:HYPERFRAMES_SKIP_SKILLS='1'; & {quote(self.hf)}"
        else:
            quote = shlex.quote
            prefix = f"HYPERFRAMES_SKIP_SKILLS=1 {quote(self.hf)}"
        print(f"   snapshot: {prefix} snapshot {quote(rel(self.stage))} --no-browser-gpu --at {quote(at)} "
              f"--describe false --output {quote(rel(self.out / 'snapshots'))}")
        print(f"   preview : {prefix} preview {quote(rel(self.stage))}")
        print("   (fonts: judge them on render.sh output, not snapshots)")

    def worker_count(self):
        if self.args.workers:
            return int(self.args.workers)
        if self.blender:
            return 1
        if sys.platform == "win32":
            busy = any(p.name != self.label + ".lock" for p in self.stage.parent.glob("*.lock"))
        else:
            pattern = r"(?:^|[/\s])hyperframes(?:\.mjs)?\s+render(?:\s|$)"
            busy = any(re.search(pattern, cmd) for cmd in procutil.ps("-Aww", "-o", "command=") or [])
        if busy:
            print(f"{WARN} another hyperframes render is running → --workers 1")
        return 1 if busy else 2

    def ff(self, *args, **kwargs):
        return subprocess.run([self.ffmpeg, "-nostdin", "-v", "error", *map(str, args)], check=True, **kwargs)

    def uv_run(self, packages, *args, **kwargs):
        if not self.uv:
            raise RenderError("uv not found (bin/vh doctor says how to install it)")
        deps = [arg for pkg in packages for arg in ("--with", pkg)]
        env = dict(os.environ, OVH_FFMPEG=self.ffmpeg, OVH_FFPROBE=self.ffprobe)
        return subprocess.run([self.uv, "run", "-q", "--no-project", *deps, "python", *map(str, args)], env=env, **kwargs)

    def log_lines(self):
        return self.log.read_text(encoding="utf-8", errors="replace").splitlines()

    def run_hyperframes(self, workers, timeout, stall, *params):
        env = dict(os.environ, HYPERFRAMES_SKIP_SKILLS="1", DO_NOT_TRACK="1", HYPERFRAMES_NO_UPDATE_CHECK="1")
        variables = json.dumps({"style": self.slug, "hud": self.args.hud}, separators=(",", ":"))
        exe = [self.hf]
        entry = SWATCH / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs"
        if sys.platform == "win32" and self.hf.lower().endswith(".cmd") and entry.is_file():
            # The npm batch shim calls Node with this entry. Calling it directly preserves JSON and path arguments.
            exe = [self.node, str(entry)]
        command = [*exe, "render", ".", "--fps", str(self.fps), "--workers", str(workers), "--no-browser-gpu",
                   "--variables", variables, *params]
        code = watch_render([command], self.log, timeout, stall, cwd=self.stage, env=env)
        if code:
            print("\n".join(self.log_lines()[-15:]))
            raise RenderError(f"hyperframes exited with {code} — see {rel(self.log)}")

    def run_blender(self, frames, folder, workers, timeout, stall):
        folder.mkdir()
        quality = "draft" if self.args.draft else "final"
        workers = min(workers, len(frames))
        width, extra = divmod(len(frames), workers)
        start = 0
        with blender_command(self.blender, self.src, self.out, self.args.draft) as (exe, env):
            commands = []
            for worker in range(workers):
                end = start + width + (worker < extra)
                chunk = ",".join(map(str, frames[start:end]))
                commands.append([*exe, "-b", "--factory-startup", "--python-exit-code", "1", "--python",
                                 str(SWATCH / "blender_render.py"), "--", str(self.src), str(folder), "--spec", self.page,
                                 "--frames", chunk, "--quality", quality, "--fonts", str(self.out / "fonts.json"),
                                 *(["--hud"] if self.args.hud else [])])
                start = end
            code = watch_render(commands, self.log, timeout, stall, cwd=None, env=env)
        if code:
            lines = self.log_lines()
            notes = [line for line in lines if "[swatch]" in line and "[swatch] frame " not in line]
            print("\n".join(notes[-15:] + lines[-5:]))
            raise RenderError(f"Blender exited with {code} — see {rel(self.log)}")

    def render(self):
        args = self.args
        started = time.monotonic()
        workers = self.worker_count()
        default_timeout = (1800 if args.draft else 7200) if self.blender else (300 if args.draft else 600)
        timeout = seconds(args.timeout or str(default_timeout), "--timeout")
        stall = seconds(os.environ.get("SWATCH_STALL") or ("300" if self.blender else "120"), "SWATCH_STALL")
        self.hfmp4.unlink(missing_ok=True)
        self.log.unlink(missing_ok=True)
        if self.blender:
            result = self.uv_run(["fonttools"], SWATCH / "blender_prep.py", "fonts", self.py, self.out)
            if result.returncode:
                raise RenderError("could not resolve the scene's FONTS")
        if args.png:
            name = "png-sample" if args.frames else "png"
            folder = self.out / f"{name}-w{workers}"
            if folder.exists():
                shutil.rmtree(folder)
            sample = f", frames {args.frames}" if args.frames else ""
            print(f"→ PNG sequence '{self.label}' ({workers} worker(s){sample}) → {rel(folder)}", flush=True)
            wanted = self.frames
            if self.blender:
                frames = frame_list(args.frames, self.frames) if args.frames else list(range(self.frames))
                wanted = len(set(frames))
                self.run_blender(frames, folder, workers, timeout, stall)
            else:
                self.run_hyperframes(workers, timeout, stall, "--format", "png-sequence", "--output", str(folder))
            count = sum(p.is_file() for p in folder.rglob("*.png"))
            if count != wanted:
                raise RenderError(f"{count} PNG frames, expected {wanted}")
            print(f"{OK} {count} frames in {int(time.monotonic() - started)}s")
            return

        if self.blender:
            folder = self.out / ("frames-draft" if args.draft else "frames")
            if folder.exists():
                shutil.rmtree(folder)
            stamp = None if args.draft or args.hud else blender_stamp(self.blender, self.src)
            mode = "draft, GPU" if args.draft else "final, CPU"
            print(f"→ rendering '{self.label}' in Blender ({mode}, {workers} process(es), timeout {timeout}s)", flush=True)
            self.run_blender(list(range(self.frames)), folder, workers, timeout, stall)
            rendered = time.monotonic()
            count = sum(p.is_file() for p in folder.rglob("frame_*.png"))
            if count != self.frames:
                raise RenderError(f"{count} frames in {rel(folder)}, expected {self.frames}")
            self.ff("-y", "-framerate", self.fps, "-i", folder / "frame_%04d.png", "-frames:v", self.frames,
                    "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv420p,"
                    "setparams=colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv",
                    "-c:v", "libx264", "-preset", "slow", "-crf", 8, "-threads", 1, self.hfmp4)
            if stamp is not None:
                (folder / "inputs.txt").write_text(stamp + "\n", encoding="ascii")
        else:
            quality = "draft" if args.draft else "delivery"
            print(f"→ rendering '{self.label}' (spec {self.spec['spec']}, {self.duration} s, {self.spec['w']}×{self.spec['h']}, "
                  f"{quality}, {workers} worker(s), timeout {timeout}s)", flush=True)
            self.run_hyperframes(workers, timeout, stall, "--quality", quality, "--output", str(self.hfmp4))
            rendered = time.monotonic()
            if not self.hfmp4.is_file() or self.hfmp4.stat().st_size == 0:
                raise RenderError(f"hyperframes exited 0 but wrote no {self.hfmp4}")

        self.check_picture(int(rendered - started))
        self.deliver()
        print(f"   total {int(time.monotonic() - started)}s · render log {rel(self.log)}")
        if self.spec["spec"] >= 2 and not (args.draft or self.builtin or self.external):
            aspects = " ".join(self.spec["aspects"])
            preview = " and preview.mp4" if self.spec["preview"] is not None else ""
            print(f"   the full video stays out of git: once every aspect ({aspects}) is rendered, "
                  f"bin/vh style register {self.slug} (tools/media.txt); poster{self.suffix}.jpg{preview} go into git")

    def check_picture(self, elapsed):
        probe = [self.ffprobe, "-v", "error", "-select_streams", "v:0"]
        count = subprocess.check_output([*probe, "-count_frames", "-show_entries", "stream=nb_read_frames",
                                         "-of", "csv=p=0", str(self.hfmp4)], encoding="utf-8", errors="replace").strip()
        size = subprocess.check_output([*probe, "-show_entries", "stream=width,height",
                                        "-of", "csv=p=0:s=x", str(self.hfmp4)], encoding="utf-8", errors="replace").strip()
        wanted = f"{self.spec['w']}x{self.spec['h']}"
        if count != str(self.frames):
            raise RenderError(f"frame count {count} ≠ {self.frames} in {rel(self.hfmp4)}")
        if size != wanted:
            raise RenderError(f"render is {size}, expected {wanted}")

        crop = "crop=iw:ih-100:0:0," if self.args.hud else ""
        failed, drew, hashes = False, False, set()
        for frame in self.spec["samples"]:
            select = f"select=eq(n\\,{frame})"
            stats = self.ff("-i", self.hfmp4, "-vf", select + f",{crop}signalstats,metadata=mode=print:file=-",
                            "-frames:v", 1, "-f", "null", "-", capture_output=True, encoding="utf-8", errors="replace").stdout
            values = {k: float(v) for k, v in re.findall(r"^lavfi\.signalstats\.(YAVG|YMIN|YMAX|UAVG|VAVG)=([0-9.]+)",
                                                         stats, re.MULTILINE)}
            if len(values) != 5:
                print(f"{NO} could not read frame {frame}")
                failed = True
                continue
            span = int(values["YMAX"] - values["YMIN"])
            print(f"   frame {frame:3d} (t={frame / self.fps:.1f})  YAVG {values['YAVG']:5.1f}  "
                  f"Y range {span:3d}  U {values['UAVG']:5.1f}  V {values['VAVG']:5.1f}")
            drew |= span >= 24
            if values["UAVG"] > 175 and values["VAVG"] > 185:
                card = self.out / f"error-frame-{frame}.png"
                self.ff("-y", "-i", self.hfmp4, "-vf", select, "-frames:v", 1, card)
                print("\n".join([s for s in self.log_lines() if "[swatch]" in s][:5]))
                print(f"{NO} frame {frame} is the magenta SWATCH ERROR card: read the stack on {rel(card)}")
                failed = True
            hashes.add(self.ff("-i", self.hfmp4, "-vf", select, "-frames:v", 1, "-f", "md5", "-",
                               capture_output=True).stdout.strip())
        if not drew:
            print(f"{NO} every sampled frame is flat: the canvas never drew")
        if len(hashes) <= 1:
            print(f"{NO} sampled frames are identical: output is frozen (renderAt not called per seek?)")
        lines = {s for s in self.log_lines() if "[swatch]" in s and "[swatch] frame " not in s}
        for line in sorted(lines)[:10]:
            print(f"   log: {line}")
        if failed or not drew or len(hashes) <= 1:
            raise RenderError("swatch picture checks failed")
        print(f"{OK} {count} frames at {size}, canvas drew, no error card ({elapsed}s render)")

    def audio_inputs(self):
        inputs = []
        score, events = self.src / "score.json", self.src / "events.json"
        if score.is_file():
            print(f"→ music from {rel(score)}", flush=True)
            music = self.out / "music_raw.wav"
            self.uv_run(["numpy", "scipy"], ROOT / "tools" / "audio" / "music.py", score, music,
                        check=True, stdout=subprocess.DEVNULL)
            inputs.append(f"music={music}")
        if events.is_file():
            print(f"→ foley from {rel(events)}", flush=True)
            lib = self.out / "sfxlib"
            self.uv_run(["numpy", "scipy"], ROOT / "tools" / "audio" / "sfx.py", "lib", lib,
                        check=True, stdout=subprocess.DEVNULL)
            if '"sfx/' in events.read_text(encoding="utf-8"):
                script = SWATCH / "custom_sfx.py"
                listed = self.uv_run(["numpy", "scipy"], script, "--list", cwd=ROOT, stdout=subprocess.PIPE,
                                     encoding="utf-8", errors="replace")
                if listed.returncode == 0 and self.slug in listed.stdout.splitlines():
                    result = self.uv_run(["numpy", "scipy"], script, self.slug, cwd=ROOT, stdout=subprocess.DEVNULL)
                    if result.returncode:
                        raise RenderError(f"could not build {rel(self.src / 'sfx')} (styles/_swatch/custom_sfx.py {self.slug})")
            inputs.extend([f"events={events}", f"lib={lib}", f"root={self.src}"])
        return inputs

    def mix_audio(self, inputs, peak, audio):
        log = self.out / "mix.txt"
        with log.open("wb") as f:
            r = self.uv_run(["numpy", "scipy"], ROOT / "tools" / "audio" / "mix.py", audio,
                            "profile=swatch", f"dur={self.duration}", "fade=0.45", f"tp={peak:.2f}",
                            *inputs, f"stems={self.out / 'stems'}", stdout=f)
        if r.returncode:
            print(log.read_text(encoding="utf-8", errors="replace"), end="")
            raise RenderError("bin/vh mix failed")

    def qa_audio(self, path, report):
        beats = self.out / "music_raw.beats.json"
        events = self.src / "events.json"
        args = [str(beats) if beats.is_file() and (self.src / "score.json").is_file() else "-"]
        if events.is_file():
            args.append(str(events))
        log = Path(str(report) + ".log")
        with log.open("wb") as f:
            r = self.uv_run(["librosa"], ROOT / "tools" / "audio" / "qa.py", path, *args, "--fps", self.fps,
                            "--from", "0.3", "--to", self.spec["duration"] - 0.5, "--stems", self.out / "stems",
                            "--out", report, stdout=f, stderr=subprocess.STDOUT)
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
        if r.returncode:
            issues = [s for s in lines if re.search(r" OFF |^FAIL|^✗|^\[[1-3]\]|^ +[0-9.]+- +[0-9.]+ s", s)]
            for line in (issues or lines[-5:])[:14]:
                print("   " + line)
            raise RenderError(f"audio qa failed on {rel(path)} — see {rel(log)} (typical fixes: a pad/sub bed under sparse bars, "
                              "or more gain_db or a role for a cue lost under the score)")
        print(f"{OK} audio qa passed on {rel(path)}: {(lines[-1] if lines else '').split(' · full report', 1)[0]}")

    def encode_master(self, out, audio, crf):
        w, h = self.spec["out_w"], self.spec["out_h"]
        inputs = ["-i", audio, "-map", "0:v:0", "-map", "1:a:0"] if audio else []
        codec = ["-c:a", "aac", "-b:a", "128k", "-ac", 2] if audio else ["-an"]
        # x264's VBV rate control needs one thread for byte-identical output.
        self.ff("-y", "-i", self.hfmp4, *inputs, "-vf", f"scale={w}:{h}:flags=lanczos,format=yuv420p",
                "-c:v", "libx264", "-preset", "slow", "-profile:v", "high", "-crf", crf, "-maxrate", "2600k", "-bufsize",
                "5200k", "-g", 60, "-r", self.fps, "-threads", 1, *codec, "-t", self.duration, "-movflags", "+faststart", out)

    def deliver(self):
        inputs = self.audio_inputs()
        peak = -1.65
        audio = self.out / "music.wav" if inputs else None
        if audio:
            self.mix_audio(inputs, peak, audio)
        master = self.media / f"swatch{self.suffix}.mp4"
        temp = self.out / "swatch.tmp.mp4"
        cap = self.spec["mp4_bytes"]
        for crf in range(18, 35, 2):
            self.encode_master(temp, audio, crf)
            size = temp.stat().st_size
            if size <= cap:
                break
        else:
            raise RenderError(f"{master.name} is still {size} bytes at CRF {crf} (budget {cap}): reduce full-frame grain/noise")

        detail = ", silent"
        if audio:
            # AAC can overshoot the PCM peak. Set each new ceiling from the measured mix, which may not use up its cap.
            for retry in range(4):
                meter = self.uv_run(["numpy", "scipy"], "-c",
                                    "import sys; from audio import mix; print(mix.true_peak(mix.load(sys.argv[1])))",
                                    temp, cwd=ROOT / "tools", stdout=subprocess.PIPE, check=True)
                # Two decimals, as render.sh read it: the pass/fail edge and the next ceiling, so the same mix every run.
                encoded_peak = round(float(meter.stdout), 2)
                if encoded_peak <= -1.5:
                    break
                if retry == 3:
                    raise RenderError(f"the AAC encode still peaks at {encoded_peak:.2f} dBTP after 3 new mixes "
                                      f"(mix tp={peak:.2f}): over −1.5 dBTP")
                measured = json.loads((self.out / "stems" / "meta.json").read_text(encoding="utf-8")).get("tp", peak)
                peak = round(min(peak, measured) - (encoded_peak + 1.5) - 0.1, 2)
                print(f"   the AAC encode peaks at {encoded_peak:.2f} dBTP: remixing with tp={peak:.2f}", flush=True)
                self.mix_audio(inputs, peak, audio)
                self.encode_master(temp, audio, crf)
            size = temp.stat().st_size
            if size > cap:
                raise RenderError(f"{master.name} grew to {size} bytes with the new mix at CRF {crf}")
            # Both the mix and the AAC file must pass QA before the master goes into media/.
            self.qa_audio(audio, self.out / "qa.txt")
            self.qa_audio(temp, self.out / "qa_mp4.txt")
            music = ", +music" if (self.src / "score.json").is_file() else ""
            foley = ", +foley" if (self.src / "events.json").is_file() else ""
            detail = f"{music}{foley}, mix tp {peak:.2f} dBTP, encode {encoded_peak:.2f} dBTP"
        move_into(temp, master)
        print(f"{OK} {rel(master)}  {size / 1e6:.2f} MB  (crf {crf}{detail})")
        self.poster_and_preview()

        sheet = self.out / "sheet.png"
        if self.uv and self.uv_run(["pillow"], ROOT / "tools" / "sheet.py", self.hfmp4, sheet, 5, 2, 384,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode == 0:
            print(f"{OK} sheet {rel(sheet)}")
        else:
            self.ff("-y", "-i", self.hfmp4, "-vf", "fps=2,scale=384:-1,tile=5x2", "-frames:v", 1, sheet)
            print(f"{OK} sheet {rel(sheet)} (no timestamps)")

    def poster_and_preview(self):
        w, h = self.spec["out_w"], self.spec["out_h"]
        jpg = self.media / f"poster{self.suffix}.jpg"
        select = f"select=eq(n\\,{self.spec['poster_frame']}),scale={w}:{h}:flags=lanczos"
        for quality in (2, 3, 4, 5, 6, 7, 8, 10, 12, 15):
            self.ff("-y", "-i", self.hfmp4, "-vf", select, "-frames:v", 1, "-q:v", quality, jpg)
            size = jpg.stat().st_size
            if size <= self.spec["poster_bytes"]:
                break
        else:
            raise RenderError(f"{jpg.name} is still {size} bytes at q {quality}")
        print(f"{OK} {rel(jpg)}  {size // 1000} KB (q {quality})")

        start = self.spec["preview"]
        if start is None:
            return
        w, h = styles.PREVIEW["size"]
        duration, cap = styles.PREVIEW["seconds"], styles.PREVIEW["bytes"]
        preview, temp = self.media / "preview.mp4", self.out / "preview.tmp.mp4"
        for crf in range(24, 39, 2):
            self.ff("-y", "-ss", f"{start:g}", "-i", self.hfmp4, "-t", f"{duration:g}", "-vf",
                    f"scale={w}:{h}:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-preset", "slow", "-profile:v", "high",
                    "-crf", crf, "-g", 30, "-r", self.fps, "-threads", 1, "-an", "-movflags", "+faststart", temp)
            size = temp.stat().st_size
            if size <= cap:
                break
        else:
            raise RenderError(f"preview.mp4 is still {size} bytes at CRF {crf} (budget {cap})")
        move_into(temp, preview)
        print(f"{OK} {rel(preview)}  {size // 1000} KB (crf {crf}, {start:g}–{start + duration:g} s)")

    def run(self):
        self.prepare()
        if self.args.stamp:
            print(blender_stamp(self.blender, self.src))
            return
        for path in (self.stage.parent, self.out, self.media):
            path.mkdir(parents=True, exist_ok=True)
        lock = self.stage.with_suffix(".lock")
        try:
            os.mkdir(lock)
        except FileExistsError:
            raise RenderError(f"another render of '{self.label}' holds {lock} (remove it if that render is dead)") from None
        try:
            if not self.blender:
                self.stage_project()
            if self.args.stage_only:
                self.stage_instructions()
            else:
                self.render()
        finally:
            with suppress(FileNotFoundError):
                lock.rmdir()


def main(argv):
    try:
        Swatch(parse_args(argv)).run()
    except (RenderError, OSError, ValueError) as e:
        print(f"{NO} {e}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as e:
        print(f"{NO} {Path(e.cmd[0]).name} failed (exit {e.returncode})", file=sys.stderr)
        return 128 - e.returncode if e.returncode < 0 else e.returncode
    except KeyboardInterrupt:
        return 130
    return 0


def interrupted(_signum, _frame):
    raise KeyboardInterrupt


if __name__ == "__main__":
    os.environ.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            with suppress(OSError, ValueError):
                stream.reconfigure(encoding="utf-8", errors="replace")
    signal.signal(signal.SIGTERM, interrupted)
    if sys.platform == "win32":
        signal.signal(signal.SIGBREAK, interrupted)
    sys.exit(main(sys.argv[1:]))
