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
the words; nothing is deleted.

While a keep is open:
  - its version stays in the project: neither OVH_KEEP_VERSIONS, a full disk nor bin/vh clean moves it to the Trash
  - bin/vh patch refuses frames asked for in an open picture keep of the film it patches (exit 2), and says how to end it
  - bin/vh versions audit says of each open keep of the film whether B holds it: held (the same packets or pixels),
    held_close (encoded again, the same to the eye or ear), broken (changed, and where) or unverified (and why)
A whole render is not stopped: what the page did not change comes out the same, and audit says whether it did.

--json: docs/project-format.md (版本). Exit: 0 · 1 a version, track or keep that is not there · 2 usage, no project, a record
that cannot be read.
"""
import json, os, re, tempfile, time
from pathlib import Path

import jsonerr, ovh_filelock   # noqa: E402

RECORD = Path(".ovh") / "keeps.json"
TRACKS = ("picture", "sound")
LASTS = ("film", "round")
HOWS = ("released", "round-over")


class Usage(Exception):
    """A usage error: exit 2."""


def path(project):
    return Path(project) / RECORD


def empty():
    return {"version": 1, "next": 1, "keeps": []}


def read(project):
    """The record, or an empty one when there is none. One that cannot be read raises ValueError."""
    f = path(project)
    if not f.is_file():
        return empty()
    try:
        r = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise ValueError(f"{RECORD.as_posix()} cannot be read ({e})")
    if not isinstance(r, dict) or r.get("version") != 1 or not isinstance(r.get("keeps"), list) \
            or not all(isinstance(k, dict) and isinstance(k.get("id"), str) and isinstance(k.get("film"), str) for k in r["keeps"]):
        raise ValueError(f"{RECORD.as_posix()} is not a keeps record (version 1)")
    if not isinstance(r.get("next"), int):
        r["next"] = 1 + max([int(k["id"][1:]) for k in r["keeps"] if re.fullmatch(r"k\d+", k["id"])] or [0])
    return r


def write(project, r):
    d = path(project).parent
    d.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".keeps.", dir=d)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(r, ensure_ascii=False, indent=1) + "\n")
    os.replace(tmp, path(project))


class Locked:
    """The record's read-modify-write under an flock on .ovh/.keeps.lock."""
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


def pinned(project):
    """{version id: [keep ids]}: the versions an open keep holds, which no pruning may move to the Trash. ValueError when the
    record cannot be read: a caller then moves nothing."""
    out = {}
    for k in open_keeps(project):
        if isinstance(k.get("version"), str):
            out.setdefault(k["version"], []).append(k["id"])
    return out


def covers(k, s, e):
    """Does keep k reach into the seconds s–e (a whole-track keep reaches everywhere)?"""
    sec = k.get("seconds")
    return not sec or (sec[0] < e and s < sec[1])


def iso(t=None):
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() if t is None else t))


def span(v):
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*-\s*(\d+(?:\.\d+)?)\s*", v or "")
    if not m or not float(m[2]) > float(m[1]):
        raise Usage(f"--seconds {v}: the seconds s-e, e after s (34-35.5)")
    return [round(float(m[1]), 3), round(float(m[2]), 3)]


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
    with Locked(project):
        r = read(project)
        k = {"id": f"k{r['next']}", "film": e["film"], "track": track, "seconds": seconds, "version": vid, "lasts": lasts,
             "said": said, "by": by, "at": iso(), "ended": None}
        r["next"] += 1
        r["keeps"].append(k)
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
    if not argv or argv[0] in ("-h", "--help") or "-h" in argv[1:2] or "--help" in argv[1:2]:
        print(__doc__.strip())
        return 0 if argv else 2
    sub, rest = argv[0], argv[1:]
    if sub not in ("add", "list", "end"):
        raise Usage(f"versions keep {sub}: add, list or end")
    o = {"track": None, "seconds": None, "lasts": "film", "said": None, "by": None, "how": None, "all": False, "json": False}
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
    extra = [f"--{x}" for x in ("track", "seconds", "said", "by", "how") if o[x] is not None and x not in allowed] + \
        (["--lasts"] if o["lasts"] != "film" and "lasts" not in allowed else []) + (["--all"] if o["all"] and "all" not in allowed else [])
    if extra:
        raise Usage(f"versions keep {sub} takes no {', '.join(extra)}: {forms[sub]}")
    if sub == "add":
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
    except LookupError as e:
        return jsonerr.fail("not_found", f"versions: {e}", rc=1)
    except OSError as e:
        return jsonerr.fail("failed", f"versions: {e}", rc=1)
    print(json.dumps(out, ensure_ascii=False, indent=1) if o["json"] else "\n".join(lines))
    return 0
