"""Check and resolve pack recordings, and keep the recordings used in a project on record."""
import hashlib
import json
import shutil
import tempfile
from collections import defaultdict
from pathlib import Path

import pack_roots
from assets import fetch, ledger, licenses
from audio import hit, library

# Checked against sfx.LIB in sound_packs_portable.py so pack check can stay stdlib-only.
BUILTINS = ("click", "tick", "pop", "toggle", "typing", "whoosh", "swish_rev", "riser", "impact", "boom",
            "ding", "success", "error", "glitch", "shutter", "whip", "swoosh_tonal", "air", "paper", "tape", "shimmer")


def check(root, files):
    bad = []
    sounds = list(pack_roots.sound_items(root, bad))
    if bad:
        return bad
    unlisted = set(files) - {path for _, path in sounds} - {root / "index.json"}
    bad.extend(f"{path.as_posix()}: not listed in the sounds index" for path in sorted(unlisted))
    for sound, path in sounds:
        ident = sound["id"]
        if ident in BUILTINS:
            bad.append(f"{ident}: sound ID is reserved for a built-in sfx")
        data = pack_roots.read_file(path, root=root)
        if hashlib.sha256(data).hexdigest() != sound["sha256"]:
            bad.append(f"{ident}: sha256 does not match {sound['file']}")
            continue
        duration, channels, rate = library.probe(path)
        if not (duration is not None and 0 <= duration < float("inf") and channels and rate):
            bad.append(f"{ident}: ffprobe could not read the sound's duration")
        elif abs(duration - sound["duration"]) > 0.001:
            bad.append(f"{ident}: duration {sound['duration']} s does not match {duration} s in {sound['file']}")
    return bad


def is_reference(name):
    pack, sep, short = name.partition(":")
    if sep and not pack_roots.ID.fullmatch(pack):
        return False
    return bool(pack_roots.SOUND_ID.fullmatch(short if sep else name))


def catalog(project=None):
    items, records = defaultdict(list), {}
    for pack, tier, layer, root, folder in pack_roots.iter_sources("sounds", project):
        for sound, path in pack_roots.sound_items(root):
            name = sound["id"]
            if name not in BUILTINS:
                item = pack_roots.Item(pack, tier, layer, root, name, path, "sounds", folder)
                items[name].append(item)
                records[item] = sound
    return items, records


def list_sounds():
    items, records = catalog()
    shown = set()
    for name in sorted(items):
        for item in items[name]:
            if item.full_name not in shown:
                row = records[item]
                print(f"{item.full_name}  {row['family']}  {row['duration']:.3f} s  hit {row['hit']:.3f} s  ({item.layer})")
                shown.add(item.full_name)


def stage(item, sound, dest, project):
    """Decode and record the same bytes, even if a linked pack is edited during placement."""
    data = pack_roots.read_file(item.path, root=item.pack_dir)
    if hashlib.sha256(data).hexdigest() != sound["sha256"]:
        raise ValueError(f"{item.full_name}: sha256 changed. Run pack check {item.pack_dir.as_posix()}")
    if project is not None:
        cls, _ = licenses.classify(sound["license"])
        policy, origin = ledger.policy_of(project)
        if not licenses.accepted(cls, policy):
            raise ValueError(f"{item.full_name}: {cls}: Assets: {policy} ({origin}) does not take it")
    manifest = pack_roots.read_manifest(item.pack_dir)
    if manifest["id"] != item.pack:
        raise ValueError(f"{item.full_name}: pack ID changed while resolving the sound")
    dest.write_bytes(data)
    return {"id": item.pack, "pack_version": manifest["pack_version"], "sound_id": item.name,
            "sha256": sound["sha256"], "license": sound["license"], "source_url": fetch.redact(sound["source_url"])}


def remember(project, path, pack, sound):
    """Keep a project-relative copy and use the same asset ledger as sfx pick."""
    key = hashlib.sha256(json.dumps([pack, sound], sort_keys=True).encode("utf-8")).hexdigest()[:16]
    dest = project / "audio" / "sfx" / f"{ledger.slug(pack['sound_id'])}-{key}{path.suffix}"
    if dest.exists():
        if ledger.sha256_file(dest) != pack["sha256"]:
            raise ValueError(f"{dest.as_posix()}: the project's pack sound copy has changed")
    else:
        dest.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".sound-", dir=dest.parent) as tmp:
            staged = Path(tmp) / dest.name
            shutil.copyfile(path, staged)
            staged.replace(dest)
    relative = ledger.rel(project, dest)
    _, entries, _ = ledger.entries(project)
    if any(r["record"].get("path") == relative and "removed" not in r["record"] and r["record"].get("pack") == pack
           and r["record"].get("sha256") == pack["sha256"] for r in entries):
        return
    ledger.add(project, dest, kind="audio", license=pack["license"],
               source={"origin": "library", "library": pack["id"], "url": sound["source_url"],
                       "author": sound["creator"], "title": sound["title"]},
               tags=["sfx", sound["family"]], used_by=["sfx"],
               extra={"pack": pack, "sound": {"kind": "sfx", "duration": sound["duration"], "hit_ms": hit.ms(sound["hit"])}},
               by="bin/vh sfx place")
