"""A finished film as the start of the person's own film type: bin/vh pack init DIR --id @scope/name --kind types --from <project>.

type.json takes the film's frame, rate, resolution, where it is watched, pace and engine, and a stop at the storyboard when the
film had one. TYPE.md takes what the next film of the kind can start from: the type doc it was made with, its outline as a
skeleton (labels and share of the length, not the content), the recipes, components and sound effects it used, its Style lines,
what worked, what went wrong, and its acceptance lines. It is a draft to cut down: what only that film needed goes. The film is
only read. Stdlib only.
"""
import json, re
from pathlib import Path

import gatecheck, lessons, series, video_types
from speccheck import spec_line

ENGINES = ((r"canvas-film", "canvas-film"), (r"hyperframes", "hyperframes"), (r"manim", "manim"), (r"p5|ClaudeAnimationBase", "claude-animation"))
COMMENT = re.compile(r"<!--.*?-->", re.S)


def seconds(cell):
    """(start, end) of an outline's time cell: "0–10 s", "1:05–2:10"; None when it says neither."""
    found = re.findall(r"(?:(\d+):)?(\d+(?:\.\d+)?)", cell or "")
    if len(found) < 2:
        return None
    a, b = (int(m or 0) * 60 + float(s) for m, s in found[:2])
    return (a, b) if b > a else None


def outline(lines):
    """[(label, share of the film in % or None)] of the Outline table, in order."""
    rows, header = [], None
    for line in lines:
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if header is None:
            header = cells
        elif not set("".join(cells)) <= set("-: "):
            row = dict(zip(header, cells))
            label = next((row[k] for k in ("标签", "段落", "Label", "Part") if row.get(k) and "{" not in row[k]), "")
            rows.append((label, seconds(row.get("时间") or row.get("Time"))))
    total = max((t[1] for _, t in rows if t), default=0)
    return [(label, round(100 * (t[1] - t[0]) / total) if t and total else None) for label, t in rows]


def filled(lines):
    """The lines of a section someone wrote: no heading, comment, blank or {placeholder}."""
    text = COMMENT.sub("", "\n".join(lines))
    return [x.rstrip() for x in text.splitlines() if x.strip() and not x.startswith("#") and "{" not in x and not re.fullmatch(r"[|\s:-]+", x)]


def files(project, slug, title, given_name):
    """{"types/<slug>/type.json", "types/<slug>/TYPE.md"} and the lines to say. ValueError when the folder is no film."""
    project = Path(project)
    try:
        brief = (project / "BRIEF.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        raise ValueError(f"{project.as_posix()}: no BRIEF.md to take the film's settings from") from None
    info = lessons.about(project)
    base = video_types.from_brief(project, brief, legacy_mention=True)
    said = spec_line(brief, "Engine") or ""
    engine = next((e for pat, e in ENGINES if re.search(pat, said, re.I)), None)
    engine = engine or ("page" if (project / "film.html").is_file() else base["default_engine"] if base else "page")
    data = {"version": 1, "id": slug, "label": title if given_name else f"《{info['film']}》那样的片子", "default_engine": engine}
    size = series.size_of(spec_line(brief, "Output") or "")
    frame = f"{size[0]}x{size[1]}" if size else None
    aspect = video_types.ASPECTS_BY_SIZE.get(frame)
    if aspect and (engine != "canvas-film" or aspect == "16:9"):
        data.update(default_aspect=aspect, frame_size=frame)
    fps = re.search(r"(\d+(?:\.\d+)?)\s*fps", spec_line(brief, "Output") or "")
    if fps:
        data["fps"] = float(fps.group(1)) if "." in fps.group(1) else int(fps.group(1))
    for key, field, known in (("Watch on", "default_watch", video_types.WATCHES), ("Pace", "default_pace", ("normal", "relaxed", "brisk"))):
        word = re.match(r"[a-z]+", (spec_line(brief, key) or "").strip().lower())
        if word and word.group(0) in known:
            data[field] = word.group(0)
    if engine != "claude-animation" and re.search(r"4k", spec_line(brief, "Resolution") or "", re.I):
        data["default_resolution"] = "4k"
    length = re.search(r"(\d+(?:\.\d+)?)\s*(s\b|秒|min|分)", spec_line(brief, "Output") or "")
    long_film = bool(length) and float(length.group(1)) * (60 if length.group(2) in ("min", "分") else 1) > 180
    if long_film:
        data["long_form"] = True
    if "2" in gatecheck.plan_of(project)["gates"]:
        data["requires_gate2"] = True
    if base and base["layer"] == "builtin" and base["recipe_tags"]:
        data["recipe_borrows"] = list(dict.fromkeys([base["id"], *base["recipe_borrows"]]))
    secs = dict(series.sections(brief))
    board = project / "STORYBOARD.md"
    recipes = sorted(set(series.storyboard_names(board.read_text(encoding="utf-8", errors="replace"))) & series.recipe_ids()) if board.is_file() else []
    parts, sounds = series.components_used(project), series.sfx_used(project)
    try:
        taught = lessons.items((project / "LESSONS.md").read_text(encoding="utf-8", errors="replace"))
    except OSError:
        taught = []
    works, wrong, notes = ([x["text"] for x in taught if x["kind"] == k] for k in ("works", "pitfall", "note"))
    three = engine in ("page", "canvas-film") and "three" in info["engine"].split()   # bin/vh new's --three
    doc = [f"# {title}", "",
           f"> 从《{info['film']}》整理出来的草稿。留下换一个题目也成立的，删掉只属于那一支的，再把每条写短。", "",
           "一句话：{这类片子讲什么、给谁看、看完留下什么}", "", "## 引擎", "",
           f"{video_types.ENGINE_LABELS[engine] or said.strip()}。" + (f"底子是 `{base['reference']}`，开工先读它的「工作流」和「禁止」，这里只写不一样的。" if base else "")
           + (f"画面是 3D 的，开工用 `bin/vh new {slug} <名字> --three`。" if three else ""), "",
           "## 工作流", ""]
    rows = outline(secs.get("Outline", []))
    if rows:
        doc += ["上一支的骨架，段名和内容每支重写，长短也只作参考：", "", "| # | 这一段的作用 | 占全片 |", "|---|---|---|",
                *(f"| {i} | {label or '{…}'} | {f'约 {share}%' if share is not None else '{…}'} |" for i, (label, share) in enumerate(rows, 1)), ""]
    used = [f"{name} {'、'.join(f'`{x}`' for x in names)}" for name, names in (("配方", recipes), ("组件", parts), ("音效", list(sounds)[:12])) if names]
    if used:
        doc += [f"用过：{'；'.join(used)}。", ""]
    doc += (["好用的做法：", "", *(f"- {x}" for x in works), ""] if works else ["1. {第一步}", ""])
    if notes:
        doc += ["上一支记下的，没分好坏，挑着留：", "", *(f"- {x}" for x in notes), ""]
    style = filled(secs.get("Style", []))
    doc += ["## 审美要点", "", *(style or ["- {这类片子一眼认得出来的样子}"]), "",
            "## 禁止", "", "底线照 `CLAUDE.md`，这里只写这类片子最容易碰到的。", "",
            *(["上一支踩过的坑，写成“防的是哪种错误”再留下：", "", *(f"- {x}" for x in wrong)] if wrong else ["- {这类片子的红线}"]), "",
            "## 自查重点", "", *(filled(secs.get("Acceptance", [])) or ["- [ ] {交之前最该看的一处}"]), ""]
    return {f"types/{slug}/type.json": json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            f"types/{slug}/TYPE.md": re.sub(r"\n{3,}", "\n\n", "\n".join(doc))}
