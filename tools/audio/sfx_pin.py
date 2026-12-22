"""Pin built-in SFX variants in an events.json file so later edits never re-roll untouched sounds.

Stdlib only (zero numpy/scipy dependency, fast enough to run before any local SFX edit).

usage (via bin/vh sfx pin):
  bin/vh sfx pin <events.json> [--from <sidecar.events.json|meta.json>] [--lib DIR] [--dry-run] [--json]

Background (Experiment B):
  Unpinned events of varying built-ins derive their variant from a whole-table salt of the sound counts
  in events.json ("click×6 pop×3 whoosh×5") and their occurrence order. Adding or deleting one event
  re-rolls every unpinned built-in event in the film. Stamping each adopted event's current "variant"
  integer into events.json locks its sound permanently while keeping unresolved time references ("@a4>",
  "@#click_1", {"$music": [bar, beat]}) intact and staying 100% compatible with existing sfx/mix/qa tools.

Exit: 0 ok · 1 failed · 2 usage / not_found / invalid.
"""
import argparse
import contextlib
import hashlib
import json
import os
import sys
import tempfile
import zlib
from pathlib import Path

if __name__ == "__main__" and not __package__:   # run as a file: tools/ first on the path, not this folder
    sys.path[0] = str(Path(__file__).resolve().parents[1])

from audio import time_refs
import activity
import jsonerr
import ovh_filelock

# Mirrors tools/audio/sfx.py SPEC/FIXED exactly (stdlib-only copy so `sfx pin` needs no numpy/scipy).
VARYING_BUILTINS = frozenset({
    "whoosh", "swish_rev", "whip", "swoosh_tonal", "air", "paper", "tape", "shimmer",
    "click", "tick", "pop", "shutter", "typing", "glitch",
    "riser", "impact", "boom",
})
FIXED_BUILTINS = frozenset({"ding", "success", "error", "toggle"})
ALL_BUILTINS = VARYING_BUILTINS | FIXED_BUILTINS
MANIFEST = "sfx-lib.json"


def salt(events):
    """Exact mirror of tools/audio/sfx.py:salt(events)."""
    c = {}
    for e in events:
        c[str(e.get("sfx"))] = c.get(str(e.get("sfx")), 0) + 1
    return zlib.crc32(" ".join(f"{k}×{c[k]}" for k in sorted(c)).encode())


def occurrences(events):
    """Exact mirror of tools/audio/sfx.py:occurrences(events)."""
    seen, out = {}, [0] * len(events)
    for k in sorted(range(len(events)), key=lambda idx: (float(events[idx].get("t", 0)), idx)):
        n = str(events[k].get("sfx"))
        out[k] = seen.get(n, 0)
        seen[n] = out[k] + 1
    return out


def derived(name, salt_, occ):
    """Exact mirror of tools/audio/sfx.py:derived(name, salt_, occ)."""
    return (1 + zlib.crc32(f"{name}|{salt_}".encode()) % 9999) * 1000 + min(int(occ), 999)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _lib_overrides(lib_dir):
    """Built-in names shadowed by a user/modified WAV inside --lib DIR (never pinned)."""
    if not lib_dir:
        return set()
    d = Path(lib_dir)
    if not d.is_dir():
        return set()
    man_path = d / MANIFEST
    manifest = None
    if man_path.is_file():
        try:
            raw = json.loads(man_path.read_text(encoding="utf-8"))
            if isinstance(raw, dict) and isinstance(raw.get("sounds"), dict):
                manifest = {k: v.get("sha256") for k, v in raw["sounds"].items() if isinstance(v, dict)}
        except (OSError, ValueError):
            manifest = None
    shadowed = set()
    for name in VARYING_BUILTINS:
        wav = d / f"{name}.wav"
        if not wav.is_file():
            continue
        if manifest is not None:
            if name not in manifest or _sha256(wav) != manifest[name]:
                shadowed.add(name)
        else:
            # Without sfx-lib.json we cannot prove byte identity without numpy; stay conservative and skip.
            shadowed.add(name)
    return shadowed


def _load_from_variants(from_path):
    """Read per-index variant integers from a <out>.events.json sidecar or stems/meta.json."""
    p = Path(from_path)
    if not p.is_file():
        raise FileNotFoundError(f"--from {from_path}: no such file")
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("events"), list):
        raise ValueError(f"--from {from_path}: expected a JSON object with an events list (sidecar or stems/meta.json)")
    by_idx = {}
    gains = data.get("event_gains") if isinstance(data.get("event_gains"), list) else None
    for pos, row in enumerate(data["events"]):
        if not isinstance(row, dict):
            continue
        if isinstance(row.get("i"), int) and not isinstance(row.get("i"), bool):
            idx = row["i"]
        elif gains and pos < len(gains) and isinstance(gains[pos], dict) and isinstance(gains[pos].get("i"), int) and not isinstance(gains[pos].get("i"), bool):
            idx = gains[pos]["i"]
        else:
            idx = pos
        v = row.get("variant")
        if isinstance(v, int) and not isinstance(v, bool) and v >= 0:
            by_idx[idx] = (row.get("sfx"), v)
    return by_idx


@contextlib.contextmanager
def _locked(target):
    if ovh_filelock.is_reparse_or_symlink(target):
        raise ValueError(f"{target}: symlinks are not allowed")
    lock = target.with_name(f".{target.name}.lock")
    if ovh_filelock.is_reparse_or_symlink(lock):
        raise ValueError(f"{lock}: symlinks are not allowed")
    with ovh_filelock.hold(lock, shared=False, blocking=True):
        yield


def _atomic_write_json(target, data):
    fd, name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    try:
        mask = os.umask(0)
        os.umask(mask)
        try:
            os.chmod(name, 0o666 & ~mask)
        except OSError:
            pass
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(name, target)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def pin_events(raw_doc, resolved_events, *, from_variants=None, lib_dir=None, cwd=None):
    """Return (updated_doc, summary_dict) with derived/adopted variant ints stamped on varying built-ins."""
    if isinstance(raw_doc, list):
        doc = json.loads(json.dumps(raw_doc))
        raw_list = doc
    elif isinstance(raw_doc, dict) and isinstance(raw_doc.get("events"), list):
        doc = json.loads(json.dumps(raw_doc))
        raw_list = doc["events"]
    else:
        raise ValueError("events.json must be a JSON list or a {\"refs\", \"events\"} object")

    if len(raw_list) != len(resolved_events):
        raise ValueError("resolved event count does not match raw events list")

    sl = salt(resolved_events)
    occs = occurrences(resolved_events)
    shadowed = _lib_overrides(lib_dir)
    root = Path(cwd or ".")

    pinned = 0
    already_pinned = 0
    skipped = 0
    details = []

    for idx, (raw_e, res_e, occ) in enumerate(zip(raw_list, resolved_events, occs)):
        if not isinstance(raw_e, dict):
            skipped += 1
            continue
        name = raw_e.get("sfx")
        if not isinstance(name, str) or not name:
            skipped += 1
            continue
        if "variant" in raw_e:
            already_pinned += 1
            details.append({"i": idx, "sfx": name, "variant": raw_e["variant"], "status": "already_pinned"})
            continue
        if name not in VARYING_BUILTINS:
            skipped += 1
            details.append({"i": idx, "sfx": name, "variant": None, "status": "fixed_signal" if name in FIXED_BUILTINS else "recording_or_pack"})
            continue
        if name in shadowed or "/" in name or (root / name).exists():
            skipped += 1
            details.append({"i": idx, "sfx": name, "variant": None, "status": "shadowed_by_file"})
            continue
        if from_variants is not None and idx in from_variants and from_variants[idx][0] == name:
            v = from_variants[idx][1]
            how = "from"
        else:
            v = derived(name, sl, occ)
            how = "derived"
        raw_e["variant"] = int(v)
        pinned += 1
        details.append({"i": idx, "sfx": name, "variant": int(v), "status": f"pinned_{how}"})

    return doc, {
        "pinned": pinned,
        "already_pinned": already_pinned,
        "skipped": skipped,
        "total": len(raw_list),
        "events": details,
    }


def parser():
    ap = argparse.ArgumentParser(prog="bin/vh sfx pin", description=__doc__.split("\n\n")[0])
    ap.add_argument("events_file", help="path to audio/events.json")
    ap.add_argument("--from", dest="from_file", help="adopt recorded variants from <out>.events.json or stems/meta.json")
    ap.add_argument("--lib", help="optional --lib folder used when placing SFX (respects custom WAV overrides)")
    ap.add_argument("--dry-run", action="store_true", help="compute and report without writing events.json")
    ap.add_argument("--json", action="store_true", help="print structured JSON summary to stdout")
    return ap


def main(argv=None):
    a = parser().parse_args(argv)
    target = Path(a.events_file)
    if not target.is_file():
        return jsonerr.fail("not_found", f"sfx pin: no such file: {target}", rc=2)
    from_variants = None
    if a.from_file:
        try:
            from_variants = _load_from_variants(a.from_file)
        except FileNotFoundError as e:
            return jsonerr.fail("not_found", f"sfx pin: {e}", rc=2)
        except (ValueError, json.JSONDecodeError) as e:
            return jsonerr.fail("invalid", f"sfx pin: {e}", rc=2)
        except OSError as e:
            return jsonerr.fail("failed", f"sfx pin: {e}", rc=1)
    try:
        with _locked(target):
            try:
                raw_doc = json.loads(target.read_text(encoding="utf-8"))
            except json.JSONDecodeError as e:
                return jsonerr.fail("invalid", f"sfx pin: {target}: invalid JSON ({e})", rc=2)
            try:
                resolved_events, _, _ = time_refs.load_events(str(target))
            except time_refs.RefError as e:
                return jsonerr.fail("invalid", f"sfx pin: {e}", rc=2)
            updated, info = pin_events(raw_doc, resolved_events, from_variants=from_variants, lib_dir=a.lib)
            wrote = bool(info["pinned"] and not a.dry_run)
            if wrote:
                _atomic_write_json(target, updated)
    except ValueError as e:
        return jsonerr.fail("invalid", f"sfx pin: {e}", rc=2)
    except OSError as e:
        return jsonerr.fail("failed", f"sfx pin: {e}", rc=1)

    res = {
        "version": 1,
        "tool": "bin/vh sfx pin",
        "file": str(target),
        "dry_run": bool(a.dry_run),
        "wrote": wrote,
        **info,
    }
    if wrote:
        activity.note(f"pinned {info['pinned']} SFX variant(s) in {target.name}", [target])
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=1))
    else:
        verb = "would pin" if a.dry_run else "pinned"
        print(f"sfx pin {target}: {verb} {info['pinned']} ({info['already_pinned']} already pinned, {info['skipped']} fixed/recording)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(jsonerr.guard(lambda: main()))
    except BrokenPipeError:
        sys.exit(0)
