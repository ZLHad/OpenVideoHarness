import ast, re, sys
from pathlib import Path
bare, valued = {}, {}
for f in ["tools/film/frames.mjs", "tools/film/render.mjs", "tools/film/determinism.mjs", "tools/film/cues.mjs", "tools/film/fonts.mjs",
          "tools/film/patch.mjs", "tools/textcheck/textcheck.mjs"]:
    for line in Path(f).read_text(encoding="utf-8").splitlines():
        if re.match(r"\s*(?:else )?if \((?:k|a) === \"--", line):
            for n in re.findall(r"\b(?:k|a) === \"(--[\w-]+)\"", line):
                (valued if re.search(r"\b(?:val|next)\(\)", line) else bare).setdefault(n, set()).add(f)
for f in ["tools/readcheck.py", "tools/storyboard.py", "tools/rhythm.py"]:
    for c in ast.walk(ast.parse(Path(f).read_text(encoding="utf-8"))):
        if isinstance(c, ast.Call) and getattr(c.func, "attr", "") == "add_argument" and c.args and isinstance(c.args[0], ast.Constant) and str(c.args[0].value).startswith("--"):
            act = next((k.value.value for k in c.keywords if k.arg == "action" and isinstance(k.value, ast.Constant)), None)
            (bare if act in ("store_true", "store_false", "store_const", "count") else valued).setdefault(c.args[0].value, set()).add(f)
for n in re.findall(r"\bx == \"(--[\w-]+)\"", Path("tools/proxy.py").read_text(encoding="utf-8")):
    bare.setdefault(n, set()).add("tools/proxy.py")
both = sorted(set(bare) & set(valued))
if both:
    sys.exit(print("flags with a value in one tool and none in another: " + ", ".join(n + " (" + " ".join(sorted(bare[n] | valued[n])) + ")" for n in both)) or 1)
if len(bare) < 15:
    sys.exit(print("only %d flags without a value found in the parsers of these tools: are they written another way now?" % len(bare)) or 1)
print(" ".join(sorted(bare)))
