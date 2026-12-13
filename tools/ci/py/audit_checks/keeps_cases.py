"""bin/vh versions keep on the cuts make_cuts.py made: added, listed, held against each cut by bin/vh versions audit (held,
held_close, broken, unverified), the versions they hold kept out of pruning and bin/vh clean, ended, and the failures. Prints
"ok", or a line for each thing that is not as it should be.

usage: python3 keeps_cases.py <project>
"""
import json, os, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
P = Path(sys.argv[1])
bad = []


def versions(*args, code=0, js=True):
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "versions.py"), *args] + (["--json"] if js else []), capture_output=True, text=True)
    if r.returncode != code:
        bad.append(f"versions {' '.join(args)}: exit {r.returncode}, not {code}: {(r.stderr or r.stdout)[-400:]}")
        return None
    return json.loads(r.stdout) if js else r.stdout


def expect(name, cond):
    if not cond:
        bad.append(name)


def statuses(r):
    return {k["id"]: k["status"] for k in (r or {}).get("keeps") or []}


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

# held against the cuts
r = versions("audit", str(P), "v1", "v2", "--span", "1.4-1.6")
k2r = next((k for k in (r or {}).get("keeps") or [] if k["id"] == "k2"), None)
expect(f"audit v1 v2: k1 held (by its packets), k2 broken where the patch changed it, k3 held: {statuses(r)}",
       statuses(r) == {"k1": "held", "k2": "broken", "k3": "held"} and k2r and [g["kind"] for g in k2r["regions"]] == ["changed"])
r = versions("audit", str(P), "v1", "cuts/reencoded.mp4")
expect(f"audit v1 reencoded: the sound held, encoded again: {statuses(r)}", statuses(r) == {"k1": "held", "k2": "held", "k3": "held_close"})
r = versions("audit", str(P), "v1", "cuts/moved.mp4")
k3r = next((k for k in (r or {}).get("keeps") or [] if k["id"] == "k3"), {})
expect(f"audit v1 moved: the sound broken, moved: {statuses(r)}", statuses(r).get("k3") == "broken" and [g["kind"] for g in k3r.get("regions") or []] == ["moved"])
r = versions("audit", str(P), "v1", "cuts/longer.mp4")
expect(f"audit v1 longer: the keeps cannot be told: {statuses(r)}", set(statuses(r).values()) == {"unverified"})
r = versions("audit", str(P), "v1", "v2", "--level", "packets")
expect(f"audit --level packets: k2 not decoded, so not told: {statuses(r)}", statuses(r) == {"k1": "held", "k2": "unverified", "k3": "held"})
r = versions("audit", str(P), "v1", "v2", "--span", "1.4-1.6", js=False)
expect("audit, the lines: each keep and how it fares", r and "keep k2 (v1's picture 1.40–1.60 s, “公式这里先别动”): broken: 1.40–1.60 s changed" in r and "keep k3 (v1's sound, “老师的声音别动”): held" in r)

# the versions they hold: listed, kept out of pruning and bin/vh clean
L = versions(str(P))
expect("versions: v1 held by k1–k3, the others by none", L and {v["id"]: v.get("held_by") for v in L["versions"]} == {"v1": ["k1", "k2", "k3"], "v2": None, "v3": None})
import clean, versions as V
go, _ = clean.versions_to_go(P, 0, [])
expect(f"clean: v3 may go, v1 stays (held): {[q.name for q in go]}", [q.name for q in go] == ["v3"])

# ended: kept in the record, no longer held; ending again says so; list --all shows it
e = versions("keep", "end", str(P), "k2", "--how", "released", "--said", "公式可以动了", "--by", "person")
expect("keep end: when, how, the words", e and e["keep"]["state"] == "ended" and {k: e["keep"]["ended"][k] for k in ("how", "said", "by")} == {"how": "released", "said": "公式可以动了", "by": "person"})
again = versions("keep", "end", str(P), "k2", "--how", "round-over", "--said", "再结束一次", js=False)
expect("keep end twice: said, the first end stays", again and "had ended already" in again and
       json.loads((P / ".ovh" / "keeps.json").read_text(encoding="utf-8"))["keeps"][1]["ended"]["how"] == "released")
L1, L2 = versions("keep", "list", str(P)), versions("keep", "list", str(P), "--all")
expect("keep list: open ones; --all: all three, k2 ended", L1 and L2 and [k["id"] for k in L1["keeps"]] == ["k1", "k3"]
       and [(k["id"], k["state"]) for k in L2["keeps"]] == [("k1", "open"), ("k2", "ended"), ("k3", "open")])
r = versions("audit", str(P), "v1", "v2", "--span", "1.4-1.6")
expect("audit: an ended keep is not held against B", statuses(r) == {"k1": "held", "k3": "held"})
for kid in ("k1", "k3"):
    versions("keep", "end", str(P), kid, "--how", "round-over", "--said", "这一轮结束")
go, _ = clean.versions_to_go(P, 0, [])
expect(f"clean: with every keep ended, v1 may go too: {[q.name for q in go]}", [q.name for q in go] == ["v1", "v3"])

# what pruning does with a held version: OVH_KEEP_VERSIONS=0 trashes the kept versions of a film but the held one; the film
# a render or patch replaces stays when a keep holds it, whatever the count (into the test's own Trash)
versions("keep", "add", str(P), "v1", "--track", "sound", "--said", "原声以后都别动")
versions("keep", "add", str(P), "v2", "--track", "picture", "--seconds", "0-1", "--said", "开头以后都别动")
os.environ.update(OVH_KEEP_VERSIONS="0", OVH_TRASH_DIR=str(P.parent / "trash"))
try:
    said = []
    with V.Locked(P):
        r = V.read(P)
        V.prune(P, r, "out/film.mp4", said)
        V.write(P, r)
    st = {e["id"]: V.state(P, e) for e in V.read(P)["versions"]}
    expect(f"prune with OVH_KEEP_VERSIONS=0: v3 to the Trash, v1 stays (held): {st} {said}", (st["v1"], st["v3"]) == ("kept", "trashed"))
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
(P / ".ovh" / "keeps.json").write_text("{not json", encoding="utf-8")
for args in (("keep", "list", str(P)), ("audit", str(P), "v1", "v2")):
    r = versions(*args, code=2)
    expect(f"a keeps record that cannot be read: versions {args[0]} {args[1]} says so (invalid)", r and (r.get("error") or {}).get("code") == "invalid")
L = versions(str(P))
go, note = clean.versions_to_go(P, 0, [])
expect("a keeps record that cannot be read: versions still lists, clean takes nothing from out/versions",
       L and len(L["versions"]) == 3 and go == [] and "keeps.json" in (note or ""))
said = []
with V.Locked(P):
    r = V.read(P)
    V.prune(P, r, "out/film.mp4", said)
expect(f"a keeps record that cannot be read: pruning takes nothing and says why: {said}", any("keeps.json" in x for x in said))
print("\n".join(bad) if bad else "ok")
sys.exit(1 if bad else 0)
