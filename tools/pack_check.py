"""Content checks for a manifest that has already passed the pack and file rules."""
import component_check
import keys
import pack_roots
import purity
import recipes
import styles
import video_types
from audio import sound_packs
from key_policy import SECRET_NAME, env_reads

SCRIPT = {".js", ".mjs", ".cjs", ".ts", ".jsx", ".tsx", ".py", ".sh", ".bash", ".ps1", ".html", ".css"}
JS = {".js", ".mjs", ".cjs", ".ts", ".jsx", ".tsx", ".html", ".css"}


def source_problems(folder, files, roots):
    bad = []
    for f in files:
        rel = f.relative_to(folder)
        kinds = {kind for kind in pack_roots.WIRED if kind in roots and f.is_relative_to(roots[kind])}
        suffix = f.suffix.lower()
        markdown = suffix == ".md" and kinds.intersection(("recipes", "taste", "domains"))
        if not kinds or (suffix not in SCRIPT and not markdown):
            continue
        try:
            text = pack_roots.read_file(f, root=folder).decode("utf-8")
        except UnicodeDecodeError:
            bad.append(f"{rel.as_posix()}: expected UTF-8 source")
            continue
        names = set(keys.KEY_NAMES) | set(SECRET_NAME.findall(text))
        bad += [f"{where}: direct read of an API key (use the Core key service)"
                for where in env_reads(rel.as_posix(), text, sorted(names))]
        if kinds.intersection(("styles", "components")) and suffix in JS:
            bad += [f"{rel.as_posix()}:{line}: {what} (hard rule 1)" for what, line, _ in purity.scan(text)]
    return bad


def content_problems(folder, manifest, files):
    roots = {kind: pack_roots.kind_root(folder, manifest, kind) for kind in manifest["kinds"]}
    bad = source_problems(folder, files, roots)
    if bad:
        return bad
    type_records = []
    if "types" in roots:
        type_records = [t for t, _ in video_types.pack_types(roots["types"], bad)]
    if "styles" in roots:
        bad += styles.pack_problems(roots["styles"], type_records)
    if "components" in roots:
        bad += component_check.check(roots["components"])
    if "recipes" in roots:
        bad += recipes.pack_problems(roots["recipes"], type_records)
    if "sounds" in roots:
        root = roots["sounds"]
        bad += sound_packs.check(root, (f for f in files if f.is_relative_to(root)))
    return bad
