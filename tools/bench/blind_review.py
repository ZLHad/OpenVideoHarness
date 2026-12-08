"""Prepare blinded reviewer inputs and translate filled scores back to named arms."""
import hashlib
import json
import re
import shutil
import tempfile
from collections import Counter
from pathlib import Path
from statistics import mean

from bench import measurement
from bench.bench_io import (BenchError, arm_info, as_dict, deltas, number, output_dir, read_versioned, require_empty,
                           task_index, write_json, write_text)

RUBRIC = {
    "concept": "立意是否落到画面上，形式能否讲清这个题材独有的内容",
    "audience_fit": "表达、事实和品牌细节是否适合指定的观众、平台和讲述者",
    "pacing": "开头能否留住观众，后续的画面和信息有没有随内容推进",
    "craft": "构图的焦点、留白、对齐与细节是否到位",
    "readability": "按目标屏观看时，主体和必读文字是否清晰，停留是否足够",
    "motion": "运动是否清楚可信，动作、重量和切点能否接上",
    "sound": "音色、重音和切点是否服务于内容，停顿时的声画是否协调",
    "ending": "结尾是否收住内容，交代了开头提出的问题或行动",
}
WINNERS = ("more_novel", "better_craft", "would_ship")
PURPOSE_WINNER = "better_purpose_fit"
PACKET_FILES = ("manifest.json", "packet")
# What bin/vh sheet writes into out/check: <video>-sheet-<HHMMSS>.png and, with --gray, <video>-sheet-gray-<HHMMSS>.png.
SHEET = re.compile(r"(?P<stem>.+)-sheet(?:-gray)?-\d{6}\.(?:png|jpe?g)", re.I)
PLAIN_WORD = re.compile(r"[^\W\d_]+")   # letters only: a word that ordinary text uses too


def common_tasks(tasks_a, tasks_b):
    pairs = []
    for task_id in tasks_a:
        if task_id in tasks_b:
            group = tasks_a[task_id].get("contrast_pair")
            contrast = group if isinstance(group, str) and group == tasks_b[task_id].get("contrast_pair") else None
            pairs.append({"id": task_id, "contrast_pair": contrast})
    return pairs


def purpose_tasks(tasks):
    groups = Counter(t.get("contrast_pair") for t in tasks if isinstance(t.get("contrast_pair"), str))
    return {t["id"] for t in tasks if isinstance(t.get("contrast_pair"), str) and groups[t["contrast_pair"]] > 1}


def fingerprint(manifest):
    """Ties a reviewer's scores to one pack. The digest covers the arms' labels, commits and folders along with the seed
    and mapping; the packet holds none of those, so the fingerprint in its template does not give the mapping away."""
    core = {key: manifest.get(key) for key in ("version", "seed", "arm_a", "arm_b", "tasks", "mapping")}
    return hashlib.sha256(json.dumps(core, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode("ascii")).hexdigest()


def score_template(tasks, mapping, manifest_id):
    purpose = purpose_tasks(tasks)
    items, pairs = {}, {}
    for task_id, pair in mapping.items():
        pairs[task_id] = dict.fromkeys((*WINNERS, "idea_similarity"))
        for item_id in pair:
            items[item_id] = {**dict.fromkeys(RUBRIC), "notes": ""}
            if task_id in purpose:
                items[item_id]["purpose_fit"] = None
        if task_id in purpose:
            pairs[task_id][PURPOSE_WINNER] = None
    return {"version": 1, "manifest": manifest_id, "items": items, "pairs": pairs}


def reviewer_prompt(tasks):
    lines = ["# 盲评说明", "", "请在全新上下文中独立评审。每个任务有两个编号，比较范围限于同一任务。",
             "先只看帧，写下前 3 秒发生了什么、各主要镜头传达了什么。再读需求与简报，用一两句话说清作品的意图，结合实际证据打分。",
             "", "## 单项评分（1–10 分）", ""]
    lines += [f"- `{key}` · {meaning}。" for key, meaning in RUBRIC.items()]
    lines += ["", "在 `notes` 记下简短理由和有证据的时刻。声音证据无法核验时，在备注说明，并沿用历史实验的 6 分。",
              "", "## 同一任务的对比", "",
              "用该任务的 `编号-1`、`编号-2` 或 `tie` 填写以下三项。", "",
              "- `more_novel` · 哪支的核心点子更新。",
              "- `better_craft` · 哪支做得更完整。",
              "- `would_ship` · 只能交付一支时会选哪支。", "",
              "另填 `idea_similarity`（0–10 的整数，10 表示核心点子相同）。"]
    purpose = purpose_tasks(tasks)
    if purpose:
        lines += ["", "## 讲述目的与角色", "",
                  "为以下任务的每个编号加评 `purpose_fit`（1–10 分），看成片是否明确服务于需求里的目的和讲述者角色，具体到这个场景。",
                  "每行只在本任务内选 `better_purpose_fit`，取该行的一个编号或 `tie`。", ""]
        lines += [f"- `{t['id']}-1` 与 `{t['id']}-2`" for t in tasks if t["id"] in purpose]
    lines += ["", "## 交回评分", "",
              "在本目录把 `scores.template.json` 另存为 `scores.json` 再填写，保留编号和 `manifest` 一行，它把评分对应到这一次的盲评包。",
              "只评一部分任务时，把未评任务的两个编号和它的对比行一起删去。`purpose_fit` 两个编号都填，或者都删去。"]
    return "\n".join(lines) + "\n"


def path_tokens(path):
    return {path.as_posix(), str(path), path.as_posix().replace("/", "\\")}


GENERIC_BRANCHES = {"main", "master", "head"}


def folder_names(directory, given):
    return [name for name in dict.fromkeys((directory.name, given.name)) if name not in ("", ".", "..")]


def require_distinctive(arms):
    """Labels and folder names are cut out of briefs as whole tokens. One that is a plain word or very short would cut
    ordinary text too ("baseline" from "the baseline grid"), so the pack refuses it."""
    for directory, given, run in arms:
        named = [("label", run["label"], f'change "label" in {(directory / "run.json").as_posix()}')]
        named += [("folder name", name, "rename the run folder") for name in folder_names(directory, given)]
        for what, value, fix in named:
            value = value.strip()
            if len(value) < 4 or PLAIN_WORD.fullmatch(value):
                raise BenchError(f"run {what} {value!r} is shorter than 4 characters or a plain word, which briefs can use as an "
                                 f"ordinary word: give it a hyphen, digit or second word ({fix})", 2)


def forbidden_tokens(arms):
    tokens = ["meta.json", "run.json"]
    for directory, given, run in arms:
        git = as_dict(run.get("git"))
        branch = git.get("branch")
        # A generic, short or plain-word branch name identifies nothing; as a token it would only cut ordinary words.
        if isinstance(branch, str) and (len(branch.strip()) < 4 or branch.strip().casefold() in GENERIC_BRANCHES
                                        or PLAIN_WORD.fullmatch(branch.strip())):
            branch = None
        head = git.get("head")
        short_head = head[:7] if isinstance(head, str) and len(head) >= 7 else None
        tokens.extend((run["label"], *folder_names(directory, given), head, short_head, branch))
        tokens.extend(path_tokens(directory) | path_tokens(given))
    tokens = {token for token in tokens if isinstance(token, str) and token.strip()}
    for token in list(tokens):
        tokens.update(json.dumps(token, ensure_ascii=ascii_only)[1:-1] for ascii_only in (False, True))
    return tokens


def contains_token(text, folded):
    text = text.casefold()
    return any(token in text for token in folded)


def redact(text, tokens, folded):
    """Cut each identifier where it stands as a whole token, never out of a longer word, then drop any line that still
    holds one. Returns the text, the identifiers cut and the lines dropped."""
    def whole(token):
        return ((r"(?<!\w)" if re.match(r"\w", token) else "") + re.escape(token)
                + (r"(?!\w)" if re.search(r"\w\Z", token) else ""))
    pattern = re.compile("|".join(whole(token) for token in sorted(tokens, key=lambda value: (-len(value), value))), re.I)
    clean, removed = pattern.subn("", text)
    # Unicode case folding can expand a character into several letters, and a token can sit inside a longer word.
    lines = clean.splitlines(keepends=True)
    kept = [line for line in lines if not contains_token(line, folded)]
    return "".join(kept), removed, len(lines) - len(kept)


def safe_numbers(values, folded):
    """Keep numeric values under plain identifiers, never file paths or arm names."""
    return {key: value for key, value in as_dict(values).items()
            if number(value) is not None and re.fullmatch(r"[\w.-]+", key) and not contains_token(key, folded)}


def verify_packet(packet, folded):
    for path in sorted(packet.rglob("*")):
        relative = path.relative_to(packet).as_posix()
        if contains_token(relative, folded):
            raise BenchError(f"blind packet contains an arm identifier in {relative}. Use distinctive run labels and paths.")
        if not path.is_file():
            continue
        # Also catch plain-text identifiers embedded in contact sheet data.
        errors = "replace" if path.suffix.lower() in (".jpg", ".png") else "strict"
        if contains_token(path.read_text(encoding="utf-8", errors=errors), folded):
            raise BenchError(f"blind packet contains an arm identifier in {relative}. Use distinctive run labels and paths.")


def contact_sheets(folder, film):
    """bin/vh sheet's pictures in out/check, the film's own when it has some. The other pictures there (concept boards
    with the project's name, rhythm charts, cast pages, scale crops …) are left out."""
    sheets = sorted(p for p in folder.glob("*") if SHEET.fullmatch(p.name) and p.is_file())
    own = [p for p in sheets if film is not None and SHEET.fullmatch(p.name)["stem"] == film.stem]
    return own or sheets


def write_item(item, task, project, tokens, folded):
    """One reviewer item: the prompt, and from the project its redacted brief, check numbers and contact sheets.
    Returns the identifiers cut from the brief and the lines dropped."""
    item.mkdir(parents=True)
    write_text(item / "PROMPT.txt", task["prompt"] + "\n")
    if project is None:
        return 0, 0
    brief = measurement.read_text(project / "BRIEF.md")
    found = measurement.film_records(project)
    sheets = contact_sheets(project / "out" / "check", found["film"])
    removed = dropped = 0
    if brief is not None:
        clean, removed, dropped = redact(brief, tokens | path_tokens(project), folded)
        write_text(item / "BRIEF.md", clean)
    check, av = found["check"], found["av_review"]
    if check is not None:
        safe = measurement.check_metrics(check)
        safe["finding_kinds"] = safe_numbers(check.get("finding_kinds"), folded)
        write_json(item / "check.summary.json", safe)
    if av is not None:
        findings = as_dict(av.get("findings"))
        safe = {"scores": safe_numbers(av.get("scores"), folded), "findings": {"total": number(findings.get("total"))}}
        for key in ("by_category", "by_severity"):
            safe["findings"][key] = safe_numbers(findings.get(key), folded)
        write_json(item / "av-review.summary.json", safe)
    if sheets:
        (item / "sheets").mkdir()
    for index, sheet in enumerate(sheets, 1):
        shutil.copyfile(sheet, item / "sheets" / f"sheet-{index:02d}{sheet.suffix.lower()}")
    return removed, dropped


def publish(staging_root, directory, force):
    """A failed pack leaves its predecessor in place. Other output files are left alone."""
    with output_dir(directory, force):
        old, placed = [], []
        try:
            for name in PACKET_FILES:
                target = directory / name
                if force and (target.exists() or target.is_symlink()):
                    backup = staging_root / f"previous-{name}"
                    target.replace(backup)
                    old.append((backup, target))
            for name in PACKET_FILES:
                target = directory / name
                (staging_root / name).replace(target)
                placed.append(target)
        except OSError:
            for target in reversed(placed):
                target.replace(staging_root / target.name)
            for backup, target in reversed(old):
                backup.replace(target)
            raise


def refuse_filled_scores(out):
    """A rebuilt pack replaces packet/ and manifest.json: scores a reviewer saved there would lose the mapping they need."""
    packet = out / "packet"
    filled = sorted(p for p in packet.glob("scores*.json") if p.name != "scores.template.json") if packet.is_dir() else []
    if filled:
        raise BenchError(f"{filled[0].as_posix()} holds a reviewer's scores for the current pack. Unblind them first (bench.py "
                         f"compare … --manifest {(out / 'manifest.json').as_posix()} --scores …), or move them out of the packet "
                         f"together with a copy of manifest.json, then rebuild.", 2)


def make_pack(out, seed, force, inputs):
    (dir_a, given_a, run_a, tasks_a), (dir_b, given_b, run_b, tasks_b) = inputs
    tasks = common_tasks(tasks_a, tasks_b)
    if not tasks:
        raise BenchError("the two runs have no common tasks", 2)
    for task in tasks:
        if tasks_a[task["id"]]["prompt"] != tasks_b[task["id"]]["prompt"]:
            raise BenchError(f"task {task['id']} has a different prompt in the two runs (tasks.json changed between their "
                             f"commits): both items of a pair must answer the same prompt", 2)
    if any(out == directory or directory.is_relative_to(out / "packet") for directory in (dir_a, dir_b)):
        raise BenchError("the blind output would overwrite an input run", 2)
    require_empty(out, force)
    refuse_filled_scores(out)
    arms = ((dir_a, given_a, run_a), (dir_b, given_b, run_b))
    require_distinctive(arms)
    mapping = {}
    for task in tasks:
        task_id = task["id"]
        order = ("A", "B") if hashlib.sha256(f"{seed}:{task_id}".encode("utf-8")).digest()[0] % 2 == 0 else ("B", "A")
        mapping[task_id] = {f"{task_id}-1": order[0], f"{task_id}-2": order[1]}
    manifest = {"version": 1, "seed": seed, "arm_a": arm_info(dir_a, run_a), "arm_b": arm_info(dir_b, run_b),
                "tasks": tasks, "mapping": mapping, "redactions": {}, "unreadable": {}}
    tokens = forbidden_tokens(arms)
    folded = {token.casefold() for token in tokens}
    sources = {"A": (dir_a, tasks_a), "B": (dir_b, tasks_b)}
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".bench-pack-") as temporary:
        root = Path(temporary)
        packet = root / "packet"
        packet.mkdir()
        for task_id, pair in mapping.items():
            for item_id, arm in pair.items():
                directory, arm_tasks = sources[arm]
                _, project, _ = measurement.task_project(directory, task_id)
                item = packet / "items" / item_id
                try:
                    removed, dropped = write_item(item, arm_tasks[task_id], project, tokens, folded)
                except (measurement.Unreadable, OSError) as exc:
                    # As measure does, one unreadable project leaves the rest: this item keeps only its prompt.
                    shutil.rmtree(item, ignore_errors=True)
                    write_item(item, arm_tasks[task_id], None, tokens, folded)
                    manifest["unreadable"][item_id] = str(exc)
                    continue
                if removed or dropped:
                    manifest["redactions"][item_id] = {"removed": removed, "lines_dropped": dropped}
        write_text(packet / "PROMPT.md", reviewer_prompt(tasks))
        write_json(packet / "scores.template.json", score_template(tasks, mapping, fingerprint(manifest)))
        write_json(root / "manifest.json", manifest)
        verify_packet(packet, folded)
        publish(root, out, force)
    return manifest


def validated_mapping(manifest, arm_a, arm_b, common):
    for key, expected in (("arm_a", arm_a), ("arm_b", arm_b)):
        actual = as_dict(manifest.get(key))
        if not all(field in actual and actual[field] == value for field, value in expected.items()):
            raise BenchError(f"manifest {key} does not match the supplied run")
    if type(manifest.get("seed")) is not int:
        raise BenchError("manifest seed must be an integer")
    tasks = task_index(manifest.get("tasks"), "manifest")
    expected_pairs = {task["id"]: task["contrast_pair"] for task in common}
    for task_id, task in tasks.items():
        if task_id not in expected_pairs or "contrast_pair" not in task or task["contrast_pair"] != expected_pairs[task_id]:
            raise BenchError(f"manifest task {task_id} does not match the supplied runs")
    mapping = as_dict(manifest.get("mapping"))
    if not tasks or mapping.keys() != tasks.keys():
        raise BenchError("manifest mapping must cover its task IDs")
    for task_id, pair in mapping.items():
        if (not isinstance(pair, dict) or pair.keys() != {f"{task_id}-1", f"{task_id}-2"}
                or sorted(pair.values(), key=str) != ["A", "B"]):
            raise BenchError(f"manifest mapping for {task_id} must give one item to each arm")
    return mapping, purpose_tasks(tasks.values())


def rubric_values(item_id, row, eligible):
    dims = [*RUBRIC]
    if eligible and "purpose_fit" in row:
        dims.append("purpose_fit")
    if row.keys() - (set(dims) | {"notes"}):
        raise BenchError(f"scores item {item_id} has an unknown rubric field")
    if not isinstance(row.get("notes", ""), str):
        raise BenchError(f"scores item {item_id}.notes must be text")
    for dim in dims:
        value = number(row.get(dim))
        if value is None or not 1 <= value <= 10:
            raise BenchError(f"scores item {item_id}.{dim} must be a number from 1 to 10")
    return {dim: row[dim] for dim in dims}


def unblind(manifest_path, scores_path, arm_a, arm_b, common):
    manifest = read_versioned(manifest_path)
    mapping, eligible = validated_mapping(manifest, arm_a, arm_b, common)
    scores = read_versioned(scores_path)
    if scores.get("manifest") != fingerprint(manifest):
        if "manifest" not in scores:
            raise BenchError(f"{scores_path.as_posix()} has no manifest fingerprint: fill a copy of this pack's scores.template.json")
        raise BenchError(f"{scores_path.as_posix()} was filled for another blind pack than {manifest_path.as_posix()} (rebuilt "
                         f"since, or a different one): its items would be credited to the wrong runs")
    items, pairs = scores.get("items"), scores.get("pairs")
    if not isinstance(items, dict) or not isinstance(pairs, dict):
        raise BenchError("scores must have items and pairs objects")
    item_map = {item: (task_id, arm) for task_id, pair in mapping.items() for item, arm in pair.items()}
    arm_scores = {"A": [], "B": []}
    for item_id, row in items.items():
        if item_id not in item_map or not isinstance(row, dict):
            raise BenchError(f"scores item {item_id!r} must be an object for an ID in the manifest")
        task_id, arm = item_map[item_id]
        arm_scores[arm].append(rubric_values(item_id, row, task_id in eligible))
    for task_id, pair in mapping.items():
        scored = [item for item in pair if item in items]
        if len(scored) == 1:
            other = next(item for item in pair if item not in items)
            raise BenchError(f"scores cover {scored[0]} but not {other}: score both items of task {task_id} or remove both")
        if (task_id in pairs) != bool(scored):
            raise BenchError(f"scores pair {task_id} must be given exactly when {task_id}-1 and {task_id}-2 are both scored")
        if scored and len({"purpose_fit" in items[item] for item in pair}) > 1:
            raise BenchError(f"scores give purpose_fit for one item of task {task_id} only: give it for both or neither")
    if not pairs:
        raise BenchError("scores cover no task: score at least one pair")
    wins = {key: dict.fromkeys(("A", "B", "tie"), 0) for key in WINNERS}
    similarity = []
    for task_id, row in pairs.items():
        if task_id not in mapping or not isinstance(row, dict):
            raise BenchError(f"scores pair {task_id!r} must be an object for a task in the manifest")
        fields = [*WINNERS]
        if task_id in eligible and PURPOSE_WINNER in row:
            fields.append(PURPOSE_WINNER)
        if row.keys() - (set(fields) | {"idea_similarity"}):
            raise BenchError(f"scores pair {task_id} has an unknown comparison field")
        for key in fields:
            winner = row.get(key)
            if not isinstance(winner, str) or winner not in (*mapping[task_id], "tie"):
                raise BenchError(f"scores pair {task_id}.{key} must be {task_id}-1, {task_id}-2, or tie")
            arm = mapping[task_id].get(winner, "tie")
            wins.setdefault(key, dict.fromkeys(("A", "B", "tie"), 0))[arm] += 1
        value = row.get("idea_similarity")
        if type(value) is not int or not 0 <= value <= 10:
            raise BenchError(f"scores pair {task_id}.idea_similarity must be an integer from 0 to 10")
        similarity.append(value)
    return {"scores": deltas(measurement.mean_scores(arm_scores["A"]), measurement.mean_scores(arm_scores["B"])),
            "wins": wins, "mean_idea_similarity": mean(similarity) if similarity else None}
