"""bin/vh versions keep: what a person said must stay as it is: a span of a film's picture, or its sound, as one version has it.

usage: bin/vh versions keep add <project> <vN> --track picture|sound [--seconds s-e] [--lasts film|round] --said "<their words>"
                                [--by <who wrote it down>] [--json]
       bin/vh versions keep list <project> [--all] [--json]
       bin/vh versions keep end <project> <kN> --how released|round-over --said "<their words>" [--by <who>] [--json]

The record is <project>/.ovh/keeps.json: a person's decisions, which nothing can make again, so outside out/ (bin/vh clean
never touches it). A keep names a film (its path), a track, its seconds (a picture keep needs them; a sound keep without
them is the whole track), the version whose content is kept, how long it lasts (film: until the person says it may change;
round: this round of changes, ended when the person takes a version or drops the round), their words (said: as they said
them, never a paraphrase; whoever writes it down, by, writes their words), and when. Ending one records when, how and
the words; nothing is deleted. A keep for the film ends only when the person releases it (--how released); round-over
ends a keep for this round alone (one by one, by its id: a client ends the round's own keeps once the person takes a
version or drops the round), and is refused for one that lasts for the film.

A keep holds for the film it was said of: every version its version ties to by from, either way, and by a path they share
(tools/versions.py work: a patch saved as another file, a render over the film, a film put back are all cuts of it; a
film rendered at a path of its own, with nothing before it, is another). While a keep is open:
  - its version stays in the project: neither OVH_KEEP_VERSIONS, a full disk nor bin/vh clean moves it to the Trash, and
    clean leaves its film where it is (the current film too, beside another final)
  - bin/vh patch refuses frames asked for in an open picture keep of the film it patches (exit 2), and says how to end it
  - bin/vh versions audit says of each open keep of the film whether B holds it: held (the same packets or samples),
    held_close (a small difference by PSNR or level: look or listen), broken (changed, and where) or unverified (and why)
A whole render is not stopped: what the page did not change comes out the same, and audit says whether it did.
The record is read whole or not at all: a keep that lacks a field, names no version, or ends without the words makes it
one that cannot be read, and then nothing goes (no version to the Trash, no video under out/ to clean), patch and the keep
commands stop, each saying what is wrong, and audit compares the cuts all the same and says which keeps hold cannot be
told; the file stays as it is, to be mended.

--json: docs/project-format.md (版本). Exit: 0 · 1 a version, track or keep that is not there · 2 usage, no project, a record
that cannot be read, a rule that says no (refused: round-over for a keep for the film).
"""
import contextlib, json, math, os, re, sys, tempfile, time
from pathlib import Path

import jsonerr, ovh_filelock   # noqa: E402

RECORD = Path(".ovh") / "keeps.json"
TRACKS = ("picture", "sound")
LASTS = ("film", "round")
HOWS = ("released", "round-over")


class Usage(Exception):
    """A usage error: exit 2."""


class Refused(Exception):
    """A rule says no: exit 2, code refused."""


def path(project):
    return Path(project) / RECORD


def empty():
    return {"version": 1, "next": 1, "keeps": []}


def problem(r):
    """What makes r no keeps record (tools/schemas/keeps.schema.json, and ids that are not used twice), or None."""
    if not isinstance(r, dict) or r.get("version") != 1 or not isinstance(r.get("keeps"), list):
        return "it is not a keeps record (version 1, with a list of keeps)"
    if "next" in r and (not isinstance(r["next"], int) or isinstance(r["next"], bool) or r["next"] < 1):
        return f"next is {r['next']!r}, not a number from 1"
    text = lambda x: isinstance(x, str) and x.strip() != ""   # noqa: E731
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)   # noqa: E731
    seen = set()
    for i, k in enumerate(r["keeps"]):
        name = k.get("id") if isinstance(k, dict) and isinstance(k.get("id"), str) else f"keep {i + 1}"
        if not isinstance(k, dict):
            return f"{name} is not an object"
        for f in ("id", "film", "track", "version", "lasts", "said", "at"):
            if not text(k.get(f)):
                return f"{name} has no {f}"
        if not re.fullmatch(r"k\d+", k["id"]) or k["id"] in seen:
            return f"{name}: an id is k and a number, each used once"
        seen.add(k["id"])
        if k["track"] not in TRACKS or k["lasts"] not in LASTS or not re.fullmatch(r"v\d+", k["version"]):
            return f"{name}: track {k['track']!r} (picture or sound), lasts {k['lasts']!r} (film or round), version {k['version']!r} (v and a number)"
        sec = k.get("seconds")
        if sec is not None and not (isinstance(sec, list) and len(sec) == 2 and all(num(x) for x in sec) and 0 <= sec[0] < sec[1]):
            return f"{name}: seconds {sec!r} is not [s, e] with 0 ≤ s < e"
        if k["track"] == "picture" and sec is None:
            return f"{name}: a picture keep needs its seconds"
        if k.get("by") is not None and not isinstance(k["by"], str):
            return f"{name}: by is {k['by']!r}"
        e = k.get("ended")
        if e is not None and not (isinstance(e, dict) and text(e.get("at")) and e.get("how") in HOWS and text(e.get("said"))
                                  and (e.get("by") is None or isinstance(e["by"], str))):
            return f"{name}: ended is not {{at, how (released or round-over), said, by}}"
    return None


def read(project):
    """The record, or an empty one when there is none. One that cannot be read, or that is not whole (problem()), raises
    ValueError, saying what to mend; the file is left as it is."""
    f = path(project)
    try:
        f.lstat()
    except FileNotFoundError:
        return empty()
    except OSError as e:
        raise ValueError(f"{RECORD.as_posix()} cannot be read ({e})") from e
    if not f.is_file():
        raise ValueError(f"{RECORD.as_posix()} cannot be read: expected a file")
    try:
        r = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"{RECORD.as_posix()} cannot be read ({e}); mend it (it is left as it is)")
    why = problem(r)
    if why:
        raise ValueError(f"{RECORD.as_posix()} cannot be read: {why}; mend it (it is left as it is)")
    top = 1 + max([int(k["id"][1:]) for k in r["keeps"]] or [0])
    r["next"] = max(r.get("next") or 1, top)
    return r


def write(project, r):
    why = problem(r)
    if why:
        raise ValueError(f"cannot update {RECORD.as_posix()}: {why}")
    d = path(project).parent
    d.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".keeps.", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(r, ensure_ascii=False, indent=1) + "\n")
        os.replace(tmp, path(project))
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class Locked:
    """The record's read-modify-write under an flock on .ovh/.keeps.lock. add takes the versions lock first (out/versions/
    .lock, which a render's prune and bin/vh clean hold while they decide and move versions and renders away), then this
    one: a keep is not added while either decides."""
    def __init__(self, project):
        self.project = project

    def __enter__(self):
        d = path(self.project).parent
        d.mkdir(parents=True, exist_ok=True)
        self.f = open(d / ".keeps.lock", "ab")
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


def is_open(k):
    return not k.get("ended")


def open_keeps(project, film=None):
    """The keeps not ended, of one film (its path in the project) or all. A record that cannot be read raises ValueError."""
    return [k for k in read(project)["keeps"] if is_open(k) and (film is None or k.get("film") == film)]


def verify_links(project, ks, record=None, *, require_files=True, film=None):
    """Each open keep needs exactly one recoverable version of its own film. A missing
    index reads as empty; a damaged entry can disappear from it. Neither releases a keep.
    film (a path in the project): the version's file is asked for only of the keeps on that film."""
    if not ks:
        return
    import versions as V
    vs = (V.read(project) if record is None else record)["versions"]
    by = {}
    for v in vs:
        by.setdefault(v["id"], []).append(v)
    for k in ks:
        matches = by.get(k["version"], [])
        its_file = require_files and (film is None or V.same_place(V.absolute(project, k["film"]), V.absolute(project, film)))
        if (len(matches) != 1 or matches[0]["film"] != k["film"]
                or (its_file and V.entry_view(project, matches[0])["state"] not in ("current", "kept"))):
            raise ValueError(
                f"{k['id']} holds {k['version']} of {k['film']}, but that version cannot be verified; "
                f"check the film and out/versions/versions.json before changing or clearing versions, "
                f"or end it with bin/vh versions keep end <project> {k['id']} --how released --said \"...\""
            )


def pinned(project, record=None, *, film=None):
    """{version id: [keep ids]} for pruning. If a keep cannot be placed, move nothing. film: for a step that puts a film in
    place at this path: a version of another film that is lost does not stop it (that keep still stops every pruning)."""
    ks = open_keeps(project)
    verify_links(project, ks, record, film=film)
    out = {}
    for k in ks:
        out.setdefault(k["version"], []).append(k["id"])
    return out


def applying(project, vids, files=(), record=None, *, active=None):
    """(known, why, keeps): the open keeps that hold for a cut, by the versions it is (vids) and the paths it is at (files,
    relative to the project): those whose version is of the same film (tools/versions.py work, from these versions and
    those recorded at these paths), or whose film is a path the film had. known is False when what ties the cut to a film
    cannot be told: nothing does (no version, no film's path), or the versions record cannot be read (then the keeps at the
    paths given are still returned: they hold, but there may be more). With no open keep, none hold, and that is known.
    ValueError: a keeps record that cannot be read. record and active: the versions record and the open keeps,
    read when not given. An audit passes the same snapshots it verified."""
    ks = open_keeps(project) if active is None else active
    if not ks:
        return True, None, []
    import versions as V
    broken = None
    if record is None:
        try:
            record = V.read(project)
        except (ValueError, OSError) as e:
            record, broken = {"versions": []}, str(e)
    files = {f for f in files if f}
    vs = record.get("versions") or []
    ids = V.work(record, [v for v in vids if v] + [e["id"] for e in vs if e.get("film") in files],
                 held=[k["version"] for k in ks])
    films = files | {e.get("film") for e in vs if e.get("id") in ids}
    hold = [k for k in ks if k.get("version") in ids or k.get("film") in films]
    if broken:
        return False, f"{broken}: which film each cut is a cut of cannot be told", hold
    if not ids and not films & ({e.get("film") for e in vs} | {k.get("film") for k in ks}):
        return False, "neither cut is a version of the project nor at a film's path", []
    return True, None, hold


def for_film(project, film):
    """The open keeps that hold for the film at this path (bin/vh patch's source, before it draws): of the film whose cut
    is there. When which film that is cannot be told (the versions record cannot be read), every open keep holds. → (keeps,
    why or None). ValueError: a keeps record that cannot be read."""
    ks = open_keeps(project)
    if not ks:
        return [], None
    import versions as V
    here = Path(film).resolve()
    try:
        record = V.read(project)
    except (ValueError, OSError) as e:
        return ks, f"which film this is cannot be told, the versions record cannot be read ({e}): every open keep holds"
    try:
        verify_links(project, ks, record)
        name = V.rel(project, here)
        src = V.current_at(project, record, name, kept=True)
        known, why, hold = applying(project, [src["id"]] if src else [], [V.film_name(project, record, name)], record, active=ks)
    except (ValueError, OSError) as e:
        return ks, f"which film this is cannot be told ({e}): every open keep holds"
    if not known and not hold:
        why = f"{V.rel(project, here)} is no version in the record and at no film's path, so no keep is tied to it"
    return hold, None if known else why


def covers(k, s, e):
    """Does keep k reach into the seconds s–e (a whole-track keep reaches everywhere)?"""
    sec = k.get("seconds")
    return not sec or (sec[0] < e and s < sec[1])


def iso(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() if t is None else t))


def span(v):
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*", v or "")
    values = [round(float(x), 3) for x in m.groups()] if m else []
    if not values or not all(math.isfinite(x) for x in values) or values[0] >= values[1]:
        raise Usage(f"--seconds {v}: the seconds s-e, e after s at millisecond precision (34-35.5)")
    return values


def tracks_of(f):
    """The tracks a video file has and its length: ({"picture", "sound"} ∩ what is there, seconds), or None without ffprobe."""
    import shutil, subprocess
    if not shutil.which("ffprobe"):
        return None
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type:stream_disposition=attached_pic:format=duration",
                        "-of", "json", str(f)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    if r.returncode:
        return None
    j = json.loads(r.stdout or "{}")
    have = set()
    for s in j.get("streams") or []:
        if s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic"):
            have.add("picture")
        elif s.get("codec_type") == "audio":
            have.add("sound")
    try:
        dur = float((j.get("format") or {}).get("duration"))
    except (TypeError, ValueError):
        dur = None
    return have, dur


def view(project, k, by_version):
    v = by_version.get(k.get("version")) or {}
    return dict(k, state="open" if is_open(k) else "ended", version_state=v.get("state") or "unknown", version_file=v.get("file"))


def add(project, vid, track, seconds, lasts, said, by):
    import versions as V
    # the version looked at under the locks a render's prune and bin/vh clean hold while they move one away, in their order
    with V.Locked(project) if V.store(project).is_dir() else contextlib.nullcontext(), Locked(project):
        listing = V.listing(project)   # ValueError: a versions record that cannot be read
        e = next((v for v in listing["versions"] if v["id"] == vid), None)
        if e is None:
            raise LookupError(f"no version {vid} (the record has {', '.join(v['id'] for v in listing['versions']) or 'none'})")
        if e.get("state") not in ("current", "kept") or not e.get("file"):
            raise LookupError(f"{vid} is {e.get('state')}: its film is not in the project, so there is nothing of it to keep")
        got = tracks_of(Path(project) / e["file"])
        if got is not None:
            have, dur = got
            if track not in have:
                raise LookupError(f"{vid} ({e['file']}) has no {track}")
            if seconds and dur is not None and seconds[0] >= dur:
                raise Usage(f"--seconds {seconds[0]:g}-{seconds[1]:g}: {vid} is {dur:.3f} s long")
            if seconds and dur is not None and seconds[1] > dur:
                seconds = [seconds[0], round(dur, 3)]
        r = read(project)
        k = {"id": f"k{r['next']}", "film": e["film"], "track": track, "seconds": seconds, "version": vid, "lasts": lasts,
             "said": said, "by": by, "at": iso(), "ended": None}
        r["next"] += 1
        r["keeps"].append(k)
        verify_links(project, [item for item in r["keeps"] if is_open(item)])
        write(project, r)
    return view(project, k, {v["id"]: v for v in listing["versions"]})


def end(project, kid, how, said, by):
    import versions as V
    with Locked(project):
        r = read(project)
        k = next((x for x in r["keeps"] if x["id"] == kid), None)
        if k is None:
            raise LookupError(f"no keep {kid} (the record has {', '.join(x['id'] for x in r['keeps']) or 'none'})")
        was = bool(k.get("ended"))
        if not was and how == "round-over" and k.get("lasts") == "film":
            raise Refused(f"{kid} lasts for the film ({describe(k)}): the end of a round does not end it; only the person's word "
                          f"does: bin/vh versions keep end <project> {kid} --how released --said \"<their words>\"")
        if not was:
            k["ended"] = {"at": iso(), "how": how, "said": said, "by": by}
            write(project, r)
    try:
        by_version = {v["id"]: v for v in V.listing(project)["versions"]}
    except ValueError:
        by_version = {}
    return view(project, k, by_version), was


def describe(k):
    what = f"{k['version']}'s {k['track']}" + (f" {k['seconds'][0]:.2f}–{k['seconds'][1]:.2f} s" if k.get("seconds") else " (the whole track)")
    tail = f"for {'the film' if k['lasts'] == 'film' else 'this round'}" if is_open(k) else f"ended {k['ended']['at']} ({k['ended']['how']})"
    return f"{k['id']}: {k['film']} · {what}, {tail} · “{k['said']}”"


def main(argv):
    if argv and argv[0] == "_for":   # bin/vh patch, before it draws: the open keeps that hold for the film it patches
        if len(argv) != 3:
            raise Usage("keeps.py _for <project> <film>")
        try:
            hold, why = for_film(argv[1], argv[2])
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 2
        print(json.dumps({"keeps": hold, "why": why}, ensure_ascii=False))
        return 0
    if not argv or argv[0] in ("-h", "--help") or "-h" in argv[1:2] or "--help" in argv[1:2]:
        print(__doc__.strip())
        return 0 if argv else 2
    sub, rest = argv[0], argv[1:]
    if sub not in ("add", "list", "end"):
        raise Usage(f"versions keep {sub}: add, list or end")
    o = {"track": None, "seconds": None, "lasts": None, "said": None, "by": None, "how": None, "all": False, "json": False}
    takes = {"--track", "--seconds", "--lasts", "--said", "--by", "--how"}
    pos, i = [], 0
    while i < len(rest):
        a = rest[i]
        name = a.split("=", 1)[0]
        if a in ("--json", "--all"):
            o[a[2:]] = True; i += 1; continue
        if name in takes:
            if "=" in a:
                v = a.split("=", 1)[1]; i += 1
            elif i + 1 < len(rest):
                v = rest[i + 1]; i += 2
            else:
                raise Usage(f"{a} needs a value")
            o[name[2:]] = v
            continue
        if a.startswith("-"):
            raise Usage(f"unknown option {a}")
        pos.append(a); i += 1
    forms = {"add": "versions keep add <project> <vN> --track picture|sound [--seconds s-e] [--lasts film|round] --said \"<their words>\" [--by <who>] [--json]",
             "list": "versions keep list <project> [--all] [--json]",
             "end": "versions keep end <project> <kN> --how released|round-over --said \"<their words>\" [--by <who>] [--json]"}
    if len(pos) != (1 if sub == "list" else 2):
        raise Usage(forms[sub])
    allowed = {"add": {"track", "seconds", "lasts", "said", "by"}, "list": {"all"}, "end": {"how", "said", "by"}}[sub]
    extra = [f"--{x}" for x in ("track", "seconds", "said", "by", "how", "lasts") if o[x] is not None and x not in allowed] + \
        (["--all"] if o["all"] and "all" not in allowed else [])
    if extra:
        raise Usage(f"versions keep {sub} takes no {', '.join(extra)}: {forms[sub]}")
    if sub == "add":
        if o["lasts"] is None:
            o["lasts"] = "film"
        if o["track"] not in TRACKS:
            raise Usage(f"--track {o['track'] or '(none)'}: picture or sound")
        if o["lasts"] not in LASTS:
            raise Usage(f"--lasts {o['lasts']}: film or round")
        o["seconds"] = span(o["seconds"]) if o["seconds"] is not None else None
        if o["track"] == "picture" and not o["seconds"]:
            raise Usage("--track picture needs --seconds s-e: the span of the picture to keep")
        if not re.fullmatch(r"v\d+", pos[1]):
            raise Usage(f"{pos[1]}: a version (v3)")
    if sub == "end":
        if o["how"] not in HOWS:
            raise Usage(f"--how {o['how'] or '(none)'}: released (the person said it may change) or round-over (the round of changes ended)")
        if not re.fullmatch(r"k\d+", pos[1]):
            raise Usage(f"{pos[1]}: a keep (k1)")
    if sub in ("add", "end") and not (o["said"] or "").strip():
        raise Usage("--said \"<their words>\": what the person said, as they said it")
    import versions as V
    project = V.find(pos[0])
    if project is None:
        return jsonerr.fail("no_project", f"versions: no project at {pos[0]} (a folder with BRIEF.md, or a name under projects/)")
    rec = RECORD.as_posix()
    try:
        if sub == "add":
            k = add(project, pos[1], o["track"], o["seconds"], o["lasts"], o["said"].strip(), (o["by"] or "").strip() or None)
            out, lines = {"version": 1, "project": str(project), "record": rec, "keep": k}, [f"kept {describe(k)}"]
        elif sub == "end":
            k, was = end(project, pos[1], o["how"], o["said"].strip(), (o["by"] or "").strip() or None)
            out = {"version": 1, "project": str(project), "record": rec, "keep": k}
            lines = [f"{k['id']} had ended already: {describe(k)}" if was else f"ended {describe(k)}"]
        else:
            r = read(project)
            try:
                by_version = {v["id"]: v for v in V.listing(project)["versions"]}
            except ValueError:
                by_version = {}
            ks = [view(project, k, by_version) for k in r["keeps"] if o["all"] or is_open(k)]
            out = {"version": 1, "project": str(project), "record": rec, "keeps": ks}
            lines = [describe(k) + (f" · {k['version']} is {k['version_state']}" if k["version_state"] not in ("current", "kept") else "") for k in ks] \
                or [f"no {'' if o['all'] else 'open '}keeps ({rec})"]
    except ValueError as e:
        return jsonerr.fail("invalid", f"versions: {e}")
    except Refused as e:
        return jsonerr.fail("refused", f"versions: {e}", rc=2)
    except LookupError as e:
        return jsonerr.fail("not_found", f"versions: {e}", rc=1)
    except OSError as e:
        return jsonerr.fail("failed", f"versions: {e}", rc=1)
    print(json.dumps(out, ensure_ascii=False, indent=1) if o["json"] else "\n".join(lines))
    return 0


if __name__ == "__main__":   # bin/vh patch's helper, _for; the commands themselves go through bin/vh versions keep
    if sys.argv[1:2] != ["_for"]:
        sys.exit("tools/keeps.py: bin/vh versions keep (add, list, end) runs it; _for <project> <film> is bin/vh patch's")
    try:
        sys.exit(main(sys.argv[1:]))
    except Usage as e:
        sys.exit(f"tools/keeps.py: {e}")
