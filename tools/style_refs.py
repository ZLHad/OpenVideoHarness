"""Attach built-in and pack style references through either CLI."""
import datetime
import re
import shutil
import sys
from pathlib import Path

import pack_roots
import packs_lock

ROOT = Path(__file__).resolve().parent.parent


def resolve(raw, project=None):
    index = pack_roots.item_index("styles", project)
    out = []
    by_name = {}
    for part in raw.split(","):
        s = part.strip()
        if not s:
            continue
        item = pack_roots.find(index, s)
        if not item or not re.fullmatch(r"[a-z0-9][a-z0-9-]*", item.name) or not (item.path / "STYLE.md").is_file():
            raise ValueError(f"unknown style: {s}")
        if item.name in by_name and by_name[item.name] != item:
            raise ValueError(f"two styles named {item.name} would write the same reference folder")
        by_name[item.name] = item
        out.append(item)
    if not out:
        raise ValueError("no style given")
    return out


def _attach_style(proj, item, out):
    style_slug = item.name
    ref = item.reference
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
    if item.pack == pack_roots.BUILTIN:
        for name in ("STYLE.md", "tokens.json"):
            shutil.copy2(item.path / name, dst / name)
    else:
        files = {name: pack_roots.read_file(item.path / name, root=item.root.parent) for name in ("STYLE.md", "tokens.json")}
        for name, data in files.items():
            (dst / name).write_bytes(data)

    brief_path = proj / "BRIEF.md"
    style_path = proj / "STYLE.md"
    b = brief_path.read_text(encoding="utf-8")
    b = re.sub(r"\n\n## Style preset: [^\n]*\n\n```text\n.*?```\n", "", b, flags=re.S)
    m = re.search(r"^- Style refs \(repo presets\): (.*)$", b, re.M)
    refs = re.findall(r"(?:@[a-z0-9-]+/[a-z0-9-]+:)?styles/[a-z0-9-]+", m.group(1).split("<!--")[0]) if m else []
    by_name = {r.rsplit("/", 1)[-1]: r for r in refs}
    if old:
        by_name.setdefault(old, f"styles/{old}")
    by_name[style_slug] = ref
    refs = list(by_name.values())
    line = "- Style refs (repo presets): " + ", ".join(f"`{r}`" for r in refs) + "  <!-- 参考，不是规定：副本在 style-refs/，借了什么记进 DECISIONS.md，和它们不一样不用解释 -->"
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
    note = "> 参考的风格预设：" + "、".join(f"`{r}`" for r in refs) + "（副本在 `style-refs/`）。只是参考：借了什么写进 `DECISIONS.md`，和它们不一样不用解释；本片的风格从立意来，写在下面。\n\n"
    style_path.write_text(note + s, encoding="utf-8")

    d = dec_path.read_text(encoding="utf-8")
    today = datetime.date.today().strftime("%Y-%m-%d")
    for r in ([f"styles/{old}"] if old else []) + [ref]:
        if f"风格参考 · `{r}`" not in d:
            d = d.rstrip("\n") + f"\n- {today} 风格参考 · `{r}` — 借了：{{色板 / 字体 / 转场 / 声音 / 质感，写具体；没借就删掉这一行}}\n"
    dec_path.write_text(d, encoding="utf-8")


def attach(project, styles, *, kind=None, out=sys.stdout):
    uses = {f"styles:{item.name}": item for item in styles}
    if kind:
        uses.update(packs_lock.type_use(kind))
    with packs_lock.record(project, uses=uses):
        for item in styles:
            _attach_style(project, item, out)


def apply(args):
    from projects import project_dir, shown, Usage

    usage = "usage: bin/vh style apply <preset[,preset]> <project>   (bin/vh style list shows the presets)"
    if any(x in ("-h", "--help") for x in args):
        print(usage)
        return 0
    if len(args) != 2:
        print(usage, file=sys.stderr)
        return 2
    try:
        project = project_dir(args[1])
    except Usage as e:
        print(e, file=sys.stderr)
        return 2
    if not ((project / "BRIEF.md").is_file() and (project / "STYLE.md").is_file()):
        print(f"{shown(project)} has no BRIEF.md and STYLE.md: not a bin/vh project", file=sys.stderr)
        return 2
    try:
        styles = resolve(args[0], project)
    except (OSError, ValueError) as e:
        print(e, file=sys.stderr)
        return 2
    try:
        attach(project, styles)
    except (OSError, ValueError) as e:
        print(f"style apply: {e}", file=sys.stderr)
        return 1
    for item in styles:
        print(f"\033[32m✓\033[0m {item.reference} attached to {shown(project)} as a reference "
              f"(style-refs/{item.name}/, BRIEF Style refs, a DECISIONS line to fill in)")
    return 0


def summary(references):
    joined = ", ".join(references)
    return f"   style ref: {joined} (copies in style-refs/; references, not rules: note in DECISIONS.md what each lends)"


def main(argv):
    command, *args = argv
    try:
        if command == "apply":
            return apply(args)
        if command == "get":
            print("\n".join(item.full_name for item in resolve(args[0])))
        elif command == "attach":
            attach(Path(args[0]), resolve(",".join(args[1].splitlines())))
        elif command == "summary":
            def reference(name):
                pack, _, slug = name.partition(":")
                prefix = "" if pack == pack_roots.BUILTIN else f"{pack}:"
                return f"{prefix}styles/{slug}"

            print(summary(map(reference, args[0].splitlines())))
    except (OSError, ValueError) as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
