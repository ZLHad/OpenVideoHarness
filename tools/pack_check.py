"""Content checks for a manifest that has already passed the pack and file rules."""
import re

import components
import keys
import packs
import purity
import recipes
import styles
from key_policy import env_reads

SCRIPT = {".js", ".mjs", ".cjs", ".ts", ".jsx", ".tsx", ".py", ".sh", ".bash", ".ps1", ".html", ".css"}
JS = {".js", ".mjs", ".cjs", ".ts", ".jsx", ".tsx", ".html", ".css"}
SECRET_NAME = re.compile(r"\b[A-Z][A-Z0-9_]*_(?:API_KEY|ACCESS_TOKEN|AUTH_TOKEN|SECRET_KEY)\b")


def source_problems(folder, files, kinds):
    bad = []
    inert = set(packs.KINDS) - set(packs.WIRED)
    for f in files:
        rel = f.relative_to(folder)
        kind = rel.parts[0]
        suffix = f.suffix.lower()
        if kind in inert or (suffix not in SCRIPT and not (kind == "recipes" and suffix == ".md")):
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            bad.append(f"{rel.as_posix()}: expected UTF-8 source")
            continue
        names = set(keys.KEY_NAMES) | set(SECRET_NAME.findall(text))
        bad += [f"{where}: direct read of an API key (use the Core key service)"
                for where in env_reads(rel.as_posix(), text, sorted(names))]
        if kind in kinds and kind in ("styles", "components") and suffix in JS:
            bad += [f"{rel.as_posix()}:{line}: {what} (hard rule 1)" for what, line, _ in purity.scan(text)]
    return bad


def content_problems(folder, manifest, files):
    kinds = manifest["kinds"]
    bad = source_problems(folder, files, kinds)
    if bad:
        return bad
    checks = {"styles": styles.pack_problems, "components": components.check, "recipes": recipes.pack_problems}
    for kind in kinds:
        if kind in checks:
            bad += checks[kind](folder / kind)
    return bad
