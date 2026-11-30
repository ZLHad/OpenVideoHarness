"""tools/'s Python finds its modules one way, and a module has one name (a test of tools/ci.sh's static_checks; not a
bin/vh command).

usage: python3 tools/ci/py/static_checks/module_paths.py

Each .py file git tracks under tools/ and styles/_swatch/, read as Python (ast):
  - sys.path is written only two ways. A module of a package (a folder of tools/ with an __init__.py: assets, audio,
    model3d, scout, web) may have the one header, at its top level:
        if __name__ == "__main__" and not __package__:
            sys.path[0] = str(Path(__file__).resolve().parents[1])
    and one that runs as a file (an if __name__ == "__main__" at its top level) and imports a module of tools/ must have
    it, before the first such import at its top level. CI's Python (tools/ci/py/) and styles/_swatch/'s scripts put
    tools/ itself first: sys.path.insert(0, <…>/tools) ("tools", f"{root}/tools", str(ROOT / "tools"),
    os.path.join(x, "tools"), x + "/tools"). Nothing else writes it: a top-level tool or module is run as
    python3 tools/x.py (tools/ is first then) or imported by one that is. Nor is sys.path reached under another name
    (import sys as s, from sys import path, p = sys.path).
  - a module of a package is imported with its package's name: from assets import ledger, import assets.ledger,
    from audio.mixstate import Build. Not by its bare name (import ledger, from mixstate import Build,
    importlib.import_module("ledger"), __import__("ledger")), not by a relative import, and not the package alone
    (import assets: its __init__.py is empty; the old import assets meant tools/assets/assets.py, which is
    from assets import assets now).
The rules are first tried on examples of each way they once were written, so a check that stopped seeing them fails.
Prints how many files it read (exit 0), or each problem, file:line (exit 1).
"""
import ast, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HEADER = ast.dump(ast.parse('if __name__ == "__main__" and not __package__:\n'
                            '    sys.path[0] = str(Path(__file__).resolve().parents[1])\n').body[0])
WRITES = ("insert", "append", "extend", "remove", "pop", "clear", "reverse", "sort")


def names_tools(e):
    """Whether an expression is a path to tools/ itself (not a folder in it): "tools", f"{root}/tools", x + "/tools",
    str(ROOT / "tools"), os.path.join(x, "tools")."""
    last = lambda s: s.rstrip("/").split("/")[-1] == "tools"
    if isinstance(e, ast.Call) and isinstance(e.func, ast.Name) and e.func.id == "str" and len(e.args) == 1:
        return names_tools(e.args[0])
    if isinstance(e, ast.Constant) and isinstance(e.value, str):
        return last(e.value)
    if isinstance(e, ast.JoinedStr) and e.values and isinstance(e.values[-1], ast.Constant):
        return e.values[-1].value.rstrip("/").endswith("/tools")
    if isinstance(e, ast.BinOp) and isinstance(e.right, ast.Constant) and isinstance(e.right.value, str):
        if isinstance(e.op, ast.Div):
            return e.right.value.rstrip("/") == "tools"
        if isinstance(e.op, ast.Add):
            return e.right.value.rstrip("/").endswith("/tools")
    if isinstance(e, ast.Call) and ast.unparse(e.func) == "os.path.join" and e.args and isinstance(e.args[-1], ast.Constant):
        return isinstance(e.args[-1].value, str) and last(e.args[-1].value)
    return False


def top_level(body):
    """The statements a module runs as it loads: its own, and those inside its top-level if, try, with and loops (not
    inside a function or a class)."""
    for s in body:
        yield s
        if isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for field in ("body", "orelse", "finalbody", "handlers"):
            for x in getattr(s, field, None) or []:
                yield from top_level(x.body if isinstance(x, ast.ExceptHandler) else [x])


def is_main(test):
    """if __name__ == "__main__" (either way round), the test of a module that runs as a file."""
    if not (isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq)):
        return False
    sides = (test.left, test.comparators[0])
    return any(isinstance(x, ast.Name) and x.id == "__name__" for x in sides) and \
        any(isinstance(x, ast.Constant) and x.value == "__main__" for x in sides)


def problems(rel, text, packages, modules, tops):
    """[(line, what)] of one file. packages: the folders of tools/ that are packages; modules: {bare name: package};
    tops: the names of tools/'s top-level modules."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []   # py_compile says so
    out = []
    in_pkg = rel.startswith("tools/") and rel.count("/") == 2 and rel.split("/")[1] in packages
    outside = rel.startswith(("tools/ci/py/", "styles/"))
    sys_names = {"sys"} | {a.asname for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names if a.name == "sys" and a.asname}
    is_syspath = lambda n: isinstance(n, ast.Attribute) and n.attr == "path" and isinstance(n.value, ast.Name) and n.value.id in sys_names
    headers = [s for s in tree.body if isinstance(s, ast.If) and ast.dump(s) == HEADER] if in_pkg else []
    in_header = {id(headers[0].body[0])} if headers else set()
    out += [(s.lineno, f"a second header (the first is at line {headers[0].lineno})") for s in headers[1:]]
    tool = lambda name: name.split(".")[0] in modules or name.split(".")[0] in packages or name.split(".")[0] in tops
    imports_tools = lambda n: (isinstance(n, ast.Import) and any(tool(a.name) for a in n.names)) or \
        (isinstance(n, ast.ImportFrom) and not n.level and bool(n.module) and tool(n.module))
    for n in ast.walk(tree):
        write = None
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and is_syspath(n.func.value) and n.func.attr in WRITES:
            write = n
        elif isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            for t in (n.targets if isinstance(n, ast.Assign) else [n.target]):
                if is_syspath(t) or (isinstance(t, ast.Subscript) and is_syspath(t.value)):
                    write = n
            if write is None and n.value is not None and is_syspath(n.value):
                out.append((n.lineno, f"binds sys.path to a name ({ast.unparse(n)[:60]}): a write through it is not seen"))
        elif isinstance(n, ast.NamedExpr) and is_syspath(n.value):
            out.append((n.lineno, "binds sys.path to a name (:=): a write through it is not seen"))
        elif isinstance(n, ast.Delete) and any(is_syspath(t) or (isinstance(t, ast.Subscript) and is_syspath(t.value)) for t in n.targets):
            write = n
        if write is not None and id(write) not in in_header:
            if not (outside and isinstance(write, ast.Call) and write.func.attr == "insert" and len(write.args) == 2
                    and isinstance(write.args[0], ast.Constant) and write.args[0].value == 0 and names_tools(write.args[1])):
                how = ("the one header (if __name__ == \"__main__\" and not __package__: sys.path[0] = …parents[1]), at the top level"
                       if in_pkg else "sys.path.insert(0, <…>/tools): tools/ itself" if outside else "no sys.path write: python3 tools/x.py has tools/ first")
                out.append((n.lineno, f"writes sys.path ({ast.unparse(write)[:80]}); here only {how}"))
        if isinstance(n, ast.Import):
            for a in n.names:
                head = a.name.split(".")[0]
                if a.name == "sys" and a.asname:
                    out.append((n.lineno, f"import sys as {a.asname}: sys.path under another name (import sys)"))
                elif head in modules and head not in packages:
                    out.append((n.lineno, f"import {a.name}: name its package (from {modules[head]} import {head})"))
                elif head in packages and "." not in a.name:
                    out.append((n.lineno, f"import {a.name}: the package alone (its __init__.py is empty); name the module "
                                          f"(from {head} import <module>{'; tools/' + head + '/' + head + '.py is from ' + head + ' import ' + head if head in modules else ''})"))
        elif isinstance(n, ast.ImportFrom):
            if n.level:
                out.append((n.lineno, f"a relative import (from {'.' * n.level}{n.module or ''} import …): name the package"))
            elif n.module == "sys" and any(a.name == "path" for a in n.names):
                out.append((n.lineno, "from sys import path: sys.path under another name (import sys)"))
            elif n.module and n.module.split(".")[0] in modules and n.module.split(".")[0] not in packages:
                head = n.module.split(".")[0]
                out.append((n.lineno, f"from {n.module} import …: name its package (from {modules[head]}.{n.module} import …)"))
        elif isinstance(n, ast.Call) and ast.unparse(n.func) in ("importlib.import_module", "import_module", "__import__") \
                and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
            head = n.args[0].value.split(".")[0]
            if head in modules and head not in packages:
                out.append((n.lineno, f"{ast.unparse(n)[:60]}: name its package ({modules[head]}.{n.args[0].value})"))
    if in_pkg:   # one that runs as a file and imports tools/'s modules needs the header, before the first of them
        first = min((s.lineno for s in top_level(tree.body) if imports_tools(s)), default=None)
        if headers and first is not None and headers[0].lineno > first:
            out.append((headers[0].lineno, f"the header comes after line {first}'s import of a module of tools/: put it first"))
        if not headers and any(isinstance(s, ast.If) and is_main(s.test) for s in tree.body) and any(imports_tools(n) for n in ast.walk(tree)):
            out.append((first or 1, "runs as a file (if __name__ == \"__main__\") and imports a module of tools/, with no header "
                                    "before it: python3 tools/<package>/x.py has the package's folder first, not tools/"))
    return out


def self_test(packages, modules, tops):
    """Each way the rules must catch, and each they must let through: a check that stopped seeing one fails."""
    H = 'import sys\nfrom pathlib import Path\nif __name__ == "__main__" and not __package__:\n    sys.path[0] = str(Path(__file__).resolve().parents[1])\n'
    bad = {
        "tools/x.py": ["import sys\nsys.path.insert(0, 'tools')\n", "import sys, os\nsys.path.append(os.path.dirname(__file__))\n",
                       "import sys\nfor d in ('a', 'b'):\n    sys.path.insert(0, d)\n", "import sys\nsys.path += ['tools/audio']\n",
                       "import sys\ndel sys.path[0]\n", "import sys\nsys.path[:0] = ['tools']\n", "import sys as s\ns.path.insert(0, 'x')\n",
                       "from sys import path\npath.insert(0, 'x')\n", "import sys\np = sys.path\np.insert(0, 'x')\n",
                       "import importlib\nm = importlib.import_module('ledger')\n", "m = __import__('mixstate')\n",
                       "import ledger\n", "import assets as A\n", "from mixstate import Build\n", "def f():\n    import fetch, json\n"],
        "tools/audio/x.py": ["import sys\nsys.path.insert(0, 'tools/audio')\n", "from . import mix\n",
                             "import sys\nfrom pathlib import Path\nif not __package__:\n    sys.path[0] = str(Path(__file__).resolve().parents[1])\n",
                             "import sys\nfrom pathlib import Path\ndef main():\n    if __name__ == '__main__' and not __package__:\n        sys.path[0] = str(Path(__file__).resolve().parents[1])\n",
                             'from assets import ledger\nif __name__ == "__main__":\n    print(ledger)\n',
                             'def main():\n    import jsonerr\nif __name__ == "__main__":\n    main()\n',
                             'import sys\nfrom pathlib import Path\nfrom audio import mix\nif __name__ == "__main__" and not __package__:\n'
                             '    sys.path[0] = str(Path(__file__).resolve().parents[1])\nif __name__ == "__main__":\n    mix.main()\n',
                             H + H + "from audio import mix\n"],
        "tools/ci/py/g/x.py": ["import sys\nsys.path.insert(0, 'tools/assets')\n", "import sys\nsys.path.insert(0, f'{r}/tools/audio')\n",
                               "import sys, os\nsys.path.insert(0, os.path.join(r, 'tools/audio'))\n", "import sys\nsys.path.append('tools')\n",
                               "import sys\nsys.path.insert(0, r / 'tools' / 'assets')\n", "import sys\nsys.path[0] = 'tools'\n"],
        "styles/_swatch/x.py": ["import sys\nsys.path.insert(0, 'tools/audio')\nimport music\n"],
    }
    good = {
        "tools/x.py": ["from assets import ledger\nimport assets.ledger\nfrom assets.ledger import sha256_file\nfrom audio import mix, sfx as S\n",
                       "def f():\n    from scout import scout as S\n", "import sys\nprint(sys.path, list(sys.path))\nfor p in sys.path:\n    pass\n",
                       "import importlib\nm = importlib.import_module('assets.ledger')\n"],
        "tools/audio/x.py": [H.replace(":\n", ":   # a comment\n", 1) + "from audio import mix\nif __name__ == '__main__':\n    mix.main()\n",
                             "from assets import ledger\n", 'import json\nif __name__ == "__main__":\n    print(json)\n'],
        "tools/ci/py/g/x.py": ["import sys\nsys.path.insert(0, 'tools')\n", "import sys\nsys.path.insert(0, f'{root}/tools')\n",
                               "import sys, os\nsys.path.insert(0, os.path.join(os.environ['ROOT'], 'tools'))\n",
                               "import sys\nsys.path.insert(0, str(repo / 'tools'))\n", "import sys\nsys.path.insert(0, sys.argv[1] + '/tools')\n"],
        "styles/_swatch/x.py": ["import sys\nsys.path.insert(0, 'tools')\nfrom audio import music as M\n"],
    }
    out = [f"missed in {rel}: {src!r}" for rel, srcs in bad.items() for src in srcs if not problems(rel, src, packages, modules, tops)]
    out += [f"flagged in {rel}: {src!r}: {problems(rel, src, packages, modules, tops)}" for rel, srcs in good.items() for src in srcs
            if problems(rel, src, packages, modules, tops)]
    return out


def main():
    tools = ROOT / "tools"
    packages = sorted(p.name for p in tools.iterdir() if p.is_dir() and (p / "__init__.py").is_file())
    modules = {f.stem: p for p in packages for f in (tools / p).glob("*.py") if f.stem != "__init__"}
    tops = {f.stem for f in tools.glob("*.py")}
    if not {"assets", "audio"} <= set(packages):
        print(f"tools/'s packages not found (an __init__.py in tools/assets, tools/audio …): {packages}")
        return 1
    out = self_test(packages, modules, tops)
    files = [f for f in subprocess.run(["git", "-C", str(ROOT), "ls-files", "tools/*.py", "styles/_swatch/*.py"],
                                       capture_output=True, text=True, check=True).stdout.split() if f]
    for rel in files:
        try:
            text = (ROOT / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        out += [f"{rel}:{n}: {what}" for n, what in problems(rel, text, packages, modules, tops)]
    if out:
        print("\n".join(out))
        return 1
    print(f"{len(files)} files of tools/ and styles/_swatch/: sys.path written only by a package's header (each that runs as a "
          f"file and needs one has it) or the tools/ of CI's and the swatch's scripts; each module of {', '.join(packages)} "
          f"imported with its package")
    return 0


if __name__ == "__main__":
    sys.exit(main())
