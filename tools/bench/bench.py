"""Run the maintainer benchmark on local task and film artifacts."""
import argparse
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

if __name__ == "__main__" and not __package__:
    sys.path[0] = str(Path(__file__).resolve().parents[1])

import readpath
import schemalite
from bench import blind_review, comparison, measurement
from bench.bench_io import (BenchError, arm_info, as_dict, json_text, output_dir, read_run,
                           read_versioned, require_empty, task_index, write_json, write_text)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SUITES = ("core", "extended", "all")
STATUSES = ("missing", "unreadable", "unchecked", "pass", "fail")
STALE_NOTES = {"stale": "the film changed since its check", "other_film": "check of another film (this film has none)"}


def catalog():
    schema = schemalite.load(HERE / "tasks.schema.json")
    data = schemalite.load(HERE / "tasks.json")
    unknown = schemalite.keywords(schema)
    problems = schemalite.problems(schema, data)
    if unknown or problems:
        messages = [*(f"unsupported schema keyword: {key}" for key in sorted(unknown)), *problems]
        raise BenchError("invalid task catalog:\n  " + "\n  ".join(messages))
    return task_index(data["tasks"], "tasks.json")


def suite_tasks(tasks, suite):
    return {key: task for key, task in tasks.items() if suite == "all" or task["suite"] == suite}


def selected_tasks(tasks, requested, known=None):
    if requested is None:
        return list(tasks.values())
    ids = {part.strip() for part in requested.split(",")}
    if "" in ids:
        raise BenchError("--tasks expects comma-separated task IDs", 2)
    unknown = ids - (tasks if known is None else known).keys()
    if unknown:
        raise BenchError(f"unknown task ID(s): {', '.join(sorted(unknown))}", 2)
    outside = ids - tasks.keys()
    if outside:
        raise BenchError(f"task ID(s) outside the selected suite: {', '.join(sorted(outside))}. Use --suite all.", 2)
    return [task for key, task in tasks.items() if key in ids]


def git(*args):
    try:
        process = subprocess.run(["git", "--no-optional-locks", "-c", "core.fsmonitor=false", "-C", str(ROOT), *args],
                                 env={**os.environ, "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""},
                                 capture_output=True, encoding="utf-8", errors="replace", timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return process.stdout.strip() if process.returncode == 0 else None


def git_snapshot():
    head = git("rev-parse", "--verify", "HEAD") or None
    branch = git("symbolic-ref", "--quiet", "--short", "HEAD") or None
    status = git("status", "--porcelain=v1", "--untracked-files=normal")
    return {"head": head, "branch": branch, "dirty": bool(status) if status is not None else None}


def cmd_list(args):
    tasks = list(suite_tasks(catalog(), args.suite).values())
    if args.json:
        print(json_text({"version": 1, "suite": args.suite, "tasks": tasks}), end="")
    else:
        print("ID\tSUITE\tPAIR\tASPECT\tEFFORT\tNARRATION\tTITLE")
        for task in tasks:
            print(task["id"], task["suite"], task["contrast_pair"] or "—", task["expected_aspect"], task["effort"],
                  "yes" if task["has_narration"] else "no", task["title"], sep="\t")


def cmd_init(args):
    directory = args.run_dir.expanduser().resolve()
    require_empty(directory, args.force)
    all_tasks = catalog()
    tasks = selected_tasks(suite_tasks(all_tasks, args.suite), args.tasks, all_tasks)
    label = args.label if args.label is not None else directory.name
    if not label.strip() or not tasks:
        raise BenchError("init needs a non-empty label and at least one task", 2)
    run = {
        "version": 1, "label": label, "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "git": git_snapshot(),
        "docs": {"claude_bytes": (ROOT / "CLAUDE.md").stat().st_size, "agents_bytes": (ROOT / "AGENTS.md").stat().st_size,
                 "readpath": readpath.table()},
        "suite": args.suite, "tasks": tasks,
    }
    tasks_dir = directory / "tasks"
    with output_dir(directory, args.force):
        for task_dir in (tasks_dir, *(tasks_dir / task["id"] for task in tasks)):
            if task_dir.is_symlink() or task_dir.resolve() != task_dir:
                raise BenchError(f"{task_dir.as_posix()}: refusing to initialize through a linked task directory", 2)
            if task_dir.exists() and not task_dir.is_dir():
                raise BenchError(f"{task_dir.as_posix()} is not a directory", 2)
        (directory / "summary.json").unlink(missing_ok=True)
        for task in tasks:
            task_dir = tasks_dir / task["id"]
            task_dir.mkdir(parents=True, exist_ok=True)
            write_text(task_dir / "PROMPT.txt", task["prompt"] + "\n")
            write_json(task_dir / "meta.json", {"version": 1, "task_id": task["id"], "project": None, "runner": None,
                                               "model": None, "wall_s": None, "tokens_in": None, "tokens_out": None,
                                               "cost_usd": None, "notes": ""})
        write_json(directory / "run.json", run)
    if args.json:
        print(json_text(run), end="")
    else:
        print(f"Initialized {len(tasks)} task(s) for {label} in {directory.as_posix()}")


def cmd_measure(args):
    directory = args.run_dir.expanduser().resolve()
    run, tasks = read_run(directory)
    selected = selected_tasks(tasks, args.tasks)
    path = directory / "summary.json"
    path.unlink(missing_ok=True)   # a measurement that stops part way leaves no summary of an earlier state
    rows = [measurement.measure_task(directory, task["id"]) for task in selected]
    aggregate = measurement.aggregate(rows)
    summary = {"version": 1, "label": run["label"], "suite": run.get("suite"), "tasks": rows, "aggregates": aggregate}
    write_json(path, summary)
    if args.json:
        print(json_text(summary), end="")
    else:
        for row in rows:
            value = row["slide_deck_risk"]["value"]
            notes = [STALE_NOTES.get(row["check_freshness"]), row["reason"]]
            print(f"{row['id']:<4} {row['status']:<10} slide deck risk {comparison.cell(value)}"
                  + "".join(f" · {note}" for note in notes if note))
        print(f"Floor pass {aggregate['floor_pass_count']}/{aggregate['checked_tasks']} checked · {path.as_posix()}")


def cmd_blind_pack(args):
    inputs = []
    for given in (args.dir_a, args.dir_b):
        directory = given.expanduser().resolve()
        run, tasks = read_run(directory)
        inputs.append((directory, given.expanduser().absolute(), run, tasks))
    output = args.out.expanduser().resolve()
    manifest = blind_review.make_pack(output, args.seed, args.force, inputs)
    for item_id, reason in manifest["unreadable"].items():
        print(f"bench: warning: item {item_id} has only its prompt: {reason}", file=sys.stderr)
    if args.json:
        print(json_text(manifest), end="")
    else:
        redactions = manifest["redactions"].values()
        removed, dropped = sum(r["removed"] for r in redactions), sum(r["lines_dropped"] for r in redactions)
        print(f"Prepared {len(manifest['tasks'])} blind pair(s) in {(output / 'packet').as_posix()} · "
              f"{removed} identifier(s) cut from {len(redactions)} brief(s)" + (f", {dropped} line(s) dropped" if dropped else ""))


def recorded_tasks(directory, tasks):
    path = directory / "summary.json"
    summary = read_versioned(path, missing_hint="Run bench.py measure for this directory first.")
    rows = task_index(summary.get("tasks"), path.as_posix())
    for task_id, row in rows.items():
        if task_id not in tasks or row.get("status") not in STATUSES:
            raise BenchError(f"{path.as_posix()}: {task_id} is not a valid measured task")
    return rows


def cmd_compare(args):
    if (args.manifest is None) != (args.scores is None):
        raise BenchError("--manifest and --scores must be supplied together", 2)
    dir_a, dir_b = (p.expanduser().resolve() for p in (args.dir_a, args.dir_b))
    run_a, tasks_a = read_run(dir_a)
    run_b, tasks_b = read_run(dir_b)
    rows_a, rows_b = recorded_tasks(dir_a, tasks_a), recorded_tasks(dir_b, tasks_b)
    arm_a, arm_b = arm_info(dir_a, run_a), arm_info(dir_b, run_b)
    blind = None
    if args.manifest is not None:
        common = blind_review.common_tasks(tasks_a, tasks_b)
        blind = blind_review.unblind(args.manifest.expanduser(), args.scores.expanduser(), arm_a, arm_b, common)
    objective = comparison.objective(rows_a, rows_b, as_dict(run_a.get("docs")), as_dict(run_b.get("docs")))
    result = {"version": 1, "arm_a": arm_a, "arm_b": arm_b, **objective, "blind": blind}
    out = args.out.expanduser() if args.out is not None else None
    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        write_text(out, comparison.markdown(result))
    if args.json:
        print(json_text(result), end="")
    elif out is None:
        print(comparison.markdown(result), end="")


def main(argv=None):
    parser = argparse.ArgumentParser(prog="bench.py", description=__doc__)
    commands = parser.add_subparsers(required=True)
    listing = commands.add_parser("list", help="list benchmark tasks")
    listing.add_argument("--suite", choices=SUITES, default="all")
    init = commands.add_parser("init", help="snapshot the repo and write task prompts and metadata templates")
    init.add_argument("run_dir", type=Path)
    init.add_argument("--suite", choices=SUITES, default="core")
    init.add_argument("--tasks", metavar="ID,ID", help="restrict the suite to these task IDs")
    init.add_argument("--label")
    init.add_argument("--force", action="store_true")
    measure = commands.add_parser("measure", help="summarize existing project artifacts")
    measure.add_argument("run_dir", type=Path)
    measure.add_argument("--tasks", metavar="ID,ID")
    blind = commands.add_parser("blind-pack", help="prepare anonymized items for a paired review")
    blind.add_argument("dir_a", type=Path)
    blind.add_argument("dir_b", type=Path)
    blind.add_argument("--out", required=True, type=Path)
    blind.add_argument("--seed", type=int, default=1)
    blind.add_argument("--force", action="store_true")
    compare = commands.add_parser("compare", help="compare measurements and optional blind scores")
    compare.add_argument("dir_a", type=Path)
    compare.add_argument("dir_b", type=Path)
    compare.add_argument("--manifest", type=Path)
    compare.add_argument("--scores", type=Path)
    compare.add_argument("--out", type=Path)
    for command, handler in ((listing, cmd_list), (init, cmd_init), (measure, cmd_measure),
                             (blind, cmd_blind_pack), (compare, cmd_compare)):
        command.add_argument("--json", action="store_true")
        command.set_defaults(handler=handler)
    args = parser.parse_args(argv)
    try:
        args.handler(args)
    except BenchError as exc:
        print(f"bench: {exc}", file=sys.stderr)
        return exc.status
    except (OSError, ValueError) as exc:
        print(f"bench: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
