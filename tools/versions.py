"""bin/vh versions: every film bin/vh render, patch and mux made in a project, one version each, and the two things a
client does with them: compare a moment of two, and make an earlier one the current film again.

usage: bin/vh versions <project> [--json]
       bin/vh versions compare <project> <vA> <vB> --t <seconds> [--wipe [0.5]] [--out f.png] [--json]
       bin/vh versions use <project> <vN> [--project | --video-only] [--expect-current <vM>] [--expect-stamp <stamp>] [--snapshot <pN>] [--json]
       bin/vh versions audit <project> <A> <B> [--span s-e]… [--change picture|sound|both] [--level packets|full] [--json]
       bin/vh versions keep add|list|end <project> …   (bin/vh versions keep -h)
<project> is a folder (or a file inside it), or a name under $OVH_PROJECTS / projects/ (the date prefix optional).

The record is <project>/out/versions/versions.json. Each render, patch or mux of a video inside a project adds a version:
an id (v1, v2, …, never reused), when, the film's path (`film`) and where its bytes are now (`file`), its .render.json,
how it was made (render, patch, mux, or found: a film that was already at the path, made by another tool or before
versions were recorded), the version it follows (`from`: the one it replaced at its path, the one it was patched from, or
the one whose picture mux put the sound on), the spans it changed (a render: the whole film; a patch: its frames and
seconds, the frames drawn again to the keyframes, and the shots and chapters they cross; a mux: its sound), an optional
--note, and the check record of that file once there is one.
  list      the versions, oldest first; --json: {"version": 1, "project", "record", "keep", "current": {film: id},
            "kept_bytes", "stamp", "last_switch", "keeps": [...], "versions": [...], "events": [...]} (docs/project-format.md, 版本, has every field)
  compare   the frame shown at --t seconds in each of two versions (decoded from the encoded films, so both carry x264's
            loss: the PSNR says how far apart the two films are there, not how far apart the pages draw), side by side
            (vA left) or, with --wipe, vA left of the line and vB right of it (at 0.5 of the width by default), each side
            at most 1920 px wide; the PSNR (dB, RGB; vB scaled to vA's size when they differ). Written to --out, default
            <project>/out/check/versions/<vA>-<vB>-t<seconds>.png
  use       make vN the current film at its path again: the film there now is kept first (moved into out/versions, never
            thrown away) and its check record goes with it, vN's file goes back with its .render.json and its own check
            record: the record at the path is vN's or none. When vN has an editable project snapshot (.ovh/snapshots/),
            its editable workspace files are restored too (saving the current workspace first so switching can always be
            undone); --project requires an intact editable snapshot, --video-only switches only the video file, and
            --expect-current / --expect-stamp guard against stale windows. Refused while bin/vh render or patch runs.
            Nothing is deleted
  audit     what changed between two versions or two films, picture and sound apart: where, against the seconds a person
            asked to change (--span), what was drawn again with the keyframes, and what could not be told; packets
            first, decoding only where they differ (tools/versions_audit.py; bin/vh versions audit -h)
  keep      what a person said must stay: a span of a film's picture, or its sound, as one version has it (.ovh/keeps.json):
            its version stays in the project, patch refuses frames in it, audit says whether B holds it (tools/keeps.py)
Earlier films are kept by moving them (no copy, no time): when a render, a patch or a mux replaces a film, the one it
replaces goes to out/versions/<id>/ with its .render.json, its .mux.json and its check record. A disk-aware default: the replaced film is kept
while the disk keeps at least twice its size and 5 GB free after it, and up to OVH_KEEP_VERSIONS (default 3) earlier
versions of each film stay in the project; one beyond that, or one the disk cannot hold, goes to the Trash (said, in
the command's output, its activity note and this record), never deleted. Nothing in out/versions is ever overwritten,
and an output there is refused. A link at the film's path is replaced, never written through. A patch in place goes in
only over the film it cut (size and time); else it is put beside it. bin/vh clean prunes the kept ones with its own
rules (a list first; --yes to the Trash; --keep-versions N keeps the newest N of each film). OVH_VERSIONS=off records
nothing and cannot replace a film held by an open keep. A video outside a project gets no record.
Exit: 0 · 1 a version that is not there or not kept, ffmpeg failed · 2 usage, no project, an unreadable record.
"""
import contextlib, hashlib, json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import ovh_filelock, procutil

import jsonerr, snapshots   # noqa: E402

RECORD = "versions.json"
KEEP_DEFAULT = 3
FLOOR = 5e9                        # bytes the disk keeps free after a kept film, at least (and twice the film's size)
VIDEO = {".mp4", ".mov", ".webm", ".mkv", ".m4v"}


class Usage(Exception):
    """A usage error: exit 2."""


def project_of(p):
    p = Path(p).resolve()
    for d in [p] + list(p.parents):
        if d.is_dir() and (d / "BRIEF.md").is_file():
            return d
    return None


def store(project):
    return Path(project) / "out" / "versions"


def place(p):
    """A path with its folders resolved but not its last part: a link stays the link (never what it points to)."""
    a = os.path.abspath(p)
    return Path(os.path.realpath(os.path.dirname(a))) / os.path.basename(a)


def rel(project, p):
    try:
        r = os.path.relpath(place(p), os.path.realpath(project))
        return Path(r).as_posix() if not r.startswith("..") else str(p)
    except ValueError:
        return str(p)


def absolute(project, r):
    return Path(r) if os.path.isabs(r) else Path(project) / r


def keep_count():
    try:
        n = int(os.environ.get("OVH_KEEP_VERSIONS", KEEP_DEFAULT))
        return n if n >= 0 else KEEP_DEFAULT
    except ValueError:
        return KEEP_DEFAULT


def free_bytes(d):
    if os.environ.get("OVH_FREE_BYTES"):   # tests (bin/vh render reads it too)
        try:
            return float(os.environ["OVH_FREE_BYTES"])
        except ValueError:
            pass
    try:
        return shutil.disk_usage(d).free
    except OSError:
        return float("inf")


def human(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.1f} MB" if n >= 1e5 else f"{n / 1e3:.0f} kB"


def identity(p):
    try:
        st = os.stat(p)
        return st.st_size, round(st.st_mtime, 6)
    except OSError:
        return None


def same(e, p):
    """Is the file at p still the bytes this version recorded (its size and modification time)?"""
    i = identity(p)
    return i is not None and i[0] == e.get("size") and abs(i[1] - (e.get("mtime") or 0)) < 0.002


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(t))


# ---- the record ----

def empty():
    return {"version": 1, "note": "bin/vh render, patch and mux: every film made in this project, one version each (bin/vh versions)",
            "next": 1, "versions": [], "events": []}


def read(project):
    """The record, or an empty one when there is none. A record that cannot be read raises ValueError."""
    f = store(project) / RECORD
    if not f.is_file():
        return empty()
    try:
        r = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"{rel(project, f)} cannot be read ({e})")
    if not isinstance(r, dict) or r.get("version") != 1 or not isinstance(r.get("versions"), list):
        raise ValueError(f"{rel(project, f)} is not a versions record (version 1)")
    r["versions"] = [e for e in r["versions"] if isinstance(e, dict) and isinstance(e.get("id"), str) and isinstance(e.get("film"), str)]
    r.setdefault("events", [])
    if not isinstance(r.get("next"), int):
        r["next"] = 1 + max([int(e["id"][1:]) for e in r["versions"] if re.fullmatch(r"v\d+", e["id"])] or [0])
    return r


def write(project, r):
    d = store(project)
    d.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".versions.", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False, indent=1) + "\n")
        os.replace(tmp, d / RECORD)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class Locked:
    """The record's read-modify-write under an flock on out/versions/.lock (render, patch, use and clean at once)."""
    def __init__(self, project):
        self.project = project

    def __enter__(self):
        d = store(self.project)
        d.mkdir(parents=True, exist_ok=True)
        self.f = open(d / ".lock", "ab")
        try:
            ovh_filelock.acquire(self.f)
        except BaseException:
            self.f.close()
            raise
        return self

    def __exit__(self, *exc):
        try:
            ovh_filelock.release(self.f)
        finally:
            self.f.close()


def load_or_reset(project, said):
    """For a writer: the record, or, when it cannot be read, a new one (the old file kept as versions.json.bad-<time>,
    said), numbered on from the store's folders, so a render never fails for it."""
    try:
        return read(project)
    except ValueError as e:
        f = store(project) / RECORD
        bad = f.with_name(f"{RECORD}.bad-{time.strftime('%Y%m%d-%H%M%S')}")
        try:
            os.replace(f, bad)
        except OSError:
            pass
        said.append(f"{e}: kept as {rel(project, bad)}; a new record starts here")
        r = empty()
        ids = [int(p.name[1:]) for p in store(project).glob("v*") if re.fullmatch(r"v\d+", p.name)]
        r["next"] = 1 + max(ids or [0])
        return r


def state(project, e):
    """current (its film's path holds it), kept (in out/versions), trashed, gone (not where the record says), or changed
    (its path holds other bytes now: replaced outside bin/vh render and patch)."""
    f = e.get("file")
    if not f:
        return e.get("state") if e.get("state") in ("trashed", "gone") else "gone"
    p = absolute(project, f)
    if not os.path.lexists(p):
        return "gone"
    if not same(e, p):
        return "changed" if f == e["film"] else "gone"
    return "current" if f == e["film"] else "kept"


def same_place(a, b):
    """Same path, including alternate spellings on a case- or normalization-insensitive disk.
    Fold only as a filter. On a sensitive disk the two files may be independent. Do not follow a final link."""
    import unicodedata
    a, b = os.fspath(a), os.fspath(b)
    if a == b:
        return True
    if unicodedata.normalize("NFD", a).casefold() != unicodedata.normalize("NFD", b).casefold():
        return False
    try:
        return os.path.samestat(os.lstat(a), os.lstat(b))
    except FileNotFoundError:
        return False


def film_name(project, r, film_rel):
    """Preserve a film's path even if an external edit changed the bytes at a different spelling of that path."""
    p = absolute(project, film_rel)
    return next((e["film"] for e in reversed(r["versions"]) if same_place(absolute(project, e["film"]), p)), film_rel)


def current_at(project, r, film_rel, *, kept=False):
    """The version at this path now, or None. A patch can also read an earlier version in the store."""
    p = absolute(project, film_rel)
    for e in reversed(r["versions"]):
        if e.get("file") and same_place(absolute(project, e["file"]), p):
            st = state(project, e)
            if st == "current" or (kept and st == "kept"):
                return e
    if kept and inside_store(project, p):   # the record may not yet reflect a move interrupted before write()
        for e in r["versions"]:
            if (e.get("file") == e["film"] and same_place(store(project) / e["id"] / Path(e["film"]).name, p)
                    and state(project, e) in ("gone", "changed") and _kept_fallback(project, e)):
                return e
    return None


def sidecar_of(p):
    return Path(str(p) + ".render.json")


def mux_of(p):
    return Path(str(p) + ".mux.json")


def load_json(p):
    try:
        j = json.loads(Path(p).read_text(encoding="utf-8"))
        return j if isinstance(j, dict) else None
    except (OSError, ValueError):
        return None


def picture_record(film):
    """How the film's picture was rendered, its page relative to the film's own folder: its .render.json, else, for a film
    bin/vh mux put sound on, the picture's record its .mux.json kept (only when that record is of this very film: its
    size). None when neither says."""
    side = load_json(sidecar_of(film))
    if side:
        return side
    m = load_json(mux_of(film))
    side, was = (m or {}).get("render"), (m or {}).get("film")
    try:
        if not isinstance(side, dict) or not isinstance(was, dict) or was.get("size") != os.stat(film).st_size:
            return None
    except OSError:
        return None
    if isinstance(side.get("page"), str) and not os.path.isabs(side["page"]) and isinstance(m.get("video"), str):
        here = os.path.dirname(os.path.abspath(film))   # the record is relative to the picture's folder
        page = os.path.normpath(os.path.join(here, os.path.dirname(m["video"]), side["page"]))
        try:
            side = dict(side, page=Path(os.path.relpath(page, here)).as_posix())
        except ValueError:   # another drive on Windows
            side = dict(side, page=page)
    return side


def picture_from(film):
    """The file picture_record reads: the film's .render.json, else its .mux.json."""
    return sidecar_of(film) if load_json(sidecar_of(film)) else mux_of(film)


def num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def from_sidecar(side):
    """What a .render.json says about the film: frames, fps, pixels, span, first frame; shots and chapters when the page gave them."""
    if not side:
        return {}
    pair = lambda x: x if isinstance(x, list) and len(x) == 2 and all(num(y) is not None for y in x) else None   # noqa: E731
    out = {"frames": num(side.get("frames")), "fps": num(side.get("fps")), "pixels": pair(side.get("pixels")), "span": pair(side.get("span")),
           # an edit list's film: the edit list it was made from, and what that resolved to (engines/EDIT.md)
           "edit": {k: v for k, v in side["edit"].items() if k in ("path", "sha256", "resolved")} if side.get("kind") == "edit" and isinstance(side.get("edit"), dict) else None}
    return {k: v for k, v in out.items() if v is not None}


def move_sidecar(src, dst):
    """Move a .render.json, its page path made relative to its new folder (bin/vh patch finds the page from it). Never
    over a file that is there; when the rewritten copy cannot be written (a full disk), the file is moved as it is."""
    if os.path.lexists(dst):
        raise OSError(f"{dst} is there already: not overwritten")
    side = load_json(src)
    if side and isinstance(side.get("page"), str) and not os.path.isabs(side["page"]):
        page = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(src)), side["page"]))
        side["page"] = Path(os.path.relpath(page, os.path.dirname(os.path.abspath(dst)))).as_posix()
        try:
            Path(dst).write_text(json.dumps(side, indent=1) + "\n", encoding="utf-8")
            os.remove(src)
            return
        except OSError:
            try:
                os.remove(dst)
            except OSError:
                pass
    os.rename(src, dst)


def mux_from(m, src, dst):
    """A .mux.json's record (m, read at src) as it reads from dst's folder: the files it names relative to that one."""
    here, there = os.path.dirname(os.path.abspath(src)), os.path.dirname(os.path.abspath(dst))
    m = dict(m)

    def moved(p):
        if not isinstance(p, str) or os.path.isabs(p):
            return p
        return Path(os.path.relpath(os.path.normpath(os.path.join(here, p)), there)).as_posix()
    for k in ("video", "audio"):
        if k in m:
            m[k] = moved(m[k])
    if isinstance(m.get("subtitles"), list):
        m["subtitles"] = [moved(x) for x in m["subtitles"]]
    return m


def sound_record(film):
    """The .mux.json of the film at this path, when it is of this very film (its size); else None."""
    m = load_json(mux_of(film))
    try:
        return m if m and isinstance(m.get("film"), dict) and m["film"].get("size") == os.stat(film).st_size else None
    except OSError:
        return None


def drawn_at(project, film):
    """When the picture at this path was last drawn whole (epoch seconds): its version's render, back through the patches
    and mixes made of it; else the file's own time, when it is a render as it came. None when nothing says."""
    r = read(project) if project else {"versions": []}
    e, by = current_at(project, r, rel(project, film), kept=True) if project else None, {x["id"]: x for x in r["versions"]}
    if e:
        for _ in by:
            if e is None or e.get("made_by") == "render":
                break
            e = by.get(e.get("from"))
        return num(e.get("t")) if e and e.get("made_by") == "render" else None
    side = load_json(sidecar_of(film))
    return os.stat(film).st_mtime if side and not side.get("patches") else None


def move_mux(src, dst):
    """Move a .mux.json, the files it names made relative to its new folder. A record that cannot be read moves as it is."""
    m = load_json(src)
    if m is None:
        os.replace(src, dst)
        return
    m = mux_from(m, src, dst)
    try:
        Path(dst).write_text(json.dumps(m, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        os.remove(src)
    except OSError:
        os.replace(src, dst)


def check_fits(j, video):
    """Is the check record j (parsed) of the bytes at video? By the size and mtime_ns the record kept of the film, so a film
    put back with an old modification time (cp -p, rsync -a, use) is not taken for the one checked; a record from before
    those were kept: made after the file was (1 s of slack)."""
    from checkrec import film_changed
    try:
        st = os.stat(video)
    except OSError:
        return False
    changed = film_changed(j, st)
    if changed is None:
        changed = not (isinstance(num(j.get("t")), (int, float)) and j["t"] >= st.st_mtime - 1)
    return not changed


def check_record(project, video):
    """The path of bin/vh check's record of this video (out/check/<name>.check.json) when there is one that is this file's
    (check_fits), else None."""
    from checkrec import record_path
    p = record_path(place(video), Path(project).resolve())
    j = load_json(p)
    return p if j and not os.path.islink(video) and check_fits(j, video) else None


def check_summary(p):
    j = load_json(p) if p else None
    if not j:
        return None
    counts = j.get("counts") if isinstance(j.get("counts"), dict) else {}
    return {"verdict": j.get("verdict") if isinstance(j.get("verdict"), str) else None, "at": j.get("at") if isinstance(j.get("at"), str) else None,
            "counts": {k: v for k, v in counts.items() if num(v) is not None}}


def new_entry(project, r, film_rel, made_by, **kw):
    n = r["next"]
    r["next"] = n + 1
    now = time.time()
    e = {"id": f"v{n}", "n": n, "t": round(now, 3), "at": iso(now), "film": film_rel, "file": film_rel, "sidecar": None,
         "made_by": made_by, "from": None, "note": None, "changed": None, "check": None, "state": "current"}
    e.update(kw)
    return e


def describe_file(project, e):
    """size, mtime and what the sidecar beside the file says, into the entry."""
    p = absolute(project, e["file"])
    i = identity(p)
    if i:
        e["size"], e["mtime"] = i
    s = sidecar_of(p)
    e["sidecar"] = rel(project, s) if s.is_file() else None
    e.update(from_sidecar(picture_record(p)))


def adopt(project, r, film_rel, said):
    """A film already at the path with no version of its own: recorded as found, so it is kept like any."""
    film_rel = film_name(project, r, film_rel)
    for e in r["versions"]:   # an entry that says it is here, but the bytes here are others: those bytes are gone
        if e.get("file") == film_rel and state(project, e) == "changed":
            e["state"], e["file"], e["gone"] = "gone", None, {"at": iso(time.time()), "why": "replaced outside bin/vh render, patch and mux"}
    e = new_entry(project, r, film_rel, "found", snapshot=None)
    describe_file(project, e)
    r["versions"].append(e)
    said.append(f"{film_rel} was not made by bin/vh render, patch or mux (or before versions were recorded): recorded as {e['id']} (found)")
    return e


def trash(project, e, why, said):
    """The version's file (its folder in out/versions, or the film at its path) to the Trash, as bin/vh clean moves a video."""
    import clean
    p = absolute(project, e["file"])
    d = store(project) / e["id"]
    left = None
    try:
        if p.parent == d:   # a kept version: its whole folder, named for the project and the version in the Trash
            named = d.with_name(f"{Path(project).name} {e['id']}")
            if os.path.lexists(named):
                raise OSError(f"{named.name} is there already")
            os.rename(d, named)
            try:
                clean.to_trash(named)
            except OSError:
                os.rename(named, d)
                raise
        else:
            clean.to_trash(p)   # the film first: the record follows the film's bytes
            try:
                for f in (sidecar_of(p), mux_of(p)):
                    if os.path.lexists(f):
                        clean.to_trash(f)
            except OSError as x:
                left = f"{f.name} stays at {rel(project, f)} ({x})"
    except OSError as x:
        said.append(f"  {e['id']} could not go to the Trash ({x}): kept in {rel(project, p.parent if p.parent == d else p)}")
        if p.parent != d and os.path.lexists(p):   # still at the film's path: keep it in the store after all, the new film takes the path
            keep(project, e, said, quiet=True)
        return False
    e.update(state="trashed", file=None, sidecar=None, gone={"at": iso(time.time()), "why": why})
    said.append(f"  {e['id']} to the Trash: {why}" + (f"; {left}" if left else ""))
    return True


def keep(project, e, said, quiet=False, move_check=False):
    """Move the version's film (and its .render.json, .mux.json and check record) from its path into out/versions/<id>/. Nothing
    there is overwritten. The record follows the film the moment it moves; a sidecar or a check record that cannot follow
    (a full disk) is said. move_check (bin/vh versions use): the check record at the film's path goes with it (moved, not
    copied), so the film put there next is not taken for checked; one made before this film was is moved aside too."""
    p = absolute(project, e["file"])
    d = store(project) / e["id"]
    q = d / p.name
    if os.path.lexists(q) or os.path.lexists(sidecar_of(q)):
        raise OSError(f"{rel(project, q)} is there already: an earlier film in out/versions is never overwritten")
    from checkrec import record_path
    rec = record_path(place(p), Path(project).resolve())
    chk = check_record(project, p)
    d.mkdir(parents=True, exist_ok=True)
    os.rename(p, q)
    e.update(file=rel(project, q), sidecar=None, state="kept")
    try:
        if sidecar_of(p).is_file():
            move_sidecar(sidecar_of(p), sidecar_of(q))
    except OSError as x:
        said.append(f"  {e['id']}: its .render.json stays at {rel(project, sidecar_of(p))} ({x})")
    e["sidecar"] = rel(project, sidecar_of(q)) if sidecar_of(q).is_file() else None
    try:
        if mux_of(p).is_file():
            move_mux(mux_of(p), mux_of(q))
    except OSError as x:
        said.append(f"  {e['id']}: its .mux.json stays at {rel(project, mux_of(p))} ({x})")
    try:
        if chk and move_check:
            os.rename(chk, d / chk.name)
        elif chk:
            shutil.copy2(chk, d / chk.name)
        elif move_check and os.path.lexists(rec):   # someone else's, older than this film: not the next film's either
            os.rename(rec, d / f"earlier.{rec.name}")
        if chk:
            e["check"] = rel(project, d / chk.name)
    except OSError as x:
        said.append(f"  {e['id']}: its check record could not follow it ({x})")
        if move_check and os.path.lexists(rec):
            raise OSError(f"the check record {rel(project, rec)} could not be moved aside ({x}): it would pass for the film put there next")
    if not quiet:
        said.append(f"  {e['id']} kept: {e['file']} ({human(e.get('size') or 0)}; bin/vh versions use brings it back)")


def make_room(project, r, e, said):
    """The film replaced: kept while the disk can hold it, else to the Trash (never deleted)."""
    n, size = keep_count(), e.get("size") or 0
    free = free_bytes(store(project))
    floor = max(FLOOR, 2 * size)
    why = "OVH_KEEP_VERSIONS is 0: no earlier version stays in the project" if n == 0 else \
        f"not kept: {human(free)} free on that disk, under {human(floor)} (twice its size, at least 5 GB)" if free < floor else None
    hold = held(project, said, r) if why else {}
    if why and (hold is None or e.get("id") in hold):   # what a person said to keep stays, whatever the count and the disk
        keep(project, e, said)
        if hold is not None:
            said.append(f"  {e['id']} stays in the project although {why.split(': ')[0] if n == 0 else 'the disk is low'}: "
                        f"{', '.join(hold[e['id']])} keep{'s' if len(hold[e['id']]) == 1 else ''} it (bin/vh versions keep list)")
        return
    if why is None:
        keep(project, e, said)
        return
    try:   # into its own folder first, so the Trash shows "<project> vN" with its .render.json, not a bare film.mp4
        keep(project, e, said, quiet=True)
    except OSError:
        pass   # still at its path (keep moves the film first and the record follows it): trash takes it from there
    trash(project, e, why, said)


def work(r, vids, held=()):
    """The ids of every version of the film these versions are cuts of: tied by from, either way, and by a path they share
    (a render over the film, a patch saved as another file, a film put back are all cuts of it; a film rendered at a path
    of its own, from nothing, is another). Validate the parents of held cuts too: a missing link can hide an ancestor
    of a later keep. ValueError on a broken chain. → set of ids (empty when none of vids is in the record)."""
    by, children, films = {}, {}, {}
    for e in r.get("versions") or []:
        by.setdefault(e["id"], []).append(e)
        films.setdefault(e["film"], []).append(e["id"])
        if isinstance(e.get("from"), str):
            children.setdefault(e["from"], []).append(e["id"])

    def entry(i):
        if len(by[i]) != 1:
            raise ValueError(f"versions.json: more than one entry for {i}")
        e = by[i][0]
        parent = e.get("from")
        if parent is not None and (not isinstance(parent, str) or parent not in by):
            raise ValueError(f"versions.json: {i} refers to a missing or invalid version ({parent})")
        return e

    # Follow only this film's component. Older records may omit from. A trashed cut still joins its neighbours.
    seen, todo = set(), [v for v in vids if v in by]
    while todo:
        i = todo.pop()
        if i in seen:
            continue
        seen.add(i)
        e = entry(i)
        if e.get("from") is not None:
            todo.append(e["from"])
        todo.extend(children.get(i, []))
        todo.extend(films.pop(e["film"], []))
    # The directed parent links cannot loop even when two cuts share the same film path.
    checked = set()
    for i in seen | {h for h in held if h in by}:
        path = set()
        while i is not None and i not in checked:
            if i in path:
                raise ValueError(f"versions.json: circular version history at {i}")
            path.add(i)
            i = entry(i).get("from")
        checked.update(path)
    return seen


def held(project, said=None, record=None):
    """{version id: [keep ids]}: the versions an open keep holds (tools/keeps.py). None when the keeps record cannot be read:
    then no version may go, and said hears why."""
    import keeps
    try:
        return keeps.pinned(project, record)
    except ValueError as e:
        if said is not None:
            said.append(f"  {e}: no earlier version goes to the Trash until it can")
        return None


def prune(project, r, film_rel, said, protect=()):
    """Kept versions of this film beyond OVH_KEEP_VERSIONS, oldest first, to the Trash; never one an open keep holds."""
    n = keep_count()
    hold = held(project, said, r)
    if hold is None:
        return
    kept = [e for e in r["versions"] if e["film"] == film_rel and e["id"] not in protect and e["id"] not in hold and state(project, e) == "kept"]
    for e in kept[:max(0, len(kept) - n)]:
        trash(project, e, f"more than {n} earlier version{'s' if n != 1 else ''} of {film_rel} (OVH_KEEP_VERSIONS)", said)


class Refused(Exception):
    """The new film does not go in at the path (render and patch put it beside, and say why)."""


def inside_store(project, p):
    if project is None:
        return False
    versions = store(project).resolve()
    return any(same_place(d, versions) for d in place(p).parents)


def matches(p, expect):
    """Is the file at p the one expect ({size, mtime}) describes? (patch: the film it cut from; through a link, the file
    it points to, as the patch read it)"""
    i = identity(p)
    return i is not None and i[0] == expect.get("size") and abs(i[1] - float(expect.get("mtime") or 0)) < 0.002


def patch_source(project, r, source, expect, said, pins):
    """Name the version read by a save-as patch. Other films can share both size and timestamp."""
    p = Path(source).resolve()
    owner = project_of(p.parent)
    if not owner or not same_place(owner, project):
        return None
    srel = rel(project, p)
    if not expect or matches(p, expect):
        src = current_at(project, r, srel, kept=True)
        if src or not p.is_file() or inside_store(project, p):
            return src
        return adopt(project, r, srel, said)
    # The source moved while the patch ran. A unique entry at that path, including one since trashed,
    # still names its lineage. A version restored with "versions use" may have left its store path.
    stored = inside_store(project, p)
    origins = [e for e in r["versions"] if same_place(absolute(project, e["film"]), p)
               or (stored and same_place(store(project) / e["id"] / Path(e["film"]).name, p))]
    candidates = [e for e in origins if e.get("size") == expect.get("size")
                  and abs((e.get("mtime") or 0) - float(expect.get("mtime") or 0)) < 0.002]
    if len(candidates) == 1:
        return candidates[0]
    why = f"{srel} changed while the patch ran, and the version it read cannot be identified"
    if pins and origins:
        try:
            if set(pins) & work(r, [e["id"] for e in origins], held=pins):
                raise Refused(f"{why}: cannot carry its open keeps to a new cut")
        except ValueError as e:
            raise Refused(f"{why}: {e}") from e
    said.append(f"  {why}")
    return None


def _kept_fallback(project, e):
    """If a commit died between moving an earlier film into out/versions/<id>/ and writing versions.json, locate it."""
    if not e.get("id") or not e.get("film") or e.get("file") != e.get("film"):
        return None
    q = store(project) / e["id"] / Path(e["film"]).name
    return q if os.path.lexists(q) and same(e, q) else None


def reconcile(project, r):
    """The next id past every folder in out/versions too: an id is never given twice, even after a run that stopped
    between moving a film there and writing the record. Also heals entries already moved into out/versions/<id>/."""
    ids = [int(p.name[1:]) for p in store(project).glob("v*") if re.fullmatch(r"v\d+", p.name)] if store(project).is_dir() else []
    r["next"] = max(r["next"], 1 + max(ids or [0]), 1 + max([e.get("n") or 0 for e in r["versions"]] or [0]))
    for e in r["versions"]:
        if e.get("file") == e.get("film"):
            cur = absolute(project, e["file"])
            if not os.path.lexists(cur) or not same(e, cur):
                q = _kept_fallback(project, e)
                if q is not None:
                    e["file"] = rel(project, q)
                    e["state"] = "kept"
                    qs = sidecar_of(q)
                    e["sidecar"] = rel(project, qs) if qs.is_file() else None


def commit(job, moved=None):
    """Put a new film in place (render, patch and mux call this): the film at the path kept or sent to the Trash first,
    then the new one moved in with its .render.json (mux: its .mux.json, new_mux), and its version added. job: film, new,
    new_sidecar, new_mux, made_by, source (patch: the film it was made from; mux: its picture), expect (patch, mux: {size,
    mtime} of the film it read; for patch --in-place the film at the path must still be it, else it names the version it
    came from), changed, note, problems. A link at the path is replaced, never written through: what it points to is left
    as it was. → {"id", "from", "lines", "replaced": {"id", "file"} or None}; Refused when the film at the path is not the
    one the patch cut, or the path is a kept version's.
    moved: a dict; moved["away"] is set once the film that was at the path has left it (kept or in the Trash)."""
    film, new = place(job["film"]), Path(job["new"])
    side = Path(job["new_sidecar"]) if job.get("new_sidecar") else None
    mux = Path(job["new_mux"]) if job.get("new_mux") else None
    project = project_of(film.parent)
    said, out = [], {"id": None, "from": None, "lines": [], "replaced": None}
    moved = moved if moved is not None else {}
    off = os.environ.get("OVH_VERSIONS", "").lower() in ("off", "0", "no", "false")
    link = os.path.islink(film)
    linked = f"{rel(project, film) if project else film} was a link to {os.readlink(film)}: the link is replaced by the new film, what it points to is left as it was" if link else None
    if inside_store(project, film):
        raise Refused(f"{rel(project, film)} is inside out/versions, where the earlier versions are kept")
    if job.get("made_by") == "patch" and job.get("expect") and not job.get("source") and not matches(film, job["expect"]):
        raise Refused(f"the film at {rel(project, film) if project else film} is not the one the patch cut from (it changed while the patch "
                      "ran: another render, patch or bin/vh versions use)")
    # Check before adopt() or load_or_reset() can reassign an id whose original
    # is still protected. The caller leaves a refused render beside the original.
    import keeps
    with Locked(project) if project and (not off or store(project).is_dir()) else contextlib.nullcontext():
        try:
            pins = keeps.pinned(project, film=rel(project, film)) if project else {}   # another film's lost keep does not stop this one
        except ValueError as e:
            raise Refused(str(e)) from e
        if off or project is None:
            if pins:
                current = current_at(project, read(project), rel(project, film))
                if current and current["id"] in pins:
                    raise Refused(f"an open keep holds {current['id']}; enable versioning to preserve it before replacing the film")
            os.replace(new, film)   # a link: the link itself
            if side:
                os.replace(side, sidecar_of(film))
            if mux:
                os.replace(mux, mux_of(film))
                sidecar_of(film).unlink(missing_ok=True)   # of the film that was here: it would pass for this one's
            out["lines"] = [linked] if linked else []
            return out
        r = load_or_reset(project, said)
        reconcile(project, r)
        film_rel = rel(project, film)
        if job.get("made_by") == "patch" and job.get("expect") and not job.get("source") and not matches(film, job["expect"]):
            raise Refused(f"the film at {film_rel} is not the one the patch cut from (it changed while the patch ran: another render, patch or bin/vh versions use)")
        if job.get("made_by") == "mux":   # its picture's version, when that is one of the record's; nothing is adopted for it
            picture = Path(job["source"]).resolve()
            src = current_at(project, r, rel(project, picture), kept=True) if matches(picture, job["expect"]) else None
        else:
            src = patch_source(project, r, job["source"], job.get("expect"), said, pins) if job.get("source") else None
        prev = sound = None
        if job.get("made_by") == "patch":   # a patch keeps the sound of the film it was made of: the new one says which mix that is
            of = place(job["source"]) if job.get("source") else film
            sound = sound_record(of)
            sound = mux_from(sound, of, film) if sound else None
        if link:
            said.append(linked)
        elif os.path.lexists(film):
            prev = current_at(project, r, film_rel) or adopt(project, r, film_rel, said)
            film_rel = prev["film"]   # keep the recorded spelling, including after the original goes into the store
            film = absolute(project, film_rel)
            make_room(project, r, prev, said)
            if os.path.lexists(film):   # neither kept nor trashed (both failed): stop, the film as it was
                write(project, r)
                raise OSError(f"the film at {film_rel} could not be kept or moved to the Trash")
            moved["away"] = True
            write(project, r)   # persist prev's new location before moving the new film into place
        for left in (sidecar_of(film), mux_of(film)):   # left by a film no longer here: it would pass for this one's
            if os.path.lexists(left):
                store(project).mkdir(parents=True, exist_ok=True)
                os.replace(left, store(project) / f"{left.name}.before-v{r['next']}")
        os.replace(new, film)
        if side:
            os.replace(side, sidecar_of(film))
        if mux:
            os.replace(mux, mux_of(film))
        elif sound:
            sound["film"] = dict(sound["film"], size=os.stat(film).st_size)
            mux_of(film).write_text(json.dumps(sound, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        e = new_entry(project, r, film_rel, job.get("made_by") or "render", note=job.get("note") or None, changed=job.get("changed"))
        e["from"] = (src or prev or {}).get("id")
        if job.get("made_by") == "mux":
            e["changed"] = dict(job.get("changed") or {}, sound=True, picture="same" if src else "unknown")
        if job.get("problems"):
            e["problems"] = job["problems"]
        describe_file(project, e)
        try:
            snap = snapshots.capture(project, note=f"{e['id']} ({film_rel})")
            e["snapshot"] = snap["id"]
            if snap.get("skipped"):
                e["snapshot_skipped"] = snap["skipped"]
        except OSError as x:
            e["snapshot"] = None
            said.append(f"  {e['id']}: editable project snapshot skipped ({x})")
        r["versions"].append(e)
        prune(project, r, film_rel, said, protect=(e["id"],))
        write(project, r)
    head = f"version {e['id']}: {film_rel}" + (f" (from {e['from']})" if e["from"] else "")
    out.update(id=e["id"], **{"from": e["from"]}, lines=[head] + said,
               replaced={"id": prev["id"], "file": prev.get("file")} if prev else None)
    return out


# ---- what proxy and thumbs ask: the frames changed since a version ----

def drawn_since(project, film_rel, since_id):
    """The film frames drawn again between version since_id and the current one at this path, when every step between them
    is a patch in place ([[A, B], …], frames, both in); None when a step redrew the whole film, or the chain is broken."""
    try:
        r = read(project)
    except ValueError:
        return None
    by = {e["id"]: e for e in r["versions"]}
    cur = current_at(project, r, film_rel)
    if cur is None:
        return None
    spans, e = [], cur
    while e and e["id"] != since_id:
        ch = e.get("changed") or {}
        if e.get("made_by") != "patch" or ch.get("whole") or not isinstance(ch.get("drawn"), list) or e.get("film") != film_rel:
            return None
        spans += [s for s in ch["drawn"] if isinstance(s, list) and len(s) == 2]
        e = by.get(e.get("from"))
    return spans if e else None


# ---- the reader ----

def entry_view(project, e):
    from checkrec import film_changed
    st = state(project, e)
    out = {k: e.get(k) for k in ("id", "n", "t", "at", "film", "file", "sidecar", "made_by", "from", "note", "changed", "size",
                                 "frames", "fps", "pixels", "span", "edit", "problems", "gone")}
    out["state"] = st
    if st in ("gone", "changed"):
        q = _kept_fallback(project, e)
        if q is not None:
            st = out["state"] = "kept"
            out["file"] = rel(project, q)
            qs = sidecar_of(q)
            out["sidecar"] = rel(project, qs) if qs.is_file() else None
    if st not in ("current", "kept"):
        out["file"] = out["sidecar"] = None
    chk = None
    if st == "current":
        chk = check_record(project, absolute(project, out["file"]))
    elif st == "kept" and e.get("check") and absolute(project, e["check"]).is_file():
        chk = absolute(project, e["check"])
        j = load_json(chk)
        try:
            if j and film_changed(j, os.stat(absolute(project, out["file"]))):   # a record that kept the film's size and mtime_ns, and they differ
                chk = None
        except OSError:
            chk = None
    out["check"] = dict(check_summary(chk), record=rel(project, chk)) if chk and check_summary(chk) else None
    snap_id = e.get("snapshot") if isinstance(e.get("snapshot"), str) else None
    ed_ok, ed_why = snapshots.is_editable(project, snap_id)
    out["snapshot"] = snap_id
    out["editable"] = ed_ok
    out["editable_why"] = None if ed_ok else ed_why
    if e.get("snapshot_skipped"):
        out["snapshot_skipped"] = e["snapshot_skipped"]
    return out


def listing_stamp(project, r):
    """Deterministic concurrency token for out/versions/versions.json and current version states."""
    events = r.get("events") or []
    payload = {
        "next": r.get("next"),
        "versions": [
            [e.get("id"), e.get("film"), e.get("file"), e.get("snapshot"), state(project, e)]
            for e in r.get("versions") or []
        ],
        "events": len(events),
        "last": events[-1] if events else None,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()[:16]


def open_keeps_summary(project):
    """Open keeps from .ovh/keeps.json as compact summaries for clients, or None when the record cannot be read."""
    import keeps
    try:
        ks = keeps.open_keeps(project)
    except (ValueError, OSError):
        return None
    return [{k: x.get(k) for k in ("id", "film", "track", "seconds", "version", "lasts", "said")} for x in ks]


def listing(project):
    r = read(project)
    reconcile(project, r)
    vs = [entry_view(project, e) for e in r["versions"]]
    hold = held(project, record=r) or {}
    for v in vs:
        if v["id"] in hold:
            v["held_by"] = hold[v["id"]]
    cur = {v["film"]: v["id"] for v in vs if v["state"] == "current"}
    kept = sum(v.get("size") or 0 for v in vs if v["state"] == "kept")
    events = r.get("events") or []
    last_use = next((ev for ev in reversed(events) if isinstance(ev, dict) and ev.get("event") == "use"), None)
    return {"version": 1, "project": str(project), "record": rel(project, store(project) / RECORD), "keep": keep_count(),
            "current": cur, "kept_bytes": kept, "stamp": listing_stamp(project, r), "last_switch": last_use,
            "keeps": open_keeps_summary(project), "versions": vs, "events": events}


def changed_words(v):
    ch = v.get("changed") or {}
    if v.get("made_by") == "found":
        return "found at its path"
    if v.get("made_by") == "mux":
        return "sound put on" + (f": {ch['audio']}" if ch.get("audio") else "")
    if ch.get("whole") or not ch:
        return "the whole film"
    fr = ", ".join(f"{a}–{b}" for a, b in ch.get("frames") or [])
    secs = ", ".join(f"{a:.2f}–{b:.2f}" for a, b in ch.get("seconds") or [])
    shots = ch.get("shots") or []
    return f"frames {fr} ({secs} s)" + (f" · {', '.join(shots[:6])}{' …' if len(shots) > 6 else ''}" if shots else "")


def show(L):
    vs = L["versions"]
    print(f"versions · {Path(L['project']).name} · {len(vs)} version{'s' if len(vs) != 1 else ''} ({L['record']})")
    if not vs:
        print("  none yet: bin/vh render, patch and mux add one each")
        return
    w = max(len(v["film"]) for v in vs)
    for v in vs:
        where = {"current": "current", "kept": f"kept {v['file']}", "trashed": "in the Trash", "gone": "gone", "changed": "its path holds other bytes now"}[v["state"]]
        bits = [changed_words(v)]
        if v.get("pixels"):
            bits.append(f"{v.get('frames') or '?'} frames {v['pixels'][0]}x{v['pixels'][1]}")
        bits.append(where)
        if v.get("check") and v["check"].get("verdict"):
            bits.append(f"check {v['check']['verdict']}")
        if v.get("note"):
            bits.append(json.dumps(v["note"], ensure_ascii=False))
        print(f"  {v['id']:>4}  {(v.get('at') or '')[5:16].replace('T', ' ')}  {v['made_by']:<6} {v['film']:<{w}}  {('← ' + v['from']) if v.get('from') else '':<6} {' · '.join(bits)}")
    kept = [v for v in vs if v["state"] == "kept"]
    if kept:
        print(f"  kept earlier films: {len(kept)}, {human(L['kept_bytes'])} (up to {L['keep']} a film: OVH_KEEP_VERSIONS; bin/vh clean prunes them)")


# ---- compare ----

def ffprobe_fps(f):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate,width,height", "-of", "json", str(f)],
                       capture_output=True, text=True)
    s = (json.loads(r.stdout or "{}").get("streams") or [{}])[0]
    a, _, b = str(s.get("r_frame_rate", "0/1")).partition("/")
    try:
        fps = float(a) / float(b or 1)
    except (ValueError, ZeroDivisionError):
        fps = 0
    return fps, s.get("width"), s.get("height")


def grab(f, t, fps, out):
    """The frame shown at t (frame floor(t·fps)) as a PNG; → its frame number."""
    from timegrid import frame_at   # seconds to frames, the one way
    k = frame_at(t, fps)
    ss = max(0.0, (k - 0.5) / fps) if k > 0 else 0
    r = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-ss", f"{ss:.6f}", "-i", str(f), "-frames:v", "1", "-f", "image2", str(out)],
                       capture_output=True, text=True)
    if r.returncode or not Path(out).is_file():
        raise RuntimeError(f"ffmpeg could not take the frame at {t} s from {f}: {(r.stderr or '').strip()[:300]}")
    return k


def secs(v):
    m = re.fullmatch(r"\s*(?:(\d+):)?(\d+):(\d+(?:\.\d+)?)\s*", str(v))
    try:
        x = (int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) if m else float(v)
    except (TypeError, ValueError):
        raise Usage(f"--t {v}: seconds, such as 12.4 or 0:12.4")
    if not (x >= 0):
        raise Usage(f"--t {v}: seconds, such as 12.4 or 0:12.4")
    return x


def compare(project, a_id, b_id, t, wipe=None, out=None):
    L = listing(project)
    by = {v["id"]: v for v in L["versions"]}
    for i in (a_id, b_id):
        if i not in by:
            raise LookupError(f"no version {i} (the record has {', '.join(by) or 'none'})")
        if by[i]["state"] not in ("current", "kept"):
            raise LookupError(f"{i} is {by[i]['state']}: its film is not in the project to compare")
    A, B = by[a_id], by[b_id]
    fa, fb = absolute(project, A["file"]), absolute(project, B["file"])
    (pa, wa, ha), (pb, _, _) = ffprobe_fps(fa), ffprobe_fps(fb)
    if not (pa > 0 and pb > 0 and wa and ha):
        raise RuntimeError("ffprobe cannot read the frame rate and size of both films")
    out = Path(out) if out else Path(project) / "out" / "check" / "versions" / f"{a_id}-{b_id}-t{t:.3f}{'-wipe' if wipe is not None else ''}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="vh-versions-") as tmp:
        ia, ib = Path(tmp) / "a.png", Path(tmp) / "b.png"
        ka, kb = grab(fa, t, pa, ia), grab(fb, t, pb, ib)
        sb = f"[1:v]scale={wa}:{ha}:flags=bicubic,format=rgb24[b]"
        r = subprocess.run(["ffmpeg", "-v", "info", "-nostdin", "-i", str(ia), "-i", str(ib), "-lavfi", f"{sb};[0:v]format=rgb24[a];[a][b]psnr", "-f", "null", "-"],
                           capture_output=True, text=True)
        m = re.findall(r"average:(inf|[\d.]+)", r.stderr or "")
        psnr = None if not m else ("inf" if m[-1] == "inf" else round(float(m[-1]), 2))
        sc = "null" if wa <= 1920 else "scale=1920:-2:flags=bicubic"   # each side at most 1920 px wide
        if wipe is None:
            g = f"{sb};[b]{sc}[b2];[0:v]format=rgb24,{sc},pad=iw+8:ih:0:0:color=0x202020[a];[a][b2]hstack=inputs=2"
        else:
            x = max(0.0, min(1.0, wipe))
            cut = max(1, min(wa - 1, round(wa * x)))
            g = (f"{sb};[b]crop={wa - cut}:{ha}:{cut}:0[r];[0:v]format=rgb24[a];[a][r]overlay={cut}:0,"
                 f"drawbox=x={max(0, cut - 1)}:y=0:w=2:h={ha}:color=white@0.9:t=fill,{sc}")
        r2 = subprocess.run(["ffmpeg", "-v", "error", "-nostdin", "-y", "-i", str(ia), "-i", str(ib), "-filter_complex", g, "-frames:v", "1", str(out)],
                            capture_output=True, text=True)
        if r2.returncode or not out.is_file():
            raise RuntimeError(f"ffmpeg could not make the picture: {(r2.stderr or '').strip()[:300]}")
    res = {"version": 1, "project": str(project), "t": t, "a": {"id": a_id, "file": A["file"], "frame": ka, "fps": pa},
           "b": {"id": b_id, "file": B["file"], "frame": kb, "fps": pb}, "psnr": psnr, "layout": "wipe" if wipe is not None else "side by side",
           "wipe": wipe, "image": rel(project, out), "from": "the encoded films"}
    ea, eb = load_json(absolute(project, A["sidecar"])) if A.get("sidecar") else None, load_json(absolute(project, B["sidecar"])) if B.get("sidecar") else None
    if all(isinstance(x, dict) and x.get("kind") == "edit" and isinstance(x.get("entries"), list) for x in (ea, eb)):
        res["entries"] = entry_changes(ea, eb)
    return res


def entry_changes(a, b):
    """Two edit-list films' sidecars, entry by entry: what moved (a row moved by the same amount is one line), what got
    longer or shorter, which took another source, which came and went (bin/vh versions compare)."""
    fps = b.get("fps") or a.get("fps") or 30
    old = {e.get("id"): e for e in a["entries"] if isinstance(e, dict)}
    out, moved = [], []
    for i, e in enumerate(x for x in b["entries"] if isinstance(x, dict)):
        p = old.get(e.get("id"))
        if not p or not isinstance(p.get("frames"), list) or not isinstance(e.get("frames"), list):
            continue
        d = e["frames"][0] - p["frames"][0]
        if d:
            if moved and moved[-1][2] == d and moved[-1][3] == i - 1:
                moved[-1][1], moved[-1][3] = e["id"], i
            else:
                moved.append([e["id"], e["id"], d, i])
    out += [f"{x if x == y else f'{x}–{y}'} moved {'+' if d > 0 else '−'}{abs(d) / fps:.3f} s" for x, y, d, _ in moved]
    src = lambda doc, e: next((json.dumps({k: r.get(k) for k in ("draw", "path", "sha256", "color", "clock")}, sort_keys=True)   # noqa: E731
                                for r in doc.get("runs") or [] if r.get("entry") == e.get("id")), None)
    for e in (x for x in b["entries"] if isinstance(x, dict)):
        p = old.get(e.get("id"))
        if p is None:
            out.append(f"{e.get('id')} is new"); continue
        if isinstance(p.get("frames"), list) and isinstance(e.get("frames"), list):
            dl = (e["frames"][1] - e["frames"][0]) - (p["frames"][1] - p["frames"][0])
            if dl:
                out.append(f"{e['id']} is {'longer' if dl > 0 else 'shorter'} by {abs(dl) / fps:.3f} s")
        if (p.get("src"), src(a, p)) != (e.get("src"), src(b, e)):
            out.append(f"{e['id']} took another source ({p.get('src') or 'a slate'} → {e.get('src') or 'a slate'})" if p.get("src") != e.get("src")
                       else f"{e['id']}'s source {e.get('src')} changed")
    out += [f"{i} is gone" for i in old if i not in {e.get("id") for e in b["entries"] if isinstance(e, dict)}]
    return out


# ---- use ----

def writer_at(film):
    """bin/vh render (<film>.lock) or an in-place bin/vh patch (<film>.patch.lock) writing this film now: (what, pid) or None."""
    for suffix, what in ((".lock", "bin/vh render"), (".patch.lock", "bin/vh patch")):
        try:
            pid = int(Path(str(film) + suffix).read_text(encoding="utf-8").strip() or 0)
        except (OSError, ValueError):
            continue
        if procutil.alive(pid):
            return what, pid
    return None


@contextlib.contextmanager
def _shield_signals():
    """Defer termination signals during the short atomic commit/use critical section."""
    import signal, threading
    if threading.current_thread() is not threading.main_thread():
        yield
        return
    saved = []
    for sname in ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"):
        sig = getattr(signal, sname, None)
        if sig is not None:
            try:
                saved.append((sig, signal.getsignal(sig)))
                signal.signal(sig, signal.SIG_IGN)
            except (OSError, ValueError):
                pass
    try:
        yield
    finally:
        for sig, prev in saved:
            try:
                signal.signal(sig, prev)
            except (OSError, ValueError):
                pass


def use(project, vid, *, mode="auto", expect_current=None, expect_stamp=None, workspace_snapshot=None):
    import clean, keeps
    said = []
    from checkrec import record_path
    with _shield_signals(), Locked(project):
        r = read(project)
        reconcile(project, r)
        asked = next((x["film"] for x in r["versions"] if x["id"] == vid), None)
        keeps.pinned(project, r, film=asked)   # another film's lost keep does not stop this one
        cur_stamp = listing_stamp(project, r)
        if expect_stamp is not None and expect_stamp != cur_stamp:
            raise Refused(f"stale state: versions changed since stamp {expect_stamp} (now {cur_stamp})")
        e = next((x for x in r["versions"] if x["id"] == vid), None)
        if e is None:
            raise LookupError(f"no version {vid} (the record has {', '.join(x['id'] for x in r['versions']) or 'none'})")
        if expect_current is not None:
            cur_entry = current_at(project, r, e["film"])
            cur_id = cur_entry["id"] if cur_entry else None
            want = None if expect_current in ("", "none") else expect_current
            if cur_id != want:
                raise Refused(f"stale state: current version at {e['film']} is {cur_id or 'none'}, not {want or 'none'}")
        st = state(project, e)
        if st not in ("current", "kept"):
            raise LookupError(f"{vid} is {st}: its film is not in the project to bring back")
        target_snap = workspace_snapshot if workspace_snapshot is not None else e.get("snapshot")
        if mode == "video":
            will_restore_project = False
        elif mode == "project":
            if not target_snap:
                raise Refused(f"not editable: {vid} has no recorded editable project snapshot; pass --video-only to switch only the video")
            will_restore_project = True
        else:
            will_restore_project = bool(target_snap)
            if not will_restore_project:
                said.append(f"  video only: no editable project snapshot was recorded for {vid}")
        film = place(absolute(project, e["film"]))
        busy = writer_at(film)
        if busy:
            raise Refused(f"{busy[0]} (pid {busy[1]}) is writing {e['film']}: wait for it, then use {vid}")
        if will_restore_project:
            live = clean.live_locks(Path(project).resolve())
            if live:
                lp, lpid = live[0]
                raise Refused(f"{lp} (pid {lpid}) is running in this project: wait for it before restoring project files")
        version_editable = snapshots.is_editable(project, e.get("snapshot"))[0]
        if st == "current":
            if not will_restore_project:
                return {"version": 1, "tool": "bin/vh versions use", "project": str(project),
                        "id": vid, "film": e["film"], "already": True, "video_switched": False,
                        "project_restored": False, "editable": version_editable, "snapshot": None,
                        "displaced": None, "saved_before": None, "written": [], "removed": [],
                        "stamp": cur_stamp, "lines": [f"{vid} is the current film at {e['film']} already"]}
            try:
                sres = snapshots.restore(project, target_snap, note=f"before restoring {vid} ({target_snap})")
            except snapshots.NotEditable as ex:
                raise Refused(f"not editable: {ex}; pass --video-only to switch only the video") from None
            except snapshots.Refused as ex:
                raise Refused(str(ex)) from None
            if not sres["changed"]:
                return {"version": 1, "tool": "bin/vh versions use", "project": str(project),
                        "id": vid, "film": e["film"], "already": True, "video_switched": False,
                        "project_restored": False, "editable": version_editable, "snapshot": target_snap,
                        "displaced": None, "saved_before": None, "written": [], "removed": [],
                        "stamp": cur_stamp, "lines": [f"{vid} is the current film at {e['film']} already"]}
            now = time.time()
            r["events"].append({
                "t": round(now, 3), "at": iso(now), "event": "use", "id": vid, "film": e["film"],
                "displaced": None, "project_restored": True, "snapshot": target_snap,
                "saved_before": sres["saved_before"],
            })
            write(project, r)
            new_stamp = listing_stamp(project, r)
            line = (f"{vid} is current at {e['film']}; restored editable project files from {target_snap}"
                    + (f" (previous workspace saved as {sres['saved_before']})" if sres["saved_before"] else ""))
            return {"version": 1, "tool": "bin/vh versions use", "project": str(project),
                    "id": vid, "film": e["film"], "already": False, "video_switched": False,
                    "project_restored": True, "editable": version_editable, "snapshot": target_snap,
                    "displaced": None, "saved_before": sres["saved_before"],
                    "written": sres["written"], "removed": sres["removed"],
                    "stamp": new_stamp, "lines": [line] + said}
        sres = None
        if will_restore_project:
            try:
                sres = snapshots.restore(project, target_snap, note=f"before switching to {vid} ({target_snap})")
            except snapshots.NotEditable as ex:
                raise Refused(f"not editable: {ex}; pass --video-only to switch only the video") from None
            except snapshots.Refused as ex:
                raise Refused(str(ex)) from None
        rec = record_path(film, Path(project).resolve())
        displaced = None
        displaced_kept = False
        video_swapped = False
        try:
            if os.path.islink(film):   # a link: replaced below, what it points to left as it was
                said.append(f"  {e['film']} was a link to {os.readlink(film)}: the link is replaced, what it points to is left as it was")
            elif os.path.lexists(film):
                displaced = current_at(project, r, e["film"]) or adopt(project, r, e["film"], said)
                keep(project, displaced, said, quiet=True, move_check=True)   # never to the Trash here; its check record goes with it
                displaced_kept = True
            if os.path.lexists(rec):   # a check record of no film here: it must not pass for vN's
                os.rename(rec, store(project) / f"{rec.name}.before-{vid}-{time.strftime('%Y%m%d-%H%M%S')}")
            src = absolute(project, e["file"])
            d = src.parent
            film.parent.mkdir(parents=True, exist_ok=True)
            os.replace(src, film)   # the path is free, or a link
            video_swapped = True
            try:
                if sidecar_of(src).is_file():
                    move_sidecar(sidecar_of(src), sidecar_of(film))
            except OSError as x:
                said.append(f"  {vid}: its .render.json stays at {rel(project, sidecar_of(src))} ({x})")
            try:
                if mux_of(src).is_file():
                    move_mux(mux_of(src), mux_of(film))
            except OSError as x:
                said.append(f"  {vid}: its .mux.json stays at {rel(project, mux_of(src))} ({x})")
            try:
                if e.get("check") and absolute(project, e["check"]).is_file():   # its own check record back where bin/vh check keeps it
                    rec.parent.mkdir(parents=True, exist_ok=True)
                    os.rename(absolute(project, e["check"]), rec)
            except OSError as x:
                said.append(f"  {vid}: its check record stays at {e['check']} ({x})")
            try:
                d.rmdir()
            except OSError:
                pass
        except BaseException:
            if not video_swapped:
                if displaced_kept and displaced is not None:
                    # Attempt to put the displaced film back so the path is not left empty; else persist its new location.
                    put_back = False
                    try:
                        dsrc = absolute(project, displaced["file"])
                        ddir = dsrc.parent
                        os.replace(dsrc, film)
                        if sidecar_of(dsrc).is_file():
                            move_sidecar(sidecar_of(dsrc), sidecar_of(film))
                        if mux_of(dsrc).is_file():
                            move_mux(mux_of(dsrc), mux_of(film))
                        if displaced.get("check") and absolute(project, displaced["check"]).is_file():
                            rec.parent.mkdir(parents=True, exist_ok=True)
                            os.rename(absolute(project, displaced["check"]), rec)
                        try:
                            ddir.rmdir()
                        except OSError:
                            pass
                        displaced.update(file=displaced["film"], state="current", check=None,
                                         sidecar=rel(project, sidecar_of(film)) if sidecar_of(film).is_file() else None)
                        put_back = True
                    except OSError:
                        pass
                    if not put_back:
                        try:
                            write(project, r)
                        except OSError:
                            pass
                if sres and sres.get("changed") and sres.get("saved_before"):
                    try:
                        snapshots.restore(project, sres["saved_before"], note=f"rollback failed switch to {vid}")
                    except BaseException:
                        pass
            raise
        e.update(file=e["film"], sidecar=rel(project, sidecar_of(film)) if sidecar_of(film).is_file() else None, state="current", check=None)
        now = time.time()
        r["events"].append({
            "t": round(now, 3), "at": iso(now), "event": "use", "id": vid, "film": e["film"],
            "displaced": displaced["id"] if displaced else None,
            "project_restored": bool(will_restore_project),
            "snapshot": target_snap if will_restore_project else None,
            "saved_before": sres["saved_before"] if sres else None,
        })
        write(project, r)
        new_stamp = listing_stamp(project, r)
    if will_restore_project and sres:
        if sres["changed"]:
            said.append(f"  editable project files restored from {target_snap} ({len(sres['written'])} updated, {len(sres['removed'])} removed"
                        + (f"; previous workspace saved as {sres['saved_before']}" if sres["saved_before"] else "") + ")")
        else:
            said.append(f"  editable project files already match {target_snap}")
    return {"version": 1, "tool": "bin/vh versions use", "project": str(project),
            "id": vid, "film": e["film"], "already": False, "video_switched": True,
            "project_restored": bool(will_restore_project),
            "editable": version_editable,
            "snapshot": target_snap if will_restore_project else None,
            "displaced": displaced["id"] if displaced else None,
            "saved_before": sres["saved_before"] if sres else None,
            "written": sres["written"] if sres else [],
            "removed": sres["removed"] if sres else [],
            "stamp": new_stamp,
            "lines": [f"{vid} is the current film at {e['film']} again" + (f"; {displaced['id']} is kept in {displaced['file']}" if displaced else "")] + said}


def mark_trashed(project, files, why, locked=False):
    """bin/vh clean moved these files or folders to the Trash: their versions say so. locked: the caller holds Locked."""
    try:
        with contextlib.nullcontext() if locked else Locked(project):
            r = read(project)
            gone = {os.path.normpath(rel(project, f)) for f in files}
            hit = False
            for e in r["versions"]:
                if not e.get("file"):
                    continue
                f = os.path.normpath(e["file"])
                if f in gone or os.path.dirname(f) in gone:
                    e.update(state="trashed", file=None, sidecar=None, gone={"at": iso(time.time()), "why": why})
                    hit = True
            if hit:
                write(project, r)
    except (OSError, ValueError):
        pass


# ---- the command line ----

def find(arg):
    p = Path(arg).expanduser()
    if p.exists():
        return project_of(p)
    import review
    return review.find_project(arg)


def main(argv):
    import activity
    if argv and argv[0] == "_commit":   # render and patch: the job as JSON on stdin, the outcome as JSON on stdout
        import signal
        # Shield the short atomic commit from render/patch cancel signals so the ledger never splits from disk.
        for sname in ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK"):
            sig = getattr(signal, sname, None)
            if sig is not None:
                signal.signal(sig, signal.SIG_IGN)
        job, moved = json.loads(sys.stdin.read()), {}
        try:
            print(json.dumps(commit(job, moved), ensure_ascii=False))
            return 0
        except Refused as e:   # render and patch put the new film beside the path, and say why
            print(json.dumps({"error": str(e), "refused": True, "moved_away": False}, ensure_ascii=False))
            return 1
        except Exception as e:   # moved_away: the film at the path left it (kept or in the Trash), so the new one may take it
            print(json.dumps({"error": f"{type(e).__name__}: {e}", "moved_away": bool(moved.get("away"))}, ensure_ascii=False))
            return 1
    if argv and argv[0] == "audit":   # its own options and help (tools/versions_audit.py)
        import versions_audit
        try:
            return versions_audit.main(argv[1:])
        except versions_audit.Usage as e:
            raise Usage(str(e)) from None
    if argv and argv[0] == "keep":   # its own options and help (tools/keeps.py)
        import keeps
        try:
            return keeps.main(argv[1:])
        except keeps.Usage as e:
            raise Usage(str(e)) from None
    if not argv or "-h" in argv or "--help" in argv:
        print(__doc__.strip())
        return 0 if argv else 2
    sub = argv[0] if argv[0] in ("compare", "use", "list") else "list"
    rest = argv[1:] if argv[0] in ("compare", "use", "list") else argv
    js = "--json" in rest
    rest = [a for a in rest if a != "--json"]
    t = wipe = out = None
    want_project = want_video_only = False
    expect_current = expect_stamp = workspace_snapshot = None
    pos, i = [], 0
    while i < len(rest):
        a = rest[i]
        if a in ("--t", "--at") or a.startswith(("--t=", "--at=")):
            v = a.split("=", 1)[1] if "=" in a else (rest[i + 1] if i + 1 < len(rest) else None)
            if v is None:
                raise Usage("--t needs the seconds")
            t = secs(v); i += 1 if "=" in a else 2
        elif a == "--wipe" or a.startswith("--wipe="):
            v = a.split("=", 1)[1] if "=" in a else (rest[i + 1] if i + 1 < len(rest) and re.fullmatch(r"\d*\.?\d+", rest[i + 1]) else None)
            if v is not None and not re.fullmatch(r"\d*\.?\d+", v.strip()) or v is not None and not 0 <= float(v) <= 1:
                raise Usage(f"--wipe {v}: where the line goes, a share of the width from 0 to 1 (0.5 by default)")
            wipe = float(v) if v is not None else 0.5
            i += 1 if "=" in a or v is None else 2
        elif a == "--out" or a.startswith("--out="):
            out = a.split("=", 1)[1] if "=" in a else (rest[i + 1] if i + 1 < len(rest) else None)
            if not out:
                raise Usage("--out needs a file (.png)")
            i += 1 if "=" in a else 2
        elif a == "--project":
            want_project = True; i += 1
        elif a == "--video-only":
            want_video_only = True; i += 1
        elif a == "--expect-current" or a.startswith("--expect-current="):
            v = a.split("=", 1)[1] if "=" in a else (rest[i + 1] if i + 1 < len(rest) else None)
            if v is None:
                raise Usage("--expect-current needs a version id (such as v2) or none")
            if v not in ("", "none") and not re.fullmatch(r"v[1-9][0-9]*", v):
                raise Usage(f"--expect-current {v}: expected a version id (v1, v2, …) or none")
            expect_current = v; i += 1 if "=" in a else 2
        elif a == "--expect-stamp" or a.startswith("--expect-stamp="):
            v = a.split("=", 1)[1] if "=" in a else (rest[i + 1] if i + 1 < len(rest) else None)
            if not v or not re.fullmatch(r"[0-9a-f]{8,64}", v):
                raise Usage("--expect-stamp needs the hex stamp reported by bin/vh versions --json")
            expect_stamp = v; i += 1 if "=" in a else 2
        elif a == "--snapshot" or a.startswith("--snapshot="):
            v = a.split("=", 1)[1] if "=" in a else (rest[i + 1] if i + 1 < len(rest) else None)
            if not v or not snapshots.ID.fullmatch(v):
                raise Usage("--snapshot needs a snapshot id (such as p1)")
            workspace_snapshot = v; i += 1 if "=" in a else 2
        elif a.startswith("-"):
            raise Usage(f"unknown option {a}")
        else:
            pos.append(a); i += 1
    if want_project and want_video_only:
        raise Usage("--project and --video-only cannot be used together")
    if sub != "use" and (want_project or want_video_only or expect_current is not None or expect_stamp is not None or workspace_snapshot is not None):
        raise Usage("--project, --video-only, --expect-current, --expect-stamp and --snapshot are options for versions use")
    if sub != "compare" and (t is not None or wipe is not None or out is not None):
        raise Usage("--t, --wipe and --out are options for versions compare")
    if want_video_only and workspace_snapshot is not None:
        raise Usage("--snapshot cannot be used with --video-only")
    want = {"list": 1, "compare": 3, "use": 2}[sub]
    if len(pos) != want:
        raise Usage({"list": "bin/vh versions <project> [--json]", "compare": "bin/vh versions compare <project> <vA> <vB> --t <seconds> [--wipe [0.5]] [--out f.png] [--json]",
                     "use": "bin/vh versions use <project> <vN> [--project | --video-only] [--expect-current <vM>] [--expect-stamp <stamp>] [--snapshot <pN>] [--json]"}[sub])
    project = find(pos[0])
    if project is None:
        return jsonerr.fail("no_project", f"versions: no project at {pos[0]} (a folder with BRIEF.md, or a name under projects/)")
    try:
        if sub == "list":
            L = listing(project)
            print(json.dumps(L, ensure_ascii=False, indent=1)) if js else show(L)
            return 0
        if sub == "compare":
            if t is None:
                raise Usage("compare needs --t <seconds>: the moment to compare")
            res = compare(project, pos[1], pos[2], t, wipe, out)
            if js:
                print(json.dumps(res, ensure_ascii=False, indent=1))
            else:
                p = res["psnr"]
                print(f"compare: {res['a']['id']} frame {res['a']['frame']} · {res['b']['id']} frame {res['b']['frame']} at {t:.3f} s · "
                      f"{res['layout']}{f' at {wipe}' if wipe is not None else ''} → {res['image']}")
                print(f"  PSNR {'∞ (the same pixels)' if p == 'inf' else f'{p} dB' if p is not None else 'not measured'} "
                      "(frames decoded from the two encoded films: both carry x264's loss, so this is how far apart the films are there, not the pages)")
                if "entries" in res:   # two films of an edit list: what changed, entry by entry
                    print(f"  the edit list, {res['a']['id']} → {res['b']['id']}: " + ("; ".join(res["entries"]) if res["entries"] else "the same entries, the same sources"))
            activity.note(f"{pos[1]} against {pos[2]} at {t:.3f} s: PSNR {res['psnr']}", [absolute(project, res["image"])])
            return 0
        mode = "project" if want_project else "video" if want_video_only else "auto"
        res = use(project, pos[1], mode=mode, expect_current=expect_current, expect_stamp=expect_stamp, workspace_snapshot=workspace_snapshot)
        if js:
            print(json.dumps(res, ensure_ascii=False, indent=1))
        else:
            for line in res["lines"]:
                print(line)
        if not res.get("already"):
            activity.note(res["lines"][0], [absolute(project, res["film"])])
        return 0
    except Refused as e:
        return jsonerr.fail("refused", f"versions: {e}", rc=1)
    except ValueError as e:   # an unreadable record
        return jsonerr.fail("invalid", f"versions: {e}")
    except LookupError as e:   # a version that is not there, or not kept
        return jsonerr.fail("not_found", f"versions: {e}", rc=1)
    except (RuntimeError, OSError) as e:
        return jsonerr.fail("failed", f"versions: {e}", rc=1)


def run():
    try:
        return main(sys.argv[1:])
    except Usage as e:
        return jsonerr.fail("usage", f"usage: {e}" if str(e).startswith("bin/vh") else f"versions: {e} (bin/vh versions -h)")


if __name__ == "__main__":
    try:
        sys.exit(jsonerr.guard(run))
    except BrokenPipeError:
        sys.exit(0)
