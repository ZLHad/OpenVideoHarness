"""tools/'s Python finds its modules one way, and a module has one name (a test of tools/ci.sh's static_checks; not a
bin/vh command).

usage: python3 tools/ci/py/static_checks/module_paths.py

Each .py file git tracks under tools/, read as Python (ast):
  - sys.path is written only two ways. A module of a package (a folder of tools/ with an __init__.py: assets, audio,
    model3d, scout, web) that runs as a file has the one header, at its top level:
        if __name__ == "__main__" and not __package__:
            sys.path[0] = str(Path(__file__).resolve().parents[1])
    CI's Python (tools/ci/py/) puts tools/ itself first: sys.path.insert(0, <…>/tools) ("tools", f"{root}/tools",
    str(ROOT / "tools"), os.path.join(x, "tools"), x + "/tools"). Nothing else writes it: a top-level tool or module is
    run as python3 tools/x.py (tools/ is first then) or imported by one that is.
  - a module of a package is imported with its package's name: from assets import ledger, import assets.ledger,
    from audio.mixstate import Build. Not by its bare name (import ledger, from mixstate import Build), not by a
    relative import, and not the package alone (import assets: its __init__.py is empty; the old import assets meant
    tools/assets/assets.py, which is from assets import assets now).
The rules are first tried on examples of each way they once were written, so a check that stopped seeing them fails.
Prints how many files it read (exit 0), or each problem, file:line (exit 1).
"""
import ast, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
HEADER = ast.dump(ast.parse('if __name__ == "__main__" and not __package__:\n'
                            '    sys.path[0] = str(Path(__file__).resolve().parents[1])\n').body[0])


def is_syspath(n):
    return isinstance(n, ast.Attribute) and n.attr == "path" and isinstance(n.value, ast.Name) and n.value.id == "sys"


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


def problems(rel, text, packages, modules):
    """[(line, what)] of one file. packages: the folders of tools/ that are packages; modules: {bare name: package}."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return []   # py_compile says so
    out = []
    in_pkg = rel.count("/") == 2 and rel.split("/")[1] in packages
    ci = rel.startswith("tools/ci/py/")
    headers = {id(s) for s in tree.body if isinstance(s, ast.If) and ast.dump(s) == HEADER} if in_pkg else set()
    in_header = {id(s.body[0]) for s in tree.body if id(s) in headers}
    for n in ast.walk(tree):
        write = None
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and is_syspath(n.func.value):
            if n.func.attr in ("insert", "append", "extend", "remove", "pop", "clear", "reverse", "sort"):
                write = n
        elif isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            for t in (n.targets if isinstance(n, ast.Assign) else [n.target]):
                if is_syspath(t) or (isinstance(t, ast.Subscript) and is_syspath(t.value)):
                    write = n
        elif isinstance(n, ast.Delete) and any(is_syspath(t) or (isinstance(t, ast.Subscript) and is_syspath(t.value)) for t in n.targets):
            write = n
        if write is not None:
            if id(write) in in_header:
                pass
            elif ci and isinstance(write, ast.Call) and write.func.attr == "insert" and len(write.args) == 2 \
                    and isinstance(write.args[0], ast.Constant) and write.args[0].value == 0 and names_tools(write.args[1]):
                pass
            else:
                how = ("the one header (if __name__ == \"__main__\" and not __package__: sys.path[0] = …parents[1]), at the top level"
                       if in_pkg else "sys.path.insert(0, <…>/tools): tools/ itself" if ci else "no sys.path write: python3 tools/x.py has tools/ first")
                out.append((n.lineno, f"writes sys.path ({ast.unparse(write)[:80]}); here only {how}"))
        if isinstance(n, ast.Import):
            for a in n.names:
                head = a.name.split(".")[0]
                if head in modules and head not in packages:
                    out.append((n.lineno, f"import {a.name}: name its package (from {modules[head]} import {head})"))
                elif head in packages and "." not in a.name:
                    out.append((n.lineno, f"import {a.name}: the package alone (its __init__.py is empty); name the module "
                                          f"(from {head} import <module>{'; tools/' + head + '/' + head + '.py is from ' + head + ' import ' + head if head in modules else ''})"))
        elif isinstance(n, ast.ImportFrom):
            if n.level:
                out.append((n.lineno, f"a relative import (from {'.' * n.level}{n.module or ''} import …): name the package"))
            elif n.module and n.module.split(".")[0] in modules and n.module.split(".")[0] not in packages:
                head = n.module.split(".")[0]
                out.append((n.lineno, f"from {n.module} import …: name its package (from {modules[head]}.{n.module} import …)"))
    return out


def self_test(packages, modules):
    """Each way the rules must catch, and each they must let through: a check that stopped seeing one fails."""
    bad = {
        "tools/x.py": ["import sys\nsys.path.insert(0, 'tools')\n", "import sys, os\nsys.path.append(os.path.dirname(__file__))\n",
                       "import sys\nfor d in ('a', 'b'):\n    sys.path.insert(0, d)\n", "import ledger\n", "import assets as A\n",
                       "from mixstate import Build\n", "def f():\n    import fetch, json\n"],
        "tools/audio/x.py": ["import sys\nsys.path.insert(0, 'tools/audio')\n", "from . import mix\n",
                             "import sys\nfrom pathlib import Path\nif not __package__:\n    sys.path[0] = str(Path(__file__).resolve().parents[1])\n",
                             "import sys\nfrom pathlib import Path\ndef main():\n    if __name__ == '__main__' and not __package__:\n        sys.path[0] = str(Path(__file__).resolve().parents[1])\n"],
        "tools/ci/py/g/x.py": ["import sys\nsys.path.insert(0, 'tools/assets')\n", "import sys\nsys.path.insert(0, f'{r}/tools/audio')\n",
                               "import sys, os\nsys.path.insert(0, os.path.join(r, 'tools/audio'))\n", "import sys\nsys.path.append('tools')\n",
                               "import sys\nsys.path.insert(0, r / 'tools' / 'assets')\n", "import sys\nsys.path[0] = 'tools'\n"],
    }
    good = {
        "tools/x.py": ["from assets import ledger\nimport assets.ledger\nfrom assets.ledger import sha256_file\nfrom audio import mix, sfx as S\n",
                       "def f():\n    from scout import scout as S\n"],
        "tools/audio/x.py": ['import sys\nfrom pathlib import Path\nif __name__ == "__main__" and not __package__:   # a comment\n'
                             '    sys.path[0] = str(Path(__file__).resolve().parents[1])\nfrom audio import mix\n'],
        "tools/ci/py/g/x.py": ["import sys\nsys.path.insert(0, 'tools')\n", "import sys\nsys.path.insert(0, f'{root}/tools')\n",
                               "import sys, os\nsys.path.insert(0, os.path.join(os.environ['ROOT'], 'tools'))\n",
                               "import sys\nsys.path.insert(0, str(repo / 'tools'))\n", "import sys\nsys.path.insert(0, sys.argv[1] + '/tools')\n"],
    }
    out = [f"missed in {rel}: {src!r}" for rel, srcs in bad.items() for src in srcs if not problems(rel, src, packages, modules)]
    out += [f"flagged in {rel}: {src!r}: {problems(rel, src, packages, modules)}" for rel, srcs in good.items() for src in srcs
            if problems(rel, src, packages, modules)]
    return out


def main():
    tools = ROOT / "tools"
    packages = sorted(p.name for p in tools.iterdir() if p.is_dir() and (p / "__init__.py").is_file())
    modules = {f.stem: p for p in packages for f in (tools / p).glob("*.py") if f.stem != "__init__"}
    if not {"assets", "audio"} <= set(packages):
        print(f"tools/'s packages not found (an __init__.py in tools/assets, tools/audio …): {packages}")
        return 1
    out = self_test(packages, modules)
    files = [f for f in subprocess.run(["git", "-C", str(ROOT), "ls-files", "tools/*.py"], capture_output=True, text=True, check=True).stdout.split() if f]
    for rel in files:
        try:
            text = (ROOT / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        out += [f"{rel}:{n}: {what}" for n, what in problems(rel, text, packages, modules)]
    if out:
        print("\n".join(out))
        return 1
    print(f"{len(files)} files of tools/: sys.path written only by a package's header or CI's tools/, each module of "
          f"{', '.join(packages)} imported with its package")
    return 0


if __name__ == "__main__":
    sys.exit(main())
