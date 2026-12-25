"""Load local video types and translate their defaults into a project spec."""
import argparse
import json
import math
import re
import sys
from collections import defaultdict
from functools import lru_cache
from pathlib import Path, PurePosixPath

import pack_roots

SCHEMA = "types.schema.json"
SIZES = {"16:9": ("landscape", "1920x1080"), "9:16": ("portrait", "1080x1920"), "1:1": ("square", "1080x1080"),
         "4:5": ("portrait", "1080x1350"), "3:4": ("portrait", "1080x1440")}
ASPECT_NAMES = {"landscape": "16:9", "portrait": "9:16", "square": "1:1"}
ASPECTS_BY_SIZE = {size: aspect for aspect, (_, size) in SIZES.items()}
ENGINE_LABELS = {"hyperframes": "HyperFrames", "manim": "Manim CE", "claude-animation": "ClaudeAnimationBase (p5.brush)",
                 "canvas-film": "canvas-film (ENGINE_README.md)", "page": "page (ENGINE_README.md)", "none": ""}
PAGE_ENGINES = ("canvas-film", "page")
RESOLUTIONS = {"1080p": "1080p", "4k": "1080p, 4k"}
DEFAULTS = {"num": None, "doc": "TYPE.md", "aliases": [], "default_resolution": "1080p", "default_pace": "normal",
            "concept_card_packaging": False, "requires_gate2": False, "gate2_reason": None, "long_form": False,
            "payoff": None, "experimental": False, "brief_intro": [], "edit_frame_note": "", "aspect_error": "",
            "recipe_tags": True, "recipe_borrows": []}
WATCHES = ("phone", "feed", "desktop")


def canvas_edit(kind):
    return kind["scaffold"] == "edit-list" and kind["default_engine"] == "canvas-film"


def _with_defaults(data):
    engine = data["default_engine"]
    scaffold = data.get("scaffold", engine)
    flexible = scaffold in ("hyperframes", "page") or (scaffold, engine) == ("edit-list", "canvas-film")
    aspect = data.get("default_aspect", "16:9")
    defaults = dict(DEFAULTS, label=data["id"], engine_label=ENGINE_LABELS[engine], scaffold=scaffold, default_aspect=aspect,
                    allowed_aspects=list(SIZES) if flexible else ["16:9"] if engine == "canvas-film" else [],
                    allowed_resolutions=["1080p"] if engine == "claude-animation" else list(RESOLUTIONS),
                    frame_size=SIZES[aspect][1], fps=24 if engine == "claude-animation" else 30,
                    default_watch="desktop" if aspect == "16:9" else "phone")
    return {key: data.get(key, val) for key, val in defaults.items()} | {"id": data["id"], "default_engine": engine}


def _positive(value):
    try:
        return value > 0 and math.isfinite(value)
    except OverflowError:
        return False


def _validate(kind, *, core):
    engine, scaffold = kind["default_engine"], kind["scaffold"]
    if scaffold != engine and not (scaffold == "edit-list" and engine in ("hyperframes", "canvas-film")):
        raise ValueError(f"scaffold {scaffold!r} does not match default_engine {engine!r}")
    if kind["engine_label"] != ENGINE_LABELS[engine]:
        raise ValueError(f"engine_label for {engine!r} must be {ENGINE_LABELS[engine]!r}")
    if kind["default_resolution"] not in kind["allowed_resolutions"]:
        raise ValueError("default_resolution must be in allowed_resolutions")
    if engine == "claude-animation" and "4k" in kind["allowed_resolutions"]:
        raise ValueError("the hand-drawn engine has no 4K output")
    if engine == "canvas-film" and not canvas_edit(kind) and (kind["default_aspect"] != "16:9" or set(kind["allowed_aspects"]) - {"16:9"}):
        raise ValueError("canvas-film draws 16:9 unless the film uses an edit list")
    if not re.fullmatch(r"[1-9][0-9]*x[1-9][0-9]*", kind["frame_size"]):
        raise ValueError("frame_size must be WIDTHxHEIGHT")
    if scaffold in ("hyperframes", "canvas-film") and kind["frame_size"] != SIZES[kind["default_aspect"]][1]:
        raise ValueError(f"frame_size must match the {engine} scaffold's default aspect")
    if kind["fps"] is not None and not _positive(kind["fps"]):
        raise ValueError("fps must be positive")
    if kind["payoff"] and not _positive(kind["payoff"]["seconds"]):
        raise ValueError("payoff.seconds must be positive")
    # Quoted BRIEF notes must not create spec lines or comment out the template.
    lines = [kind["label"], *kind["brief_intro"], kind["edit_frame_note"], kind["aspect_error"]]
    if any(re.search(r"[\x00-\x1f\x7f\ud800-\udfff]|<!--|-->", line) for line in lines):
        raise ValueError("labels and BRIEF notes must be single lines without HTML comments or control characters")
    if any(not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", word) for word in (kind["id"], *kind["aliases"])):
        raise ValueError("ids and aliases must be lower-case slugs")
    if not core and (kind["doc"] != "TYPE.md" or kind["gate2_reason"] is not None):
        raise ValueError("pack types use TYPE.md and the Core storyboard-stop message")


def _record(kind, item):
    return dict(kind, pack=item.pack, layer=item.layer, tier=item.tier, full_name=item.full_name,
                reference=item.reference, path=item.path.as_posix(),
                marker=item.path.name if item.pack == pack_roots.BUILTIN else item.reference)


@lru_cache(maxsize=1)
def _core():
    root = pack_roots.builtin_root("types")
    items = {}
    names, numbers = set(), set()
    for data in pack_roots.builtin_types():
        kind = _with_defaults(data)
        _validate(kind, core=True)
        name, num = kind["id"], kind["num"]
        path = pack_roots.CORE / kind["doc"]
        if not num or not re.fullmatch(rf"{num}-[a-z0-9-]+\.md", path.name) or path.parent != root or not path.is_file():
            raise ValueError(f"video-types/types.json: invalid doc or number for {name!r}")
        if num in numbers or names.intersection((name, *kind["aliases"], path.stem)):
            raise ValueError(f"video-types/types.json: duplicate number or name for {name!r}")
        numbers.add(num)
        names.update((name, *kind["aliases"], path.stem))
        item = pack_roots.Item(pack_roots.BUILTIN, "verified", "builtin", root, name, path, "types", pack_roots.CORE)
        items[item] = _record(kind, item)
    return items


# what to read of a built-in type's doc before one's own direction is written down: how it is made and what it must not do.
# Its looks, its usual beats, its cases come after. A doc not named here has the three; a pack's doc is read whole.
OPENING = {"video-types/04-lyric-music-video.md": ("两条路线", "工作流", "禁止"), "video-types/13-creative-short.md": ()}


def opening_sections(doc, quick):
    """Type sections for the first pass, or an empty tuple for the whole document."""
    if not doc or OPENING.get(doc) == ():   # (no type named, or its pack is not here now: nothing to point at)
        return ()
    if quick:
        return ("工作流", "禁止")
    return OPENING.get(doc, ("引擎", "工作流", "禁止")) if doc.startswith("video-types/") else ()


def opening_hint(doc, quick):
    names = opening_sections(doc, quick)
    return " (first read " + ", ".join("#" + name for name in names) + ")" if names else ""


def core_types():
    return tuple(_core().values())


def pack_types(root, problems=None):
    """Validated type data in one pack, even when it has not been installed yet."""
    reserved = {kind["num"] for kind in core_types()}
    for name, _ in pack_roots.item_paths("types", root):
        try:
            manifest = pack_roots.relative_file(root, f"{name}/type.json")
            doc = pack_roots.relative_file(root, f"{name}/TYPE.md")
            if manifest is None or doc is None:
                raise ValueError("expected regular type.json and TYPE.md files")
            data = pack_roots.read_json(manifest, SCHEMA, "pack", root=root)
            if data["id"] != name:
                raise ValueError(f"expected an object with id {name!r}")
            kind = _with_defaults(data)
            _validate(kind, core=False)
            if reserved.intersection((kind["num"], name, *kind["aliases"])):
                raise ValueError("a pack type cannot reuse a Core number")
            yield kind, doc
        except (OSError, ValueError, RecursionError) as e:
            if problems is not None:
                problems.append(f"types/{name}/type.json: {e}")


def _items(project=None):
    for pack, tier, layer, root, folder in pack_roots.iter_sources("types", project):
        if pack == pack_roots.BUILTIN:
            yield from _core().items()
        else:
            for kind, doc in pack_types(root):
                item = pack_roots.Item(pack, tier, layer, root, kind["id"], doc, "types", folder)
                yield item, _record(kind, item)


def resolve(word, project=None):
    """Resolve a type ID, number, alias, or qualified name or doc reference."""
    word = word.replace("\\", "/")
    # A stored Core doc reference stays bound to Core even if a pack shadows its short name.
    if word.startswith("video-types/"):
        for rec in core_types():
            if word == rec["reference"]:
                return rec
    items = dict(_items(project))
    index = defaultdict(list)
    choice, sep, name = word.partition(":")
    if sep:
        for item, rec in items.items():
            if word == rec["reference"]:
                return rec
            index[item.name].append(item)
        word = f"{choice}:{name}"
    else:
        word = word.removeprefix("video-types/").removesuffix(".md")
        for item, rec in items.items():
            words = {item.name, rec["num"], *rec["aliases"]}
            if item.pack == pack_roots.BUILTIN:
                words.add(item.path.stem)
            for key in words - {None}:
                index[key].append(item)
    item = pack_roots.find(index, word)
    return items.get(item)


def visible_items(project=None):
    items = dict(_items(project))
    index = defaultdict(list)
    for item in items:
        index[item.name].append(item)
    return [(item, items[item], below) for item, below in pack_roots.visible(index)]


def visible(project=None):
    return [dict(kind, overrides=below) for _, kind, below in visible_items(project)]


TYPE_LINE = re.compile(r"^[ \t]*[-*][ \t]*(?:\*\*)?Type doc(?:\*\*)?[ \t]*[:：][ \t]*[`*]*([^\s`*]+)", re.I | re.M)
MARKER = re.compile(r"^<!-- from ([^\s]+\.md) -->[ \t\r]*$", re.M)
LEGACY_MARKER = re.compile(r"<!-- from (\d\d)-")


def from_brief(project, text=None, *, legacy_mention=False, annotated_marker=False):
    if text is None:
        try:
            text = (Path(project) / "BRIEF.md").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
    if annotated_marker and (match := LEGACY_MARKER.search(text)):
        # Old briefs annotated the copied block's marker, which drove the rhythm check.
        kind = resolve(match[1], project)
        if kind:
            return kind
    brief = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    declared = TYPE_LINE.search(brief)
    marker = MARKER.search(text)
    if declared:
        kind = resolve(declared[1], project)
        if kind:
            return kind
    if marker:
        ref = marker[1]
        return resolve(ref if ref.startswith("@") else f"video-types/{ref}", project)
    if legacy_mention:
        ref = re.search(r"video-types/[\w-]+\.md", brief)
        if ref:
            return resolve(ref[0], project)
    return None


class SpecError(ValueError):
    pass


def engine_option(kind, given):
    return given or (kind["default_engine"] if kind["default_engine"] in PAGE_ENGINES else "")


def new_spec(kind, engine, aspect="", watch="", resolution="", from_frame=""):
    """The new project's spec, before the engine's existing scaffold code runs."""
    own_engine = kind["default_engine"]
    own = not engine or engine == own_engine
    canvas = engine == "canvas-film"
    edit = canvas_edit(kind)
    if not aspect and from_frame in ASPECTS_BY_SIZE and ((not engine and kind["scaffold"] == "hyperframes") or (edit and from_frame != "1920x1080")):
        aspect = ASPECTS_BY_SIZE[from_frame]
    if watch and watch not in WATCHES:
        raise SpecError(f"unknown --watch: {watch} (phone: a vertical phone · feed: landscape in a phone feed, not rotated · desktop: a computer, or a phone turned sideways)")
    if resolution in ("4K", "2160p"):
        resolution = "4k"
    if resolution and resolution not in RESOLUTIONS:
        raise SpecError(f"unknown --res: {resolution} (1080p | 4k)")
    resolution = resolution or (kind["default_resolution"] if own else "1080p")
    if own and resolution not in kind["allowed_resolutions"]:
        if own_engine == "claude-animation":
            raise SpecError("--res 4k: the hand-drawn engine (ClaudeAnimationBase) has no 4K output yet; use 1080p, or another engine (engines/README.md)")
        raise SpecError(f"--res {resolution}: this type allows {' | '.join(kind['allowed_resolutions'])}")

    shape = ASPECT_NAMES.get(aspect, aspect)
    if canvas and not edit and shape not in ("", "16:9"):
        raise SpecError("--aspect: the canvas-film engine draws 16:9 (1920x1080); another frame means editing its template (engines/canvas-film/README.md, 局限)")
    if shape and shape not in SIZES:
        raise SpecError(f"unknown aspect: {aspect} (16:9 | 9:16 | 1:1 | 4:5 | 3:4)")
    if shape and own and shape not in kind["allowed_aspects"]:
        reason = kind["aspect_error"] or {
            "manim": "--aspect: Manim renders 16:9 here; for a vertical film set pixel_width/pixel_height in manim.cfg (engines/README.md, Manim 竖屏)",
            "claude-animation": "--aspect: the hand-drawn engine (ClaudeAnimationBase) draws 1920x1080 only",
        }.get(own_engine, f"--aspect {aspect}: this type does not support that frame")
        raise SpecError(reason)
    default = "16:9" if canvas and not edit else kind["default_aspect"]
    orientation, frame = SIZES[shape or default]
    tall_feed = shape in ("4:5", "3:4")
    if tall_feed and not engine and own_engine == "hyperframes" and resolution == "4k":
        raise SpecError(f"--res 4k: HyperFrames has no 4K preset for {aspect}; it renders {frame} only")
    if not shape and own:
        frame = kind["frame_size"]
    if not (engine or shape or kind["scaffold"] == "hyperframes"):
        orientation = ""
    if shape and (not canvas or shape != "16:9"):
        aspect = shape

    if not watch:
        watch = "phone" if orientation in ("portrait", "square") else kind["default_watch"]
        if watch == "phone" and orientation == "landscape":
            watch = "desktop"
    watch_frame = orientation or ("landscape" if own_engine == "manim" else "")
    if watch == "feed" and watch_frame in ("portrait", "square"):
        raise SpecError(f"--watch feed is for a landscape film shown in a phone feed; a {aspect or 'vertical'} frame is already --watch phone")
    if watch == "phone" and watch_frame == "landscape":
        raise SpecError("--watch phone is for a vertical or square frame; a landscape film watched on a phone is --watch feed (in a feed, not rotated) or desktop (turned sideways)")

    frame_note = ""
    nframe = "类型文档 Prompt 增量块写的画幅，以及按它算的尺寸（安全框、每行字数、字号），以这一行为准按新画幅重算。"
    if canvas and edit and orientation != "landscape":
        extra = kind["edit_frame_note"] or "页面（`film.html`）还是 16:9，片子走 `edit.json`，`size` 按这一行。"
        frame_note = f"**画幅 {aspect or orientation}（{frame}，建项目时用 --aspect 选定）**：" + extra.replace("{doc}", kind["reference"]) + nframe
    elif canvas and kind["default_aspect"] != "16:9":
        frame_note = f"**画幅 16:9（{frame}，canvas-film 引擎）**：{nframe}"
    elif not canvas and shape and shape != default:
        frame_note = f"**画幅 {aspect}（{frame}，建项目时用 --aspect 选定）**：{nframe}"

    brief = {"doc": kind["reference"], "marker": kind["marker"], "frame": frame, "fps": kind["fps"] if own else 30,
             "engine_label": kind["engine_label"] if own else ENGINE_LABELS[engine], "watch": watch, "resolution": RESOLUTIONS[resolution],
             "pace": kind["default_pace"], "intro": kind["brief_intro"] if own else [], "frame_note": frame_note}
    out_engine = engine or {"claude-animation": "ClaudeAnimationBase", "none": ""}.get(own_engine, own_engine)
    return dict(frame=frame, watch=watch, resolution=resolution, scaffold=engine or kind["scaffold"], engine=out_engine,
                hf_frame=shape if tall_feed else orientation or SIZES[default][0], edit_frame=edit and orientation != "landscape",
                frame_desc=f"{aspect}, {orientation}" if tall_feed else orientation, brief=brief)


def prepare_brief(text, brief, lang):
    text = text.replace("- Type doc: {type doc}", f"- Type doc: `{brief['doc']}`", 1)
    text = text.rstrip("\n") + f"\n<!-- from {brief['marker']} -->\n"
    text = re.sub(r"(?m)^- Output: \{W\}x\{H\},", f"- Output: {brief['frame']},", text)
    if brief["fps"] is not None:
        text = re.sub(r"(?m)^(- Output: [^,]*,) \{fps\} fps,", rf"\1 {brief['fps']} fps,", text)
    if brief["engine_label"]:
        text = re.sub(r"(?m)^- Engine: \{[^}]*\}", lambda _: f"- Engine: {brief['engine_label']}", text)
    for name, placeholder, value in (("Watch on", "{watch}", brief["watch"]), ("Resolution", "{res}", brief["resolution"]),
                                     ("Review language", "zh ", lang + " "), ("Pace", "normal ", brief["pace"] + " ")):
        text = text.replace(f"\n- {name}: {placeholder}", f"\n- {name}: {value}", 1)
    if brief["intro"]:
        note = "\n".join(f"> {line}" for line in brief["intro"]) + "\n\n"
        text = text.replace("# BRIEF\n", "# BRIEF\n\n" + note, 1)
    if brief["frame_note"]:
        text += f"\n> {brief['frame_note']}\n"
    return text


def print_list(*, as_json=False, out=None):
    out = out or sys.stdout
    entries = visible()
    if as_json:
        print(json.dumps(entries, ensure_ascii=False, indent=1), file=out)
        return
    for rec in entries:
        if rec["pack"] == pack_roots.BUILTIN:
            print(f"  {rec['id']:<10} video-types/{PurePosixPath(rec['doc']).name:<32} {rec['label']}", file=out)
        else:
            below = f" (overrides {', '.join(rec['overrides'])})" if rec["overrides"] else ""
            print(f"  {rec['full_name']:<10} {rec['reference']} {rec['label']}{below}", file=out)
    print("  bin/vh new takes any of: short, 02, 02-knowledge-short, knowledge-short", file=out)


def _shell(data):
    for key, value in data.items():
        val = value if isinstance(value, str) else "" if value is None else json.dumps(value, ensure_ascii=False)
        # The keys are Core fields and the values stay inside single quotes, including any apostrophes.
        print(f"VT_{key.upper()}='" + val.replace("'", "'\"'\"'") + "'")


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    subs = ap.add_subparsers(dest="cmd", required=True)
    get = subs.add_parser("get")
    get.add_argument("word")
    fmt = get.add_mutually_exclusive_group()
    fmt.add_argument("--shell", action="store_true")
    fmt.add_argument("--json", action="store_true")
    subs.add_parser("list").add_argument("--json", action="store_true")
    spec = subs.add_parser("spec")
    spec.add_argument("word")
    for flag in ("engine", "aspect", "watch", "resolution", "from-frame"):
        spec.add_argument(f"--{flag}", default="")
    spec.add_argument("--shell", action="store_true")
    args = ap.parse_args()
    try:
        if args.cmd == "list":
            print_list(as_json=args.json)
            return 0
        rec = resolve(args.word)
        if rec is None:
            if not args.shell:
                print(f"unknown type: {args.word}", file=sys.stderr)
            return 2
        if args.cmd == "spec":
            if args.engine not in ("", *PAGE_ENGINES):
                raise SpecError(f"unknown engine: {args.engine}")
            rec = new_spec(rec, engine_option(rec, args.engine), args.aspect, args.watch, args.resolution, args.from_frame)
        elif args.shell:
            rec = dict(rec, engine_option=engine_option(rec, ""),
                       opening=opening_hint(rec["reference"], False), quick_opening=opening_hint(rec["reference"], True))
        if args.shell:
            _shell(rec)
        else:
            print(json.dumps(rec, ensure_ascii=False, indent=1))
        return 0
    except SpecError as e:
        print(e, file=sys.stdout if args.shell else sys.stderr)
    except (OSError, ValueError) as e:
        print(e, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
