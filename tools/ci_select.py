"""Which groups of tools/ci.sh a change needs: tools/ci.sh --changed [base] runs them (stdlib only, and bash).

usage: python3 tools/ci_select.py [base] [--why]   the groups, one a line, in the order of the group table
       python3 tools/ci_select.py --check          tools/ci-paths.txt and tools/ci.sh's files against the repo
       python3 tools/ci_select.py --suggest        each line of tools/ci-paths.txt as --check says it must be

The change is what differs between HEAD's merge base with base (origin/main unless given) and the working tree, files
not yet added to git included. Each changed path runs the groups of every line of tools/ci-paths.txt it matches, and
the table's "always" groups run whatever changed. A path that no line matches runs every group, and so does a line
that names ALL: when in doubt, more. Some files are read for what changed inside them, not by their name:
  - tools/ci.sh and the files it sources, tools/ci/lib.sh (the helpers) and tools/ci/groups/<group>.sh (a group each,
    with the helpers only it calls): read as one script (class Virtual: their lines in the order bash reads them,
    each known by its file and line). A change inside a group's function runs that group; inside a helper, the groups
    that call it; in a comment just above a function, that function's groups; anywhere else (tools/ci.sh's top, its
    dispatch) every group. A file taken out, or one tools/ci.sh does not source, runs every group; a new one is a
    change of all its lines;
  - tools/ci/py/<group>/…: that group's Python, which its file runs (python3 "$ROOT/tools/ci/py/<group>/<name>.py"):
    a change, a new file or one taken out runs that group; one in a folder that is no group, every group. A file at
    the top of tools/ci/py/ goes by its line of the table, as any other;
  - tools/ci-shards.txt: a group it adds runs; a change to the seconds runs nothing more.
The group table is tools/ci-shards.txt, or OVH_CI_SHARDS when tools/ci.sh runs another; OVH_CI_PATHS another path table
(tools/ci.sh's own checks use both). --why says on stderr, for each path, what it runs.
--check: each group the path table names is a group of tools/ci-shards.txt; each pattern matches a file git tracks;
each group is defined in its own tools/ci/groups/<group>.sh and nowhere else, no function is defined twice, each file
there is a group's, and tools/ci/lib.sh and the group files hold only functions and comments (sourcing them only
defines); bash finds every group's function in that one script, a line inside each one maps to that group alone, and
the dispatch maps to every group. Each .py file of tools/ci/py/<group>/ is in the folder of a group of the table, and
that group's file names it in code, no other file of tools/ci.sh's (so a change to it needs that group alone).
tools/ci.sh and the group files hold no Python of their own beyond a one-line python3 -c: no heredoc that is a Python
program (python3 - <<'PY', python3 <<'PY', one that writes a .py file, a delimiter PY…; data a heredoc feeds a Python
file is fine) and no python3 -c over several lines; that Python goes in a file of tools/ci/py/<group>/
(tools/ci/lib.sh is not read: its px_are stays). And
each narrow line covers what its files reach (class Reach): from each
file, what imports it or names it in code (a .py file's strings but its docstrings; a script's lines but its comments;
tools/ci.sh's files are not among these; a module of tools/ is imported by its one name: tools/x.py as x, a package's
tools/assets/ledger.py as assets.ledger, by from assets import ledger, import assets.ledger or from assets.ledger
import …, and its __init__.py by any of them), and on from those; then the bin/vh commands that name any of them (bash says
where bin/vh's functions start; a function goes to the case arms that call it, a line at the top outside an arm to
every command) and the groups that run those commands (a group's own lines and its Python in tools/ci/py/<group>/),
and the groups whose lines in tools/ci.sh's files name any of them (its dispatch left out: it only picks the groups).
A file is named by
its name when no other file has it, else by its folder and name, or by its name from its own folder; a line's other
files by its folder (folder/, or the string "folder") or, for one file at the top, by its name. A line that misses a
group it reaches fails, and so does one that reaches every group. Not seen: a name built at run time (bin/vh's
tools/film/$tool.mjs), bin/vh <command> run from inside Python, a file read by a path that never spells its name.
--suggest prints what each line must name (ALL: take it out).
Exit: 0 · 1 --check found a problem · 2 no such base, not a git checkout, or a table that cannot be read.
"""
import ast, json, os, re, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CI = "tools/ci.sh"
CI_LIB = "tools/ci/lib.sh"
CI_GROUPS = "tools/ci/groups"
CI_PY = "tools/ci/py"
SHARDS = "tools/ci-shards.txt"
PATHS = "tools/ci-paths.txt"
ALL = "ALL"


class Stop(Exception):   # exit 2
    pass


def git(*a, ok=False):
    p = subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True)
    if p.returncode and not ok:
        raise Stop(f"git {' '.join(a[:3])}: {(p.stderr or p.stdout).strip()[:300]}")
    return p.stdout if p.returncode == 0 else ""


def table_groups_text(text):
    """The groups of a group table's text, in its order."""
    return [ln.split()[0] for ln in (x.split("#")[0].strip() for x in text.splitlines()) if ln]


def table_groups(path):
    try:
        return table_groups_text(Path(path).read_text(encoding="utf-8"))
    except OSError as e:
        raise Stop(f"{path}: {e.strerror}")


def glob_re(pattern):
    """A path pattern as a regular expression: ** any run of characters, * and ? within one folder."""
    out, i = "", 0
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out, i = out + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            out, i = out + ".*", i + 2
        elif c == "*":
            out, i = out + "[^/]*", i + 1
        elif c == "?":
            out, i = out + "[^/]", i + 1
        else:
            out, i = out + re.escape(c), i + 1
    return re.compile(out + r"\Z")


def path_table(path):
    """(always groups, [(pattern, regex, groups)]) of the path table."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError as e:
        raise Stop(f"{path}: {e.strerror}")
    always, rows = [], []
    for line in text.splitlines():
        words = line.split("#")[0].split()
        if not words:
            continue
        if words[0] == "always":
            always += words[1:]
        else:
            rows.append((words[0], glob_re(words[0]), words[1:]))
    return always, rows


# ---- tools/ci.sh: which function a line is in, and which groups that means ----

def is_ci(path):
    """Whether path is one of the files tools/ci.sh is read from: itself, tools/ci/lib.sh, a tools/ci/groups/*.sh."""
    return path in (CI, CI_LIB) or (path.startswith(CI_GROUPS + "/") and path.endswith(".sh") and "/" not in path[len(CI_GROUPS) + 1:])


def py_group(path):
    """The folder of tools/ci/py/ a path is under (tools/ci/py/<group>/…: that group's Python), or None (a file at the
    top of tools/ci/py/, or elsewhere)."""
    rest = path[len(CI_PY) + 1:] if path.startswith(CI_PY + "/") else ""
    return rest.split("/")[0] if "/" in rest else None


class Virtual:
    """tools/ci.sh as bash reads it, one script: its own lines, with tools/ci/lib.sh's after the line that sources it and
    the group files' (tools/ci/groups/*.sh, by name) after the line that sources them. A file it does not source is not
    in it. lines[v - 1] is line v; place[v - 1] the (file, line) it came from; of[file] the lines a file's lines are."""

    def __init__(self, root=ROOT):
        root = Path(root)
        self.lines, self.place, self.of, self.start = [], [], {}, {}
        own = self.read(root, CI)
        code = [re.sub(r"(^|\s)#.*$", "", x) for x in own or []]
        at_lib = next((i for i, x in enumerate(code, 1) if CI_LIB in x), None)
        at_groups = next((i for i, x in enumerate(code, 1) if CI_GROUPS + "/" in x), None)
        groups = sorted(p.relative_to(root).as_posix() for p in (root / CI_GROUPS).glob("*.sh") if p.is_file())
        for n, x in enumerate(own or [], 1):
            self.add(CI, n, x)
            if n == at_lib:
                self.add_file(root, CI_LIB)
            if n == at_groups:
                for g in groups:
                    self.add_file(root, g)
        self.files = list(self.of)
        self.text = "\n".join(self.lines) + "\n"

    @staticmethod
    def read(root, rel):
        try:
            text = (root / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return None
        return text[:-1].split("\n") if text.endswith("\n") else text.split("\n") if text else []

    def add(self, rel, n, x):
        self.start.setdefault(rel, len(self.lines) + 1)
        self.of.setdefault(rel, []).append(len(self.lines) + 1)
        self.lines.append(x)
        self.place.append((rel, n))

    def add_file(self, root, rel):
        self.start.setdefault(rel, len(self.lines) + 1)
        self.of.setdefault(rel, [])
        for n, x in enumerate(self.read(root, rel) or [], 1):
            self.add(rel, n, x)

    def line(self, rel, n):
        """The line of the script that line n of file rel is; n = 0 the one just above its first, past its end the one
        just below its last."""
        vs = self.of[rel]
        if not vs:
            return self.start[rel] - (1 if n < 1 else 0)
        return vs[0] - 1 if n < 1 else vs[-1] + 1 if n > len(vs) else vs[n - 1]

    def runs(self, rel, a, b):
        """Lines a to b of file rel as runs of the script's lines, each one stretch (tools/ci.sh's lines around the ones
        it sources are two)."""
        vs = [self.line(rel, n) for n in range(a, b + 1)]
        out = []
        for v in vs:
            if out and v == out[-1][1] + 1:
                out[-1][1] = v
            else:
                out.append([v, v])
        return out


def functions(text, cut=None, what=CI):
    """{name: (first, last)} line numbers of a bash script's functions. bash says where each starts (extdebug), sourcing
    the file up to its dispatch (cut: tools/ci.sh's line that starts usage=), which only defines; set -e is taken out of
    the copy so nothing stops it half way. A function ends at the last line that is a lone } before the next one starts."""
    lines = text.split("\n")
    if cut is None:
        cut = next((i for i, x in enumerate(lines) if x.startswith("usage=")), len(lines))
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, "top.sh")
        with open(f, "w", encoding="utf-8") as h:
            top = [re.sub(r"^set -([a-z]+)( -o pipefail| pipefail)?\s*$", r"set +\1", x) for x in lines[:cut]]
            top[0] = "set --; " + top[0]   # no arguments, on the first line so the lines keep their numbers
            h.write("\n".join(top) + "\n")
        p = subprocess.run(["bash", "-c", 'shopt -s extdebug; source "$1" >/dev/null 2>&1 </dev/null; '
                            'for f in $(compgen -A function); do declare -F "$f"; done', "_", f],
                           capture_output=True, text=True, cwd=d)
    starts = []
    for m in re.finditer(r"^(\S+) (\d+) ", p.stdout, re.M):
        name, s = m.group(1), int(m.group(2))
        # bash 3.2 (macOS's own) gives a line further down for a function with a heredoc in it: the line that defines
        # it is the nearest one above (else below) that says name() — what bash 5 gives
        own = re.compile(rf"^\s*(function\s+)?{re.escape(name)}\s*\(\)")
        if not (1 <= s <= len(lines) and own.match(lines[s - 1])):
            s = next((k for k in range(min(s, len(lines)), 0, -1) if own.match(lines[k - 1])), None) \
                or next((k for k in range(max(s, 1), len(lines) + 1) if own.match(lines[k - 1])), s)
        starts.append((s, name))
    starts.sort()
    if not starts:
        raise Stop(f"{what}: bash found no function in it ({(p.stderr or '').strip()[:200]})")
    out = {}
    for k, (s, name) in enumerate(starts):
        nxt = starts[k + 1][0] if k + 1 < len(starts) else cut + 1
        ends = [i for i in range(s, nxt) if lines[i - 1] == "}"]   # a lone } (a } inside a quoted block comes before it)
        ends = ends or [i for i in range(s, nxt) if re.sub(r"\s#.*$", "", lines[i - 1]).rstrip().endswith("}")]   # or "…; }"
        out[name] = (s, max(ends) if ends else s)
    return out


class Script:
    def __init__(self, text, groups):
        self.lines = text.split("\n")
        self.fns = functions(text)
        self.groups = groups
        self.body = {f: "\n".join(self.lines[a - 1:b]) for f, (a, b) in self.fns.items()}
        inside = set()
        for a, b in self.fns.values():
            inside.update(range(a, b + 1))
        self.top = "\n".join(x for i, x in enumerate(self.lines, 1) if i not in inside and not x.lstrip().startswith("#"))
        self.memo = {}

    def at(self, n):
        """The function line n is in, or None."""
        for f, (a, b) in self.fns.items():
            if a <= n <= b:
                return f
        return None

    def of_function(self, f, seen=()):
        """The groups a change inside function f runs: f itself when it is a group, else the groups that call it."""
        if f in self.groups:
            return {f}
        if f in self.memo:
            return self.memo[f]
        # a call: the name as a word, not after a dot (Python in a group's line calling R.library_checks(lib) is a module's
        # function, not this bash one)
        call = re.compile(rf"(^|[^A-Za-z0-9_.]){re.escape(f)}([^A-Za-z0-9_]|$)", re.M)
        if call.search(self.top):
            return {ALL}   # the top or the dispatch calls it: every run does
        out = set()
        for g, body in self.body.items():
            if g != f and g not in seen and call.search(body):
                out |= self.of_function(g, seen + (f,))
        out = out or {ALL}   # nothing calls it by name: no telling who does
        self.memo[f] = out
        return out

    def comment(self, n):
        return 1 <= n <= len(self.lines) and (not self.lines[n - 1].strip() or self.lines[n - 1].lstrip().startswith("#"))

    def of_hunk(self, a, b, removed):
        """The groups a change runs: lines a to b written (b < a: none, a deletion between b and a), what it took out."""
        if b < a:   # taken out between two lines: within one function, that function; else as at the top
            f = self.at(b)
            if f and f == self.at(a):
                return self.of_function(f)
            return {ALL} if removed == "code" else self.of_line(a) if removed == "comment" else set()
        g = set().union(*(self.of_line(n) for n in range(a, b + 1)))
        if removed == "code" and any(not self.at(n) for n in range(a, b + 1)):
            g = {ALL}   # code taken out at the top
        return g

    def of_line(self, n):
        """The groups a change at line n runs. A comment between functions belongs to the function right below it; a
        blank line between functions to none."""
        f = self.at(n)
        if f:
            return self.of_function(f)
        if 1 <= n <= len(self.lines) and not self.lines[n - 1].strip():
            return set()
        if self.comment(n):
            k = n
            while self.comment(k) and not self.at(k):
                k += 1
            f = self.at(k)
            if f and self.fns[f][0] == k:
                return self.of_function(f)
        return {ALL}


def ci_hunks(base, path=CI):
    """[(first, last, removed)] of each change to path (tools/ci.sh or a file it sources) in the working tree's lines; a
    pure deletion is (n + 1, n) for the lines n and n + 1 it lay between. removed: what the lines it takes out were,
    "code" when any is more than a comment or a blank, else "comment" when any is a comment, else "blank" (or nothing
    taken out). A file base does not have (new, added to git or not) is one change, all of it."""
    if subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"{base}:{path}"], capture_output=True).returncode:
        n = len(Virtual.read(ROOT, path) or [])
        return [[1, n, "blank"]] if n else []
    out = []
    for line in git("diff", "-U0", "--no-color", "--no-ext-diff", base, "--", path).splitlines():
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", line)
        if m:
            c, d = int(m.group(1)), int(m.group(2) if m.group(2) is not None else 1)
            out.append([c, c + d - 1, "blank"] if d else [c + 1, c, "blank"])
        elif out and line.startswith("-") and not line.startswith("---"):
            x = line[1:].strip()
            if x.startswith("#") and out[-1][2] == "blank":
                out[-1][2] = "comment"
            elif x and not x.startswith("#"):
                out[-1][2] = "code"
    return out


def select(base, why):
    if not git("rev-parse", "--is-inside-work-tree", ok=True).strip():
        raise Stop(f"{ROOT} is not a git checkout")
    if not git("rev-parse", "--verify", "-q", f"{base}^{{commit}}", ok=True).strip():
        raise Stop(f"no commit {base} here (git fetch origin, or name another base)")
    mb = git("merge-base", base, "HEAD").strip()
    groups = table_groups(os.environ.get("OVH_CI_SHARDS") or ROOT / SHARDS)
    always, rows = path_table(os.environ.get("OVH_CI_PATHS") or ROOT / PATHS)
    # -z: names as they are (git quotes one with a space or a non-ASCII letter otherwise)
    changed = {x for x in git("diff", "--name-only", "--no-renames", "-z", mb).split("\0") + git("ls-files", "-z", "--others", "--exclude-standard").split("\0") if x}
    say, chosen, script = [], set(always), None
    for p in sorted(changed):
        if is_ci(p):
            if script is None:
                virtual = Virtual()
                script = Script(virtual.text, groups)
            if not (ROOT / p).is_file():
                runs = [("deleted", {ALL})]
            elif p not in virtual.of:
                runs = [(f"not sourced by {CI}", {ALL})]
            else:
                runs = []
                for a, b, removed in ci_hunks(mb, p):
                    where = f"lines {a}-{b}" if b > a else f"line {a}" if b == a else f"between lines {b} and {a}"
                    if b < a:
                        g = script.of_hunk(virtual.line(p, a), virtual.line(p, b), removed)
                    else:
                        g = set().union(*(script.of_hunk(x, y, removed) for x, y in virtual.runs(p, a, b)))
                    runs.append((where, g))
            for where, g in runs:
                chosen |= g
                say.append((f"{p}, {where}", g, ""))
            continue
        if p == SHARDS:
            old = set(table_groups_text(git("show", f"{mb}:{SHARDS}", ok=True)))
            new = set(groups) - old
            chosen |= new
            say.append((p, new, "" if new else "(no group added)"))
            continue
        folder = py_group(p)
        if folder is not None:   # a group's Python: --check sees that only its group's file runs it
            g = {folder} if folder in groups else {ALL}
            chosen |= g
            say.append((p, g, "" if folder in groups else f"{CI_PY}/{folder}/ is no group of {SHARDS}"))
            continue
        hit = [r for r in rows if r[1].match(p)]
        g = set().union(*(set(r[2]) for r in hit)) if hit else {ALL}
        chosen |= g
        say.append((p, g, "" if hit else f"no line of {PATHS} matches it"))
    run = groups if ALL in chosen else [g for g in groups if g in chosen]
    if why:
        w = max([len(s[0]) for s in say] + [20])
        print(f"changed since {base} (merge base {mb[:7]}): {len(changed)} path(s)" if changed else
              f"nothing changed since {base} (merge base {mb[:7]})", file=sys.stderr)
        for where, g, note in say:
            text = "every group" if ALL in g else " ".join(x for x in groups if x in g) or "the always groups"
            print(f"  {where:<{w}}  {text}{': ' + note if note and ALL in g else (' ' + note if note else '')}", file=sys.stderr)
        print(f"always: {' '.join(always)}", file=sys.stderr)
        print(f"so: {'every group' if ALL in chosen else f'{len(run)} of the {len(groups)} groups'}", file=sys.stderr)
    return run


# ---- --check: what a narrow line of the path table must cover ----

CODE = (".py", ".mjs", ".js", ".sh", ".html")
SKIP = ("references/", "projects/")


def code_text(path, text):
    """(what a file's code says, the names in its imports, the modules it imports by their full names): a .py file's
    strings but its docstrings, each part of each name its imports say, and each module they can mean (import a.b:
    a and a.b; from a.b import c: a, a.b and a.b.c, which may be a module or a name in one); a script's or a page's
    text without its comments."""
    if path.endswith(".py"):
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return text, set(), set()
        docs = {id(n.body[0].value) for n in ast.walk(tree)
                if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body
                and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant) and isinstance(n.body[0].value.value, str)}
        strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs]
        names, mods = set(), set()
        prefixes = lambda m: {".".join(m.split(".")[:i]) for i in range(1, m.count(".") + 2)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Import):
                names |= {p for a in n.names for p in a.name.split(".")}
                mods |= {x for a in n.names for x in prefixes(a.name)}
            elif isinstance(n, ast.ImportFrom):
                names |= set((n.module or "").split(".")) | {a.name for a in n.names}
                if n.module and not n.level:
                    mods |= prefixes(n.module) | {f"{n.module}.{a.name}" for a in n.names}
        return "\n".join(strings), names - {""}, mods
    if path.endswith(".html"):
        return re.sub(r"<!--.*?-->", "", text, flags=re.S), set(), set()
    if path.endswith((".js", ".mjs")):
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        return "\n".join(x for x in text.split("\n") if not x.lstrip().startswith("//")), set(), set()
    return "\n".join(re.sub(r"(^|\s)#.*$", "", x) for x in text.split("\n")), set(), set()   # bash


NEEDLE = {}   # a regex's pattern → a plain string each of its matches holds, for a quick test before the regex


def word_rx(word, pattern):
    NEEDLE[pattern] = word
    return re.compile(pattern)


def needle_of(rx):
    return NEEDLE.get(rx.pattern, "")


def name_rx(word):
    """A file name as a whole word of a path."""
    return word_rx(word, rf"(?<![A-Za-z0-9_.-]){re.escape(word)}(?![A-Za-z0-9_-])")


def folder_rx(word):
    """A folder named in code: word/ in a path, or the string "word" on its own (a .py file's strings, a line each)."""
    return word_rx(word, rf"(?<![A-Za-z0-9_.-]){re.escape(word)}/|(?m:^{re.escape(word)}$)")


def root_rx(word):
    """A file at the top of the repository: its name on its own or after ROOT/, not the end of a longer path."""
    return word_rx(word, rf"(?m:^{re.escape(word)}$)|ROOT/{re.escape(word)}|(?<![A-Za-z0-9_./-]){re.escape(word)}(?![A-Za-z0-9_-])")


class VhScript:
    """bin/vh: which of its commands reach a line that names something."""

    def __init__(self, text, commands):
        self.lines = text.split("\n")
        cut = max(i for i, x in enumerate(self.lines) if x.startswith("case "))   # the dispatch, the last case at the top
        self.fns = functions(text, cut, "bin/vh")
        self.commands = commands
        self.fn_at = [None] * (len(self.lines) + 2)
        for f, (a, b) in self.fns.items():
            for n in range(a, b + 1):
                self.fn_at[n] = f
        self.code = [re.sub(r"(^|\s)#.*$", "", x) for x in self.lines]
        self.text = "\n".join(self.code)
        self.memo, self.memo_rx = {}, {}

    def arm(self, n, rx):
        """The commands of the case arms (name|name)) a top-level line names rx in; None for every command (no arm)."""
        out = set()
        for seg in self.code[n - 1].split(";;"):
            m = rx.search(seg)
            if not m:
                continue
            labels = re.findall(r"(?:^|[\s(])([A-Za-z0-9*|-]+)\)", seg[:m.start()])
            known = set(labels[-1].split("|")) & self.commands if labels else set()
            if not known or "*" in labels[-1]:
                return None
            out |= known
        return out

    def of_function(self, f, seen=()):
        """The commands that reach function f: the arms that call it, and the commands of the functions that do; None
        for every command (the top calls it outside an arm, or nothing calls it by name)."""
        if f in self.memo:
            return self.memo[f]
        call, out = name_rx(f), set()
        for n, x in enumerate(self.code, 1):
            g = self.fn_at[n]
            if g == f or g in seen or not call.search(x):
                continue
            r = self.of_function(g, seen + (f,)) if g else self.arm(n, call)
            if r is None:
                out = None
                break
            out |= r
        out = out if out else None
        if not seen:
            self.memo[f] = out
        return out

    def commands_naming(self, rx):
        """The commands that reach a line of bin/vh naming rx; None for every command; set() when no line does."""
        if rx.pattern in self.memo_rx:
            return self.memo_rx[rx.pattern]
        out = set()
        if rx.search(self.text):
            for n, x in enumerate(self.code, 1):
                if not rx.search(x):
                    continue
                f = self.fn_at[n]
                r = self.of_function(f) if f else self.arm(n, rx)
                if r is None:
                    out = None
                    break
                out |= r
        self.memo_rx[rx.pattern] = out
        return out


class Reach:
    """Which groups a change to a file reaches: through the files that import it or name it (and those that import or
    name them, on and on), bin/vh's commands that name one of them and the groups that run those commands, and the
    groups of tools/ci.sh that name one. A file is named by its name when no other file has that name, else by its
    folder and name (or by its name from a file in the same folder). A module of tools/ is imported by its full name
    (module); another .py file by its name, when that is unique or the importer is beside it or names its folder."""

    def __init__(self, groups):
        self.groups = groups
        names = [f for f in git("ls-files", "-z").split("\0") if f and not f.startswith(SKIP) and "/node_modules/" not in f]
        self.files = names
        self.code, self.imports, self.mods = {}, {}, {}
        for f in names:
            if f.endswith(CODE) and not is_ci(f):
                try:
                    self.code[f], self.imports[f], self.mods[f] = code_text(f, (ROOT / f).read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError):
                    pass
        count = {}
        for f in names:
            count[Path(f).name] = count.get(Path(f).name, 0) + 1
        self.unique = {n for n, c in count.items() if c == 1}
        stems = {}
        for f in names:
            if f.endswith(".py"):
                stems[Path(f).stem] = stems.get(Path(f).stem, 0) + 1
        self.unique_stem = {n for n, c in stems.items() if c == 1}
        # a module of tools/ by the one name it is imported by (tools/ is first on the path): tools/x.py is x; in a
        # package (a folder of tools/ with an __init__.py) tools/assets/ledger.py is assets.ledger, its __init__.py assets
        pkgs = {f.split("/")[1] for f in names if f.count("/") == 2 and f.startswith("tools/") and f.endswith("/__init__.py")}
        self.module = {}
        for f in names:
            parts = f[:-3].split("/") if f.endswith(".py") else []
            if len(parts) == 2 and parts[0] == "tools":
                self.module[f] = parts[1]
            elif len(parts) == 3 and parts[0] == "tools" and parts[1] in pkgs:
                self.module[f] = parts[1] if parts[2] == "__init__" else f"{parts[1]}.{parts[2]}"
        self.ci = Script(Virtual().text, groups)
        # tools/ci.sh's lines (with the files it sources), but their comments and its dispatch (from usage= on: it picks
        # which groups run, the groups' code is above it)
        disp = next((i for i, x in enumerate(self.ci.lines) if x.startswith("usage=")), len(self.ci.lines))
        self.ci_code = ["" if x.lstrip().startswith("#") or i >= disp else x for i, x in enumerate(self.ci.lines)]
        self.ci_text = "\n".join(self.ci_code)
        try:
            commands = {c["name"] for c in json.loads((ROOT / "tools/commands.json").read_text(encoding="utf-8"))["commands"]}
        except (OSError, ValueError, KeyError):
            commands = set()
        self.vh = VhScript((ROOT / "bin/vh").read_text(encoding="utf-8"), commands)
        self.runs = {g: set() for g in groups}   # the bin/vh commands each group runs (a helper's go to the groups that call it)
        vh_cmd = r"(?:\bvh|bin/vh)[\"']?[\s,(]+[\"']?([a-z][a-z0-9-]*)"
        for f in self.ci.fns:
            gs = self.ci.of_function(f)
            if ALL not in gs:
                cmds = set(re.findall(vh_cmd, self.ci.body[f])) & commands
                for g in gs & set(groups):
                    self.runs[g] |= cmds
        for f in names:   # and its Python (tools/ci/py/<group>/), as when it was written into the group's own lines
            g = py_group(f)
            if g in self.runs and f.endswith(".py"):
                try:
                    self.runs[g] |= set(re.findall(vh_cmd, (ROOT / f).read_text(encoding="utf-8"))) & commands
                except (OSError, UnicodeDecodeError):
                    pass
        self.memo_users, self.memo_direct = {}, {}

    def file_rx(self, f):
        p = Path(f)
        return name_rx(p.name) if p.name in self.unique else word_rx(f"{p.parent.name}/{p.name}", re.escape(f"{p.parent.name}/{p.name}"))

    def users(self, node, rx):
        """The code files that use node: name it (rx), name it from its own folder, or import it."""
        if node in self.memo_users:
            return self.memo_users[node]
        p, out = Path(node), []
        bare = name_rx(p.name)
        stem = p.stem if node.endswith(".py") else None
        needle = needle_of(rx)
        for u, text in self.code.items():
            if u == node:
                continue
            same = Path(u).parent == p.parent and not node.startswith("token:")
            if node in self.module:   # a module of tools/: by its full name (from assets import ledger, import assets.ledger …)
                imp = self.module[node] in self.mods[u]
            else:
                imp = stem and stem in self.imports[u] and (stem in self.unique_stem or same or p.parent.name in self.imports[u])
            if imp or (needle in text and rx.search(text)) or (same and p.name in text and bare.search(text)):
                out.append(u)
        self.memo_users[node] = out
        return out

    def direct(self, node, rx):
        """{group: how} the lines of tools/ci.sh and the commands of bin/vh that name node (rx) reach."""
        if node in self.memo_direct:
            return self.memo_direct[node]
        got = {}
        if rx.search(self.ci_text):
            for n, x in enumerate(self.ci_code, 1):
                if x and rx.search(x):
                    for g in self.ci.of_line(n):
                        got.setdefault(g, CI)
        cmds = self.vh.commands_naming(rx)
        if cmds is None:
            got[ALL] = "bin/vh, outside any one command"
        else:
            for g in self.groups:
                if self.runs[g] & cmds:
                    got.setdefault(g, f"bin/vh {sorted(self.runs[g] & cmds)[0]}")
        self.memo_direct[node] = got
        return got

    def reach(self, start, rx=None):
        """{group: how it is reached} for a change to start (a path, or token:… with rx for what a row names); ALL among
        the groups when every group is."""
        got, seen = {}, {start}
        queue = [(start, rx or self.file_rx(start), start.replace("token:", ""))]
        while queue and ALL not in got:
            node, nrx, chain = queue.pop(0)
            for g, why in self.direct(node, nrx).items():
                got.setdefault(g, f"{chain} ← {why}")
            for u in self.users(node, nrx):
                if u not in seen:
                    seen.add(u)
                    queue.append((u, self.file_rx(u), f"{chain} ← {u}"))
        return got


def row_reach(reach, pattern, files):
    """{group: how} a change to the files a row matches reaches: each code file by itself, the rest by what names the
    row's folder (or its one file)."""
    got = {}
    for f in files:
        if f.endswith(CODE):
            for g, why in reach.reach(f).items():
                got.setdefault(g, why)
    if any(not f.endswith(CODE) for f in files):
        lit = re.split(r"[*?]", pattern)[0].rstrip("/")
        if lit == pattern:   # one file
            rx = reach.file_rx(lit) if "/" in lit else root_rx(lit)
        else:
            rx = folder_rx(lit[len("tools/"):] if lit.startswith("tools/") else lit.split("/")[0])
        for g, why in reach.reach("token:" + pattern, rx).items():
            got.setdefault(g, why)
    return got


def suggest():
    """Each line of the path table as its files' reach says it should be: the groups it must name, or ALL."""
    groups = table_groups(ROOT / SHARDS)
    always, rows = path_table(ROOT / PATHS)
    reach = Reach(groups)
    for pat, rx, gs in rows:
        if ALL in gs:
            print(f"{pat:<28}ALL")
            continue
        got = row_reach(reach, pat, [f for f in reach.files if rx.match(f)])
        need = "ALL" if ALL in got else " ".join(g for g in groups if g in got and g not in always)
        print(f"{pat:<28}{need}" + ("" if need == "ALL" or set(need.split()) <= set(gs) else "   # was: " + " ".join(gs)))
    return 0


def layout(virtual, script, groups):
    """What tools/ci.sh's files break of their layout: each group of the table defined in its own tools/ci/groups/
    <group>.sh and nowhere else, no function defined twice (bash keeps the last), each file there a group's, and
    tools/ci/lib.sh and the group files nothing but functions and comments (sourcing them only defines)."""
    out = []
    where = lambda v: "%s:%d" % virtual.place[v - 1]
    for g in groups:
        f = f"{CI_GROUPS}/{g}.sh"
        if f not in virtual.of:
            out.append(f"{f}: no such file (each group of {SHARDS} is a file of {CI_GROUPS}/ named after it)")
        elif g in script.fns and virtual.place[script.fns[g][0] - 1][0] != f:
            out.append(f"{f} does not define {g}: {where(script.fns[g][0])} does")
    defs = {}
    for v, x in enumerate(virtual.lines, 1):
        m = re.match(r"(?:function\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*\(\)", x)
        if m and m.group(1) in script.fns:
            defs.setdefault(m.group(1), []).append(v)
    out += [f"{name} is defined {len(vs)} times ({', '.join(where(v) for v in vs)}): bash keeps the last"
            for name, vs in defs.items() if len(vs) > 1]
    out += [f"{f}: no group of {SHARDS} is named so" for f in virtual.files
            if f.startswith(CI_GROUPS + "/") and f[len(CI_GROUPS) + 1:-3] not in groups]
    for v, x in enumerate(virtual.lines, 1):
        f = virtual.place[v - 1][0]
        if f != CI and x.strip() and not x.lstrip().startswith("#") and not script.at(v):
            out.append(f"{where(v)}: code outside a function ({CI_LIB} and the group files only define functions)")
    return out


def py_layout(virtual, groups, root=ROOT):
    """What the Python of tools/ci/py/<group>/ breaks of its layout: each .py file in the folder of a group of the
    table (none at the top of tools/ci/py/), named in code (not a comment) by that group's file and by no other file of
    tools/ci.sh's, so that a change to it needs that group alone (what tools/ci.sh --changed runs). [problems], the
    number of files."""
    out, files = [], sorted(p.relative_to(root).as_posix() for p in (Path(root) / CI_PY).glob("*/**/*.py") if p.is_file())
    loose = sorted(p.relative_to(root).as_posix() for p in (Path(root) / CI_PY).glob("*.py") if p.is_file())
    out += [f"{f}: in no group's folder (the group whose file runs it: {CI_PY}/<group>/{Path(f).name})" for f in loose]
    code = [re.sub(r"(^|\s)#.*$", "", x) for x in virtual.lines]
    for f in files:
        g = py_group(f)
        if g not in groups:
            out.append(f"{f}: {CI_PY}/{g}/ is no group of {SHARDS} (a group's Python goes in {CI_PY}/<group>/)")
            continue
        own = f"{CI_GROUPS}/{g}.sh"
        at = [virtual.place[v - 1] for v, x in enumerate(code, 1) if f in x]
        if not any(rel == own for rel, _ in at):
            out.append(f"{f}: {own} does not run it (it names it by its path: python3 \"$ROOT/{f}\")")
        out += [f"{rel}:{n} names {f} too: tools/ci.sh --changed runs {g} alone for it (a Python two groups run goes "
                f"in neither's folder)" for rel, n in at if rel != own]
    return out, len(files)


def bash_code(lines):
    """A bash file's lines as code: [(the line with its quoted text, its comment and the bodies of the heredocs it opens
    blanked (quotes kept); [(column, delimiter, "-" or "")] of those heredocs; {column of a quote it opens: the line
    number that quote closes on, None if never})]. Knows '…', "…", $'…', $( ) and ` ` (also inside "…"), (( )) and
    $(( )), comments, backslashes and here-strings: enough for tools/ci.sh's files."""
    out, stack, n = [], [], 0   # stack: [kind, the quote's record, depth of ( ) inside a $( )]
    while n < len(lines):
        x = lines[n]
        code, docs, opens, j = list(x), [], {}, 0
        while j < len(x):
            c = x[j]
            top = stack[-1][0] if stack else "code"
            if top in ("sq", "dsq"):   # '…' and $'…' (where \' does not close it)
                if top == "dsq" and c == "\\":
                    code[j:j + 2] = " " * len(code[j:j + 2]); j += 2; continue
                if c == "'":
                    stack.pop()[1]["close"] = n + 1
                else:
                    code[j] = " "
                j += 1; continue
            if top == "dq":
                if c == "\\":
                    code[j:j + 2] = " " * len(code[j:j + 2]); j += 2; continue
                if c == '"':
                    stack.pop()[1]["close"] = n + 1
                elif x.startswith("$(", j) and not x.startswith("$((", j):
                    stack.append(["cmd", {}, 0]); j += 2; continue
                elif c == "`":
                    stack.append(["bt", {}, 0])
                else:
                    code[j] = " "
                j += 1; continue
            # code: the top level, inside $( ) or ` `
            if c == "\\":
                j += 2; continue
            if c == "#" and (j == 0 or x[j - 1] in " \t;&|()"):
                code[j:] = " " * (len(x) - j); break
            if c in "'\"" or x.startswith("$'", j):
                k = j + (c == "$")
                opens[k] = {}
                stack.append(["dsq" if c == "$" else "sq" if c == "'" else "dq", opens[k], 0]); j = k + 1; continue
            m = re.match(r"\$?\(\(.*?\)\)", x[j:])
            if m:   # arithmetic: a << in it is a shift
                code[j:j + len(m.group(0))] = " " * len(m.group(0)); j += len(m.group(0)); continue
            if x.startswith("$(", j):
                stack.append(["cmd", {}, 0]); j += 2; continue
            if top == "cmd" and c in "()":
                if c == "(":
                    stack[-1][2] += 1
                elif stack[-1][2]:
                    stack[-1][2] -= 1
                else:
                    stack.pop()
                j += 1; continue
            if c == "`":
                if top == "bt":
                    stack.pop()
                else:
                    stack.append(["bt", {}, 0])
                j += 1; continue
            if x.startswith("<<<", j):
                j += 3; continue
            m = re.match(r"<<(-?)\s*\\?(['\"]?)([A-Za-z_][A-Za-z0-9_]*)\2", x[j:])
            if m:
                docs.append((j, m.group(3), m.group(1)))
                j += len(m.group(0)); continue
            j += 1
        out.append(("".join(code), docs, opens))
        n += 1
        if not stack or stack[-1][0] in ("cmd", "bt"):   # (a newline inside quotes: the line goes on)
            for _, delim, strip in docs:   # their bodies: not code
                while n < len(lines) and (lines[n].lstrip("\t") if strip else lines[n]) != delim:
                    out.append(("", [], {})); n += 1
                out.append(("", [], {})); n += 1
    return [(code, docs, {k: v.get("close") for k, v in opens.items()}) for code, docs, opens in out]


PY_WORD = r"(?<![\w./-])python(?:3(?:\.\d+)?)?(?![\w.-])"   # python, python3, python3.11
PY_OPTS = r"(?:\s+(?:-[WX]\s*[^\s-]\S*|-[A-Za-z]+))*"   # options before -c: -I, -u, -W ignore, -X dev …


def stdin_program(cmd):
    """Whether the python command in cmd (bash_code's text of one command, up to its heredoc) takes its program from
    stdin: its first argument that is no option is -, or it has none (python3 - "$x", uv run … python -). Not when it
    runs a file or -c: the heredoc is then the program's data."""
    m = None
    for m in re.finditer(PY_WORD, cmd):
        pass
    if m is None:
        return False
    words, i = cmd[m.end():].split(), 0
    while i < len(words):
        w = words[i]
        if w == "-" or w.startswith("-)"):   # (… python3 -) <<'PY': the subshell's stdin
            return True
        if w in ("-c", "-m") or not w.startswith("-"):   # -c, -m or a file ("…" blanked): the heredoc is data
            return False
        i += 2 if w in ("-W", "-X") else 1
    return True


def inline_python(virtual):
    """Python written into tools/ci.sh or a group file instead of a file of tools/ci/py/<group>/: a heredoc that is a
    Python program (python3 - <<'PY', python3 <<'PY', a heredoc that writes a .py file, or a delimiter PY…) and a
    python3 -c whose program runs over several lines (also when it starts on the next line, after a -c that ends its line). A one-line
    python3 -c stays, and so does a heredoc fed as data to a Python file. tools/ci/lib.sh is not read: its px_are keeps
    its Python where it is, since lib.sh needs no file beside it."""
    out = []
    for rel in virtual.files:
        if rel == CI_LIB:
            continue
        lines = [virtual.lines[v - 1] for v in virtual.of[rel]]
        parsed = bash_code(lines)
        g = Path(rel).stem if rel.startswith(CI_GROUPS + "/") else "<group>"
        put = f"put it in {CI_PY}/{g}/<name>.py and run that file"
        for n, (code, docs, opens) in enumerate(parsed, 1):
            for col, delim, _ in docs:
                start = max((m.end() for m in re.finditer(r"&&|\|\||[;|({`]", code[:col])), default=0)   # its command
                if stdin_program(code[start:col]) or re.search(r">>?\s*\S*\.py\b", lines[n - 1][start:]) or delim.startswith("PY"):
                    out.append(f"{rel}:{n}: Python in a heredoc (<<{delim}): {put}")
            for m in re.finditer(PY_WORD + PY_OPTS + r"\s+-c(?:\s+(?=\$?['\"])|\s*\\$)", code):
                if code[m.end() - 1] == "\\":   # -c \ and the program on the next line
                    nxt = parsed[n][0] if n < len(parsed) else ""
                    k = len(nxt) - len(nxt.lstrip())
                    k += nxt[k:k + 1] == "$"
                    if n < len(parsed) and k in parsed[n][2] and parsed[n][2][k] != n + 1:
                        out.append(f"{rel}:{n + 1}: a python3 -c over several lines: {put}")
                    continue
                k = m.end() + (code[m.end()] == "$")
                if opens.get(k, n) != n:
                    out.append(f"{rel}:{n}: a python3 -c over several lines: {put}")
    return out


def check():
    problems = []
    groups = table_groups(ROOT / SHARDS)
    always, rows = path_table(ROOT / PATHS)
    named = always + [g for r in rows for g in r[2]]
    problems += [f"{PATHS}: {g} is no group of {SHARDS}" for g in sorted(set(named)) if g != ALL and g not in groups]
    tracked = git("ls-files", "-z").split("\0")
    problems += [f"{PATHS}: {pat} matches no file git tracks" for pat, rx, _ in rows if not any(rx.match(f) for f in tracked)]
    # a narrow line covers every group its files reach (Reach): one that reaches more says which and how
    reach = Reach(groups)
    for pat, rx, gs in rows:
        if ALL in gs:
            continue
        got = row_reach(reach, pat, [f for f in reach.files if rx.match(f)])
        if ALL in got:
            problems.append(f"{PATHS}: {pat} reaches every group ({got[ALL]}): make it ALL or take the line out")
            continue
        miss = [g for g in groups if g in got and g not in gs and g not in always]
        if miss:
            problems.append(f"{PATHS}: {pat} also reaches {', '.join(miss)} (" + "; ".join(f"{g}: {got[g]}" for g in miss[:3]) + ")")
    virtual = Virtual()
    script = Script(virtual.text, groups)
    problems += layout(virtual, script, groups)
    py_problems, n_py = py_layout(virtual, groups)
    problems += py_problems + inline_python(virtual)
    for g in groups:
        if g not in script.fns:
            problems.append(f"{CI}: bash finds no function {g}")
            continue
        a, b = script.fns[g]
        mid = (a + b) // 2
        if script.of_line(mid) != {g}:
            problems.append(f"{CI}: line {mid}, inside {g}, maps to {sorted(script.of_line(mid))}")
    disp = next((i for i, x in enumerate(script.lines, 1) if x.startswith("usage=")), None)
    if disp is None or script.of_line(disp) != {ALL}:
        problems.append(f"{CI}: the dispatch (usage=…) does not map to every group")
    if problems:
        print("\n".join(problems))
        return 1
    print(f"{PATHS}: {len(rows)} patterns, each matching a tracked file, naming groups of {SHARDS}, each narrow one every "
          f"group its files reach (imports, names, bin/vh commands, {CI}); {CI}: bash finds "
          f"all {len(groups)} groups, a line inside each maps to it alone, the dispatch to every group; {CI_PY}: "
          f"{n_py} files, each in its group's folder and run by that group's file alone")
    return 0


def main():
    a = sys.argv[1:]
    try:
        if a == ["--check"]:
            sys.exit(check())
        if a == ["--suggest"]:
            sys.exit(suggest())
        why = "--why" in a
        rest = [x for x in a if x != "--why"]
        if len(rest) > 1 or any(x.startswith("-") for x in rest):
            print(__doc__.split("\n\n")[0], file=sys.stderr)
            sys.exit(2)
        print("\n".join(select(rest[0] if rest else "origin/main", why)))
    except Stop as e:
        print(f"ci_select: {e}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
