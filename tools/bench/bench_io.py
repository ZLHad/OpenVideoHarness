"""File I/O and validation shared by the local benchmark commands."""
import json
import math
import re
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path


class BenchError(Exception):
    def __init__(self, message, status=1):
        super().__init__(message)
        self.status = status


def as_dict(value):
    return value if isinstance(value, dict) else {}


def as_list(value):
    return value if isinstance(value, list) else []


def number(value):
    if type(value) is int or (type(value) is float and math.isfinite(value)):
        return value
    return None


def delta(a, b):
    a, b = number(a), number(b)
    return {"a": a, "b": b, "delta": b - a if a is not None and b is not None else None}


def deltas(a, b):
    return {key: delta(a.get(key), b.get(key)) for key in sorted(a.keys() | b.keys())}


def json_text(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + "\n"


def write_text(path, text):
    """Replace a file after its new contents are complete, including on Windows."""
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", newline="\n",
                                         prefix=f".{path.name}.", delete=False) as handle:
            temp = Path(handle.name)
            handle.write(text)
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def write_json(path, value):
    write_text(path, json_text(value))


def unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("duplicate JSON field")
    return fields


def read_versioned(path, *, missing_hint=None):
    try:
        contents = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
    except FileNotFoundError:
        hint = f". {missing_hint}" if missing_hint else ""
        raise BenchError(f"{path.as_posix()} is missing{hint}", 2 if missing_hint else 1) from None
    except (OSError, ValueError) as exc:
        raise BenchError(f"cannot read {path.as_posix()}: {exc}") from exc
    version = as_dict(contents).get("version")
    if number(version) != 1:
        raise BenchError(f"{path.as_posix()}: expected a version 1 JSON object")
    return contents


def optional_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None


def task_index(rows, description):
    if not isinstance(rows, list):
        raise BenchError(f"{description}: expected a tasks array")
    indexed = {}
    for row in rows:
        task_id = as_dict(row).get("id")
        if not isinstance(task_id, str) or not re.fullmatch(r"[A-Z][A-Z0-9]*", task_id):
            raise BenchError(f"{description}: invalid task ID {task_id!r}")
        if task_id in indexed:
            raise BenchError(f"{description}: duplicate task ID {task_id}")
        indexed[task_id] = row
    return indexed


def read_run(directory):
    path = directory / "run.json"
    run = read_versioned(path, missing_hint="Run bench.py init first.")
    if not isinstance(run.get("label"), str) or not run["label"].strip():
        raise BenchError(f"{path.as_posix()}: expected a run label")
    tasks = task_index(run.get("tasks"), path.as_posix())
    for task in tasks.values():
        if not isinstance(task.get("prompt"), str) or not task["prompt"].strip():
            raise BenchError(f"{path.as_posix()}: {task['id']} has no prompt")
    return run, tasks


def require_empty(directory, force, *, ignore=None):
    if directory.exists() and not directory.is_dir():
        raise BenchError(f"{directory.as_posix()} is not a directory", 2)
    if directory.is_dir() and not force and any(p != ignore for p in directory.iterdir()):
        raise BenchError(f"{directory.as_posix()} is not empty. Use --force to regenerate its benchmark files.", 2)


@contextmanager
def output_dir(directory, force):
    require_empty(directory, force)
    directory.mkdir(parents=True, exist_ok=True)
    marker = directory / ".bench-writing"
    try:
        marker.mkdir()
    except FileExistsError:
        try:
            age = f", made {int(max(0, time.time() - marker.stat().st_mtime) // 60)} min ago"
        except OSError:
            age = ""
        raise BenchError(f"{marker.as_posix()} exists{age}: another bench.py command is writing to {directory.as_posix()}, "
                         f"or one was stopped part way. If none is running, delete {marker.as_posix()} and retry.", 2) from None
    try:
        require_empty(directory, force, ignore=marker)
        yield
    finally:
        marker.rmdir()


def arm_info(directory, run):
    return {"label": run["label"], "git_head": as_dict(run.get("git")).get("head"), "dir": directory.as_posix()}
