"""bin/vh versions keep on the cuts make_cuts.py made: added, listed, held against each cut by bin/vh versions audit (held,
held_close, broken, unverified), for every cut of the film (a patch saved as another file too, not a film of its own), by a
review's copies; the versions and films they hold kept out of pruning and bin/vh clean (the current film beside another
final too); ended (round-over refused for a keep for the film); and the failures: a record that is not whole stops add,
end, patch's question, pruning and clean, while audit compares the cuts and says it cannot tell. Prints "ok", or a line for
each thing that is not as it should be.

usage: python3 keeps_cases.py <project>
"""
import hashlib, json, os, shutil, subprocess, sys, tempfile
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
P = Path(sys.argv[1])
TRASH = P.parent / "trash"
bad = []


def run(argv, code=0):
    r = subprocess.run(argv, capture_output=True, text=True, env=dict(os.environ, OVH_TRASH_DIR=str(TRASH)))
    if r.returncode != code:
        bad.append(f"{' '.join(str(x) for x in argv[1:4])} …: exit {r.returncode}, not {code}: {(r.stderr or r.stdout)[-400:]}")
        return None
    return r


def versions(*args, code=0, js=True):
    r = run([sys.executable, str(ROOT / "tools" / "versions.py"), *args] + (["--json"] if js else []), code)
    return None if r is None else json.loads(r.stdout) if js else r.stdout


def status_json():
    r = run([sys.executable, str(ROOT / "tools" / "status.py"), str(P), "--json", "--light"])
    return None if r is None else json.loads(r.stdout)


def expect(name, cond):
    if not cond:
        bad.append(name)


def items(r):
    return ((r or {}).get("keeps") or {}).get("items") or []


def statuses(r):
    return {k["id"]: k["status"] for k in items(r)}


def cleaning(*args):
    r = run([sys.executable, str(ROOT / "tools" / "clean.py"), str(P), *args])
    return "" if r is None else r.stdout + r.stderr


def held_line(a):   # the films clean says an open keep holds
    line = next((x for x in a.splitlines() if "stays, held by an open keep" in x), "")
    return [x.strip() for x in line.split(":", 1)[-1].split(",")] if line else []


def listed(a, rel):   # a path clean lists to go
    return any(x.strip().endswith(f"  {rel}") or x.split()[-1:] == [rel] for x in a.splitlines() if x.startswith("    "))


# three keeps of v1: a span of picture outside the patch, the span the patch changed, the whole sound for this round
k1 = versions("keep", "add", str(P), "v1", "--track", "picture", "--seconds", "2.5-3.5", "--said", "这段很好，以后别动", "--by", "person")
k2 = versions("keep", "add", str(P), "v1", "--track", "picture", "--seconds", "1.4-1.6", "--said", "公式这里先别动")
k3 = versions("keep", "add", str(P), "v1", "--track", "sound", "--lasts", "round", "--said", "老师的声音别动", "--by", "studio")
if k1 and k2 and k3:
    k = k1["keep"]
    expect("keep add: the record's fields", (k["id"], k["film"], k["track"], k["seconds"], k["version"], k["lasts"], k["said"], k["by"], k["ended"], k["state"], k["version_state"])
           == ("k1", "out/film.mp4", "picture", [2.5, 3.5], "v1", "film", "这段很好，以后别动", "person", None, "open", "kept"))
    expect("keep add: ids in order, a sound keep without seconds is the whole track, --lasts round",
           (k2["keep"]["id"], k3["keep"]["id"], k3["keep"]["seconds"], k3["keep"]["lasts"], k2["keep"]["by"]) == ("k2", "k3", None, "round", None))
    rec = json.loads((P / ".ovh" / "keeps.json").read_text(encoding="utf-8"))
    import schemalite
    expect("keeps.json fits tools/schemas/keeps.schema.json", not schemalite.problems(schemalite.load(ROOT / "tools" / "schemas" / "keeps.schema.json"), rec)
           and rec["next"] == 4 and [x["id"] for x in rec["keeps"]] == ["k1", "k2", "k3"])
L = versions("keep", "list", str(P))
expect("keep list: the three open keeps", L and [k["id"] for k in L["keeps"]] == ["k1", "k2", "k3"])
Vlist = versions(str(P))
S = status_json()
vs_schema = schemalite.load(ROOT / "tools" / "schemas" / "output" / "versions.schema.json")
st_schema = schemalite.load(ROOT / "tools" / "schemas" / "output" / "status.schema.json")
expect("versions --json and status --json expose active open keeps (interface 16)",
       Vlist and S and [k["id"] for k in (Vlist.get("keeps") or [])] == ["k1", "k2", "k3"]
       and (S.get("versions") or {}).get("keeps") == Vlist.get("keeps")
       and not schemalite.problems(vs_schema, Vlist) and not schemalite.undeclared(vs_schema, Vlist)
       and not schemalite.problems(st_schema, S)
       and not [u for u in schemalite.undeclared(st_schema, S) if u.startswith("$.versions")])

# held against the cuts
r = versions("audit", str(P), "v1", "v2", "--span", "1.4-1.6")
k2r = next((k for k in items(r) if k["id"] == "k2"), None)
expect(f"audit v1 v2: known; k1 held (by its packets), k2 broken where the patch changed it, k3 held: {statuses(r)}",
       r and r["keeps"]["known"] is True and statuses(r) == {"k1": "held", "k2": "broken", "k3": "held"} and k2r and [g["kind"] for g in k2r["regions"]] == ["changed"])
r = versions("audit", str(P), "v1", "v4", "--span", "1.4-1.6")
expect(f"audit v1 v4 (saved as out/film.alt.mp4, patched from v1): the same film, its keeps held against it: {statuses(r)}",
       r and r["keeps"]["known"] is True and statuses(r) == {"k1": "held", "k2": "broken", "k3": "held"})
r = versions("audit", str(P), "v1", "cuts/reencoded.mp4")
expect(f"audit v1 reencoded: the sound held, with a small difference: {statuses(r)}", statuses(r) == {"k1": "held", "k2": "held", "k3": "held_close"})
r = versions("audit", str(P), "v1", "cuts/moved.mp4")
k3r = next((k for k in items(r) if k["id"] == "k3"), {})
expect(f"audit v1 moved: the sound broken, moved: {statuses(r)}", statuses(r).get("k3") == "broken" and [g["kind"] for g in k3r.get("regions") or []] == ["moved"])
r = versions("audit", str(P), "v1", "cuts/longer.mp4")
expect(f"audit v1 longer: the keeps cannot be told: {statuses(r)}", set(statuses(r).values()) == {"unverified"})
r = versions("audit", str(P), "v1", "v2", "--level", "packets")
expect(f"audit --level packets: k2 not decoded, so not told: {statuses(r)}", statuses(r) == {"k1": "held", "k2": "unverified", "k3": "held"})
r = versions("audit", str(P), "cuts/reencoded.mp4", "cuts/moved.mp4")
expect(f"audit of two cuts no film is tied to: which keeps hold cannot be told, not none: {r and r['keeps']}",
       r and r["keeps"]["known"] is False and r["keeps"]["items"] == [] and "neither cut" in r["keeps"]["why"])
r = versions("audit", str(P), "v1", "v2", "--span", "1.4-1.6", js=False)
expect("audit, the lines: each keep and how it fares", r and "keep k2 (v1's picture 1.40–1.60 s, “公式这里先别动”): broken: 1.40–1.60 s changed" in r and "keep k3 (v1's sound, “老师的声音别动”): held" in r)
r = versions("audit", str(P), "v1", "cuts/reencoded.mp4", js=False)
expect("audit, the lines: held with a small difference says to look or listen", r and "keep k3 (v1's sound, “老师的声音别动”): held, with a small difference (look or listen)" in r)
r = versions("audit", str(P), "cuts/reencoded.mp4", "cuts/moved.mp4", js=False)
expect("audit, the lines: keeps that cannot be told say so", r and "keeps: which hold for B cannot be told (neither cut" in r)

# a review's copies, published as a client publishes them (each a file named by its sha256, its own time): tied by the
# versions they are, never by where they lie. Each is audited at once: a copy written again for the next has another time
def publish(rid, sources, extra=None):
    media = P / "out" / "review" / "revisions" / "media"
    media.mkdir(parents=True, exist_ok=True)
    cuts = {}
    for side, f in zip(("before", "after"), sources):
        data = (P / f).read_bytes()
        sha = hashlib.sha256(data).hexdigest()
        (media / f"{sha}.mp4").write_bytes(data)
        st = os.stat(media / f"{sha}.mp4")
        cuts[side] = dict({"file": f"out/review/revisions/media/{sha}.mp4", "source": f, "sha256": sha, "size": st.st_size,
                           "mtime_ns": str(st.st_mtime_ns), "duration": 4.0, "audio": True}, **((extra or {}).get(side) or {}))
    (P / "out" / "review" / "revisions" / f"{rid}.json").write_text(json.dumps(dict(
        {"version": 1, "id": rid, "feedback": "out/review/feedback/1-20261213-100000.json", "item": 1, "round": "1", "target": "range:1.4-1.6",
         "label": "片段 0:01.4–0:01.6", "text": "公式晚半秒，声音别动", "suggest": "", "span": [1.4, 1.6]}, **cuts), ensure_ascii=False), encoding="utf-8")


publish("0123456789abcdef0123456c", ("out/versions/v1/film.mp4", "out/film.mp4"))
r = versions("audit", str(P), "--revision", "0123456789abcdef0123456c")
expect(f"revision whose copies are v1 and v2: known, the keeps held against the after copy: {r and r['keeps']}",
       r and r["keeps"]["known"] is True and statuses(r) == {"k1": "held", "k2": "broken", "k3": "held"})
publish("0123456789abcdef0123456d", ("out/versions/v1/film.mp4", "out/film.mp4"), {"after": {"version": "v3"}})
r = versions("audit", str(P), "--revision", "0123456789abcdef0123456d")
expect(f"revision whose after copy cannot be told: not known, why; the keeps of the before copy's film still held against it: {r and r['keeps']}",
       r and r["keeps"]["known"] is False and "the after copy" in r["keeps"]["why"] and set(statuses(r)) == {"k1", "k2", "k3"})
r = versions("audit", str(P), "--revision", "0123456789abcdef0123456c")   # its after copy was written again since
expect(f"revision whose copies cannot be compared: not known: {r and r['keeps']}", r and r["keeps"]["known"] is False and r["keeps"]["items"] == [])

# which keeps hold for which film: by from either way and a path shared; a film rendered at a path of its own is another
import keeps as K, versions as V
rec = V.read(P)
teaser = dict(rec["versions"][0], id="v9", film="out/teaser.mp4", file="out/teaser.mp4", made_by="render", **{"from": None})
known, why, hold = K.applying(P, ["v9"], ["out/teaser.mp4"], dict(rec, versions=rec["versions"] + [teaser]))
expect(f"a film of its own (rendered at another path, from nothing): known, none of the film's keeps: {known, why, [k['id'] for k in hold]}", (known, hold) == (True, []))
for vid in ("v1", "v2", "v3", "v4"):
    known, why, hold = K.applying(P, [vid], [], rec)
    expect(f"{vid} is a cut of the film: every keep of v1 holds for it ({[k['id'] for k in hold]})", known and [k["id"] for k in hold] == ["k1", "k2", "k3"])
r = run([sys.executable, str(ROOT / "tools" / "keeps.py"), "_for", str(P), str(P / "out" / "film.alt.mp4")])
got = json.loads(r.stdout) if r else {}
expect(f"patch's question for out/film.alt.mp4: the film's keeps: {got}", [k["id"] for k in got.get("keeps") or []] == ["k1", "k2", "k3"] and got.get("why") is None)

# the versions they hold: listed, kept out of pruning and bin/vh clean
L = versions(str(P))
expect("versions: v1 held by k1–k3, the others by none", L and {v["id"]: v.get("held_by") for v in L["versions"]} == {"v1": ["k1", "k2", "k3"], "v2": None, "v3": None, "v4": None})
import clean
go, _ = clean.versions_to_go(P, 0, [])
expect(f"clean: v3 may go, v1 stays (held): {[q.name for q in go]}", [q.name for q in go] == ["v3"])

# the current film held, a final beside it: clean leaves it (and says so), while a render no keep holds goes
versions("keep", "add", str(P), "v2", "--track", "picture", "--seconds", "0-1", "--said", "这一版开头以后都别动", "--by", "person")
held, note = clean.held_files(P)
expect(f"clean's held files: the current film and what is beside it: {held} {note}", held and Path("out/film.mp4") in held and Path("out/film.mp4.render.json") in held)
shutil.copy2(P / "out" / "film.mp4", P / "out" / "final.mp4")
a = cleaning()
expect(f"clean, a final beside the held current film: out/film.mp4 stays, out/film.alt.mp4 goes as a render: {a[-900:]}",
       "out/film.mp4" in held_line(a) and listed(a, "out/film.alt.mp4") and not listed(a, "out/film.mp4"))
# The baseline is still protected if a sync tool merely touches it, or the index is
# lost, broken, or partly readable. Replacing it must not adopt it as an unprotected
# version. Exercise the real commit path and actual cleanup with a private Trash.
index = P / "out/versions/versions.json"
original = index.read_bytes()
film = P / "out/film.mp4"
stamp = film.stat()
sidecar = P / "out/film.mp4.render.json"
sidecar.write_text("{}", encoding="utf-8")
candidate = P / "new.mp4"
candidate.write_bytes(b"new render")
job = json.dumps({"film": str(film), "new": str(candidate), "made_by": "render"})


def refuses_replacement(case, mode):
    result = subprocess.run([sys.executable, str(ROOT / "tools/versions.py"), "_commit"], input=job,
                            capture_output=True, text=True, env=dict(os.environ, OVH_TRASH_DIR=str(TRASH),
                                                                   OVH_VERSIONS=mode, OVH_KEEP_VERSIONS="0"))
    expect(f"{case}: replacement refused, both files intact: {result.stdout} {result.stderr}",
           result.returncode == 1 and json.loads(result.stdout).get("refused") and candidate.is_file()
           and film.read_bytes() == (P / "out/final.mp4").read_bytes() and sidecar.is_file())


refuses_replacement("OVH_VERSIONS=off", "off")
for case in ("mtime", "missing", "malformed", "filtered", "duplicate", "wrong film"):
    record = json.loads(original)
    if case == "mtime":
        os.utime(film, ns=(stamp.st_atime_ns, stamp.st_mtime_ns + 5_000_000_000))
    elif case == "missing":
        index.rename(index.with_suffix(".backup"))
    elif case == "malformed":
        index.write_bytes(b"{")
    else:
        v2 = next(e for e in record["versions"] if e["id"] == "v2")
        if case == "filtered":
            del v2["film"]
        elif case == "duplicate":
            record["versions"].append(v2)
        else:
            v2["film"] = "out/other.mp4"
        index.write_text(json.dumps(record), encoding="utf-8")
    before = index.read_bytes() if index.exists() else None
    preview, actual = cleaning(), cleaning("--yes")
    expect(f"{case}: no renders or older versions listed or moved: {preview[-400:]} {actual[-400:]}",
           "  renders (" not in preview and "  versions (" not in preview and "versions.json" in preview
           and film.is_file() and (P / "out/film.alt.mp4").is_file() and (P / "out/versions/v3/film.mp4").is_file())
    refuses_replacement(case, "on")
    expect(f"{case}: the versions record was not reset", (index.read_bytes() if index.exists() else None) == before)
    index.write_bytes(original)
    os.utime(film, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))

# A and B can also be independent films. The result then describes only B's obligations.
record = json.loads(original)
next(v for v in record["versions"] if v["id"] == "v4").update({"from": None, "made_by": "render"})
index.write_text(json.dumps(record), encoding="utf-8")
independent = versions("audit", str(P), "v1", "v4", "--level", "packets")
expect(f"independent target film: no keeps from A: {statuses(independent)}",
       independent and independent["keeps"] == {"known": True, "why": None, "items": []})
index.write_bytes(original)

a = cleaning("--yes")
st = {e["id"]: V.state(P, e) for e in V.read(P)["versions"]}
expect(f"clean --yes: the held current film and v1 stay; v3 and the render v4 go to the Trash, their record says so: {st} {a[-600:]}",
       (P / "out" / "film.mp4").is_file() and (P / "out" / "versions" / "v1").is_dir() and st == {"v1": "kept", "v2": "current", "v3": "trashed", "v4": "trashed"})
versions("keep", "end", str(P), "k4", "--how", "released", "--said", "开头可以改了", "--by", "person")
a = cleaning()
expect(f"clean, once the keep is released: the current film goes as a render beside the final: {a[-600:]}",
       listed(a, "out/film.mp4") and "out/film.mp4" not in held_line(a))

# ended: kept in the record, no longer held; round-over is refused for a keep for the film; ending again says so
r = versions("keep", "end", str(P), "k1", "--how", "round-over", "--said", "这一轮结束", code=2)
expect("keep end --how round-over on a keep for the film: refused, with how to release it", r and (r.get("error") or {}).get("code") == "refused"
       and "--how released" in r["error"]["message"] and json.loads((P / ".ovh" / "keeps.json").read_text(encoding="utf-8"))["keeps"][0]["ended"] is None)
e = versions("keep", "end", str(P), "k2", "--how", "released", "--said", "公式可以动了", "--by", "person")
expect("keep end: when, how, the words", e and e["keep"]["state"] == "ended" and {k: e["keep"]["ended"][k] for k in ("how", "said", "by")} == {"how": "released", "said": "公式可以动了", "by": "person"})
again = versions("keep", "end", str(P), "k2", "--how", "round-over", "--said", "再结束一次", js=False)
expect("keep end twice: said, the first end stays", again and "had ended already" in again and
       json.loads((P / ".ovh" / "keeps.json").read_text(encoding="utf-8"))["keeps"][1]["ended"]["how"] == "released")
e = versions("keep", "end", str(P), "k3", "--how", "round-over", "--said", "这一轮结束", "--by", "studio")
e2 = versions("keep", "end", str(P), "k3", "--how", "round-over", "--said", "这一轮结束", "--by", "studio")
expect("keep end --how round-over on a keep for the round: ended; the same call again is harmless",
       e and e2 and e["keep"]["ended"]["how"] == "round-over" and e2["keep"]["ended"]["how"] == "round-over")
versions("keep", "add", str(P), "v2", "--track", "sound", "--said", "原声以后都别动")
L1, L2 = versions("keep", "list", str(P)), versions("keep", "list", str(P), "--all")
expect("keep list: open ones; --all: all of them", L1 and L2 and [k["id"] for k in L1["keeps"]] == ["k1", "k5"]
       and [(k["id"], k["state"]) for k in L2["keeps"]] == [("k1", "open"), ("k2", "ended"), ("k3", "ended"), ("k4", "ended"), ("k5", "open")])
Vopen, Sopen = versions(str(P)), status_json()
expect("versions --json and status --json omit ended keeps",
       Vopen and Sopen and [k["id"] for k in (Vopen.get("keeps") or [])] == ["k1", "k5"]
       and (Sopen.get("versions") or {}).get("keeps") == Vopen.get("keeps"))
r = versions("audit", str(P), "v1", "v2", "--span", "1.4-1.6")
expect(f"audit: an ended keep is not held against B: {statuses(r)}", statuses(r) == {"k1": "held", "k5": "held"})

# what pruning does with a held version: OVH_KEEP_VERSIONS=0 trashes none an open keep holds; the film a render or patch
# replaces stays when a keep holds it, whatever the count (into the test's own Trash)
os.environ.update(OVH_KEEP_VERSIONS="0", OVH_TRASH_DIR=str(TRASH))
try:
    said = []
    with V.Locked(P):
        r = V.read(P)
        V.prune(P, r, "out/film.mp4", said)
        V.write(P, r)
    st = {e["id"]: V.state(P, e) for e in V.read(P)["versions"]}
    expect(f"prune with OVH_KEEP_VERSIONS=0: v1 stays (held): {st} {said}", st["v1"] == "kept")
    said = []
    with V.Locked(P):
        r = V.read(P)
        V.make_room(P, r, next(e for e in r["versions"] if e["id"] == "v2"), said)
        V.write(P, r)
    st = {e["id"]: V.state(P, e) for e in V.read(P)["versions"]}
    expect(f"the film replaced, held by a keep, stays though OVH_KEEP_VERSIONS is 0: {st} {said}",
           st["v2"] == "kept" and any("stays in the project" in x and "k5" in x for x in said))
finally:
    for k in ("OVH_KEEP_VERSIONS", "OVH_TRASH_DIR"):
        os.environ.pop(k, None)

# failures: their codes and exits
for args, code, err in ((("keep", "add", str(P), "v9", "--track", "sound", "--said", "x"), 1, "not_found"),
                        (("keep", "add", str(P), "v1", "--track", "picture", "--said", "x"), 2, "usage"),
                        (("keep", "add", str(P), "v1", "--track", "picture", "--seconds", "5-6", "--said", "x"), 2, "usage"),
                        (("keep", "add", str(P), "v1", "--track", "picture", "--seconds", "0.0001-0.0002", "--said", "x"), 2, "usage"),
                        (("keep", "add", str(P), "v1", "--track", "video", "--said", "x"), 2, "usage"),
                        (("keep", "add", str(P), "v1", "--track", "sound", "--said", " "), 2, "usage"),
                        (("keep", "add", str(P), "v1", "--track", "sound", "--said", "x", "--how", "released"), 2, "usage"),
                        (("keep", "end", str(P), "k9", "--how", "released", "--said", "x"), 1, "not_found"),
                        (("keep", "end", str(P), "k1", "--how", "later", "--said", "x"), 2, "usage"),
                        (("keep", "list"), 2, "usage")):
    r = versions(*args, code=code)
    if r is not None:
        expect(f"versions {' '.join(args[:2])} …: error code {err}", (r.get("error") or {}).get("code") == err)
r = versions("keep", "add", str(P), "v3", "--track", "picture", "--seconds", "1-2", "--said", "x", code=1)
expect("keep add: a version in the Trash has nothing to keep (not_found)", r and "trashed" in (r.get("error") or {}).get("message", ""))

# a record that is not whole: a keep with no version. Nothing that changes things goes on; audit compares, and says it cannot tell
f = P / ".ovh" / "keeps.json"
whole = f.read_text(encoding="utf-8")
broken = json.loads(whole)
del broken["keeps"][0]["version"]
f.write_text(json.dumps(broken, ensure_ascii=False), encoding="utf-8")
for args in (("keep", "list", str(P)), ("keep", "add", str(P), "v1", "--track", "sound", "--said", "x"), ("keep", "end", str(P), "k1", "--how", "released", "--said", "x")):
    r = versions(*args, code=2)
    expect(f"a keep with no version: versions {args[0]} {args[1]} refuses (invalid), says what to mend: {r}", r and (r.get("error") or {}).get("code") == "invalid"
           and "k1 has no version" in r["error"]["message"])
expect("a record that is not whole is left as it is", json.loads(f.read_text(encoding="utf-8")) == broken)
r = versions("audit", str(P), "v1", "v2")
expect(f"a keep with no version: audit compares the cuts, and says which keeps hold cannot be told: {r and r['keeps']}",
       r and r["picture"] and r["keeps"]["known"] is False and "k1 has no version" in r["keeps"]["why"])
r = run([sys.executable, str(ROOT / "tools" / "keeps.py"), "_for", str(P), str(P / "out" / "film.mp4")], code=2)
expect("a keep with no version: patch's question is refused, saying why", r and "k1 has no version" in r.stderr)
L = versions(str(P))
Sbad = status_json()
go, note = clean.versions_to_go(P, 0, [])
held, hnote = clean.held_files(P)
expect(f"a keep with no version: versions still lists, keeps is null, clean takes nothing from out/versions and no render: {note} {hnote}",
       L and len(L["versions"]) == 4 and L["keeps"] is None and Sbad and (Sbad.get("versions") or {}).get("keeps") is None
       and go == [] and "keeps.json" in (note or "") and held is None and "keeps.json" in (hnote or ""))
a = cleaning()
expect(f"a keep with no version: clean lists no render and no version, and says why: {a[-600:]}", "  renders (" not in a and "  versions (" not in a and "k1 has no version" in a)
said = []
with V.Locked(P):
    r = V.read(P)
    V.prune(P, r, "out/film.mp4", said)
expect(f"a keeps record that cannot be read: pruning takes nothing and says why: {said}", any("keeps.json" in x for x in said))
f.write_text("{not json", encoding="utf-8")
r = versions("keep", "list", str(P), code=2)
expect("a keeps record that is not JSON: invalid", r and (r.get("error") or {}).get("code") == "invalid")
Ljson, Sjson = versions(str(P)), status_json()
expect("a keeps record that is not JSON: versions and status still list with keeps: null",
       Ljson and Ljson["keeps"] is None and Sjson and (Sjson.get("versions") or {}).get("keeps") is None)
f.write_text(whole, encoding="utf-8")
# Two unrelated films can have identical size and time. Make real save-as commits, then break only the middle
# entry. The first cut stays held throughout. A patch checks its source and audit checks the target independently.
with tempfile.TemporaryDirectory(dir=P.parent) as folder, patch.dict(os.environ, OVH_TRASH_DIR=str(TRASH),
                                                                    OVH_KEEP_VERSIONS="0", OVH_VERSIONS="on"):
    proj = Path(folder).resolve()
    (proj / "BRIEF.md").write_text("# Test\n", encoding="utf-8")
    out = proj / "out"
    out.mkdir()
    base, other, mid, last = (out / (x + ".mp4") for x in ("base", "other", "mid", "last"))

    def save(dest, src=None, stamp=1720212121, expect_src=None):
        tmp = proj / "next.mp4"
        shutil.copyfile(P / "out/final.mp4", tmp)
        os.utime(tmp, (stamp, stamp))
        job = {"film": str(dest), "new": str(tmp), "made_by": "render"}
        if src:
            size, mtime = expect_src or V.identity(src)
            job.update(source=str(src), expect={"size": size, "mtime": mtime},
                       made_by="patch", changed={"drawn": [[1, 2]]})
        return V.commit(job)

    def held_at(film):
        ks, note = K.for_film(proj, film)
        return [k["id"] for k in ks], note

    save(base)
    K.add(proj, "v1", "picture", [0, 0.3], "film", "开头别动", "person")
    save(other)
    a = save(mid, base)
    b = save(last, mid)
    expect(f"same size and mtime: follow the named source, not an unrelated film: {a}, {b}",
           a["from"] == "v1" and b["from"] == "v3" and held_at(last) == (["k1"], None) and held_at(other) == ([], None))
    history = V.read(proj)
    del history["versions"][0]["from"]   # older entries may have no parent field
    history["versions"][2].update(state="trashed", file=None)
    V.write(proj, history)
    expect("a trashed intermediate and old root still join two cuts", held_at(last) == (["k1"], None))
    for fault in ("missing", "duplicate", "loop", "invalid"):
        rec = V.read(proj)
        if fault == "missing":
            del rec["versions"][2]
        elif fault == "duplicate":
            rec["versions"].append(rec["versions"][2])
        else:
            rec["versions"][2]["from"] = "v4" if fault == "loop" else []
        V.write(proj, rec)
        ids, note = held_at(last)
        expect(f"{fault} parent: protect the cut and leave an unrelated film alone: {ids}, {note}",
               ids == ["k1"] and note and "versions.json" in note and held_at(other) == ([], None))
        check = versions("audit", str(proj), "v1", "v4", "--level", "packets")
        expect(f"{fault} parent: audit reports uncertainty and still compares the cuts",
               check and not check["keeps"]["known"] and "versions.json" in check["keeps"]["why"] and check["picture"])
        V.write(proj, history)

    # The disk decides whether the second spelling aliases the first or names a different film.
    alias = out / "BASE.MP4"
    if alias.exists():
        check = versions("audit", str(proj), "v2", str(alias), "--level", "packets")
        expect("case alias: patch and audit both see v1", held_at(alias) == (["k1"], None)
               and check and check["b"]["version"] == "v1" and statuses(check) == {"k1": "held"})
        with patch.dict(os.environ, OVH_VERSIONS="off"):
            try:
                save(alias, stamp=1720212130)
                bad.append("case alias: OVH_VERSIONS=off must not replace v1")
            except V.Refused:
                pass
    else:
        a = save(alias)
        expect("case-sensitive disk: a separate film is independent", a["from"] is None and held_at(alias) == ([], None))
        alias = base
    before = V.identity(base)
    V.sidecar_of(base).write_text("{}", encoding="utf-8")
    a = save(alias, stamp=1720212130)
    kept = out / "versions/v1/base.mp4"
    expect("replacing through either spelling keeps the original and its sidecar, even with retention at 0",
           a["from"] == "v1" and kept.is_file() and V.sidecar_of(kept).is_file() and V.identity(kept) == before)
    if (out / "VERSIONS").exists():
        try:
            save(out / "VERSIONS/v1/base.mp4", stamp=1720212135)
            bad.append("case alias of the version store: must refuse to overwrite v1")
        except V.Refused:
            pass
    save(out / "another.mp4")   # same size and time as v1, recorded later
    a = save(out / "old.mp4", kept)
    b = save(out / "moved.mp4", base, expect_src=before)
    expect("patch from the store, or a film moved there while patch ran: both keep v1's lineage",
           a["from"] == "v1" and b["from"] == "v1")

    os.utime(base, (1720212140, 1720212140))   # deliberate external edit: keep by path, even via the alternate spelling
    a = save(out / "adopted.mp4", alias)
    expect("after external edit: patch and found version inherit the same film's keeps",
           held_at(alias) == (["k1"], None) and held_at(out / "adopted.mp4") == (["k1"], None))
    read = V.identity(base)
    save(base, stamp=1720212150)
    b = save(out / "trashed.mp4", base, expect_src=read)
    expect("a source trashed during the patch: the record still names it", b["from"] == a["from"])
    read = V.identity(base)
    save(base, stamp=1720212150)
    save(base, stamp=1720212160)
    index = V.store(proj) / V.RECORD
    intact = index.read_bytes(), V.identity(other)
    try:
        save(other, base, stamp=1720212170, expect_src=read)
        bad.append("two matching earlier versions of the held film: do not guess or lose a keep")
    except V.Refused:
        expect("ambiguous source: stop before displacing the destination or changing versions",
               intact == (index.read_bytes(), V.identity(other)) and (proj / "next.mp4").is_file())

print("\n".join(bad) if bad else "ok")
sys.exit(1 if bad else 0)
