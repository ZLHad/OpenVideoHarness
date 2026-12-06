"""Content checks for a manifest that has already passed the pack and file rules."""
import component_check
import keys
import pack_roots
import purity
import recipes
import styles
import video_types
from key_policy import SECRET_NAME, env_reads

SCRIPT = {".js", ".mjs", ".cjs", ".ts", ".jsx", ".tsx", ".py", ".sh", ".bash", ".ps1", ".html", ".css"}
JS = {".js", ".mjs", ".cjs", ".ts", ".jsx", ".tsx", ".html", ".css"}


def source_problems(folder, files, kinds):
    bad = []
    inert = set(pack_roots.KINDS) - set(pack_roots.WIRED)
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
    type_records = []
    if "types" in kinds:
        type_records = [t for t, _ in video_types.pack_types(folder / "types", bad)]
    if "styles" in kinds:
        bad += styles.pack_problems(folder / "styles", type_records)
    if "components" in kinds:
        bad += component_check.check(folder / "components")
    if "recipes" in kinds:
        bad += recipes.pack_problems(folder / "recipes", type_records)
    return bad
