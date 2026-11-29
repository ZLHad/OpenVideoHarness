# shellcheck shell=bash

resolved_checks() {   # bin/vh timeline --resolved: an edit list (its build's record, and resolved in memory with none), shots.json, a page's own shots
  # from a render's record, parts missing, a template's example; the frames against the rule; nothing written, nothing logged; timeline's
  # own arguments as they were
  local t p a b rc c
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); t=$(cd "$t" && pwd -P)
  # an edit list, with narration, captions and beats
  p="$t/e"; mkdir -p "$p/audio"; printf '# BRIEF\n- Effort: quick\n' > "$p/BRIEF.md"
  cat > "$p/edit.json" <<'EOF'
{"v": 1, "fps": 30, "size": [320, 180], "refs": {"timeline": "audio/timeline.zh.json"}, "sources": {"black": {"color": "#000000"}, "white": {"color": "#ffffff"}},
 "tracks": [{"id": "V1", "entries": [{"id": "S01", "src": "black", "end": "@l1>", "segment": "一", "reads": "黑"}, {"id": "S02", "src": "white", "dur": 1.5}, {"id": "S03", "src": null, "dur": 0.5, "unsure": "还没画"}]}],
 "chapters": [{"t": 0, "title": "开头"}, {"t": "@|S02", "title": "后面"}]}
EOF
  printf '%s' '{"provider": "test", "lang": "zh", "duration": 3.1, "segments": [{"id": "l1", "start": 0, "end": 1.0333, "text": "第一句", "words": [{"w": "第一", "start": 0, "end": 0.5}, {"w": "句", "start": 0.5, "end": 1.0}]}, {"id": "l2", "start": 1.5, "end": 2.9, "text": "第二句"}]}' > "$p/audio/timeline.zh.json"
  printf '%s' '[{"id": "c1", "start": 0, "end": 1.0333, "zh": ["第一句"], "words": []}, {"id": "c2", "start": 1.5, "end": 2.9, "zh": ["第二句"], "en": ["two"]}]' > "$p/audio/captions.json"
  printf '%s' '{"bpm": 120, "offset": 0, "beats": [0, 0.5, 1.0, 1.5, 2.0], "downbeats": [0, 2.0], "duration": 3}' > "$p/audio/song.beats.json"
  find "$p" -type f | sort > "$t/before"
  a=$(vh timeline "$p" --resolved --json 2>&1); rc=$?
  find "$p" -type f | sort > "$t/after"
  vh edit build "$p" >/dev/null 2>&1
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["note"] = "from the record"; d["entries"][0]["label"] = "from the record"; json.dump(d, open(f, "w"))' "$p/out/edit.resolved.json"
  b=$(vh timeline "$p" --resolved --json --words 2>&1); c=$?
  if [ $rc = 0 ] && [ $c = 0 ] && cmp -s "$t/before" "$t/after" && python3 - "$a" "$b" "$p" <<'PY'
import hashlib, json, sys
a, b, p = json.loads(sys.argv[1]), json.loads(sys.argv[2]), sys.argv[3]
sha = lambda f: hashlib.sha256(open(f, "rb").read()).hexdigest()   # noqa: E731
ok = a["version"] == 1 and a["fps"] == 30 and a["fps_from"] == "edit.json" and a["frames"] == 91 and a["duration_from"] == "edit.json" and a["shots_from"] == "edit.json" and a["size"] == [320, 180]
s = a["shots"]
ok = ok and [x["id"] for x in s] == ["S01", "S02", "S03"] and s[0]["end_frame"] == s[1]["start_frame"] == 31 and s[1]["end_frame"] == 76 and s[0]["start"] == 0 and s[0]["segment"] == "一" and s[2]["kind"] == "slate"
n = a["narration"]
ok = ok and [x["id"] for x in n] == ["l1", "l2"] and n[0]["end_frame"] == 31 and n[0]["word_count"] == 2 and "words" not in n[0] and n[1]["start_frame"] == 45 and n[1]["end_frame"] == 87 and n[0]["text"] == "第一句"
c = a["captions"]
ok = ok and [x["id"] for x in c] == ["c1", "c2"] and c[1]["start_frame"] == 45 and c[1]["en"] == ["two"] and "words" not in c[0]
bt = a["beats"]
ok = ok and [x["frame"] for x in bt] == [0, 15, 30, 45, 60] and [x["downbeat"] for x in bt] == [True, False, False, False, True] and a["bpm"] == 120
ok = ok and a["chapters"] == [{"t": 0, "frame": 0, "title": "开头"}, {"t": s[1]["start"], "frame": 31, "title": "后面"}]
want = {"shots": "edit.json", "narration": "audio/timeline.zh.json", "captions": "audio/captions.json", "beats": "audio/song.beats.json"}
ok = ok and {k: v["path"] for k, v in a["sources"].items()} == want and all(v["sha256"] == sha(f"{p}/{v['path']}") for v in a["sources"].values()) and a["missing"] == []
ok = ok and b["shots"][0].get("label") == "from the record" and b["narration"][0]["words"] == [{"w": "第一", "start": 0, "end": 0.5}, {"w": "句", "start": 0.5, "end": 1.0}]
sys.exit(0 if ok else 1)
PY
  then ok "timeline --resolved on an edit list: shots, narration, captions and beats in seconds and frames, with each source's sha256; it takes bin/vh edit build's record while that is of this edit.json, the same code in memory with none; it writes nothing"
  else bad "timeline --resolved on an edit list (exit $rc, $c): $(printf '%s' "$a" | tail -c 500)"; fi
  # the shots inside an edit list's entries, as the film's render kept them (<entry>.<shot>, film seconds): each entry carries its own,
  # cut to it; a render of another edit.json gives none, and says so
  mkdir -p "$p/out"; printf 'x' > "$p/out/final.mp4"
  python3 - "$p" <<'PY'
import hashlib, json, sys
p = sys.argv[1]; sha = hashlib.sha256(open(f"{p}/edit.json", "rb").read()).hexdigest()
shots = [{"id": "S01", "start": 0, "end": 1.0333, "kind": "color"}, {"id": "S01.A", "start": 0, "end": 0.4, "kind": "shot"}, {"id": "S01.B", "start": 0.4, "end": 1.5, "kind": "shot"},
         {"id": "S02", "start": 1.0333, "end": 2.5333, "kind": "color"}]
json.dump({"fps": 30, "frames": 91, "edit": {"path": "edit.json", "sha256": sha}, "shots": shots}, open(f"{p}/out/final.mp4.render.json", "w"))
PY
  a=$(vh timeline "$p" --resolved --json 2>&1); rc=$?
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["edit"]["sha256"] = "0" * 64; json.dump(d, open(f, "w"))' "$p/out/final.mp4.render.json"
  b=$(vh timeline "$p" --resolved --json 2>&1); c=$?
  rm -f "$p/out/final.mp4" "$p/out/final.mp4.render.json"
  if [ "$rc:$c" = 0:0 ] && python3 - "$a" "$b" <<'PY'
import json, sys
a, b = json.loads(sys.argv[1]), json.loads(sys.argv[2])
s = a["shots"]
ok = [x["id"] for x in s] == ["S01", "S02", "S03"] and "inner" not in s[1] and "inner" not in s[2]
ok = ok and [(x["id"], x["start"], x["start_frame"], x["end_frame"]) for x in s[0]["inner"]] == [("S01.A", 0, 0, 12), ("S01.B", 0.4, 12, 31)] and s[0]["inner"][1]["end"] == s[0]["end"]
ok = ok and not any("inner" in x for x in b["shots"]) and any("another edit.json" in m["why"] for m in b["missing"]) and not a["missing"]
sys.exit(0 if ok else 1)
PY
  then ok "timeline --resolved on an edit list: each entry carries the shots inside it as its film's render kept them, cut to the entry; a render of another edit.json gives none, said"
  else bad "timeline --resolved, the shots inside an edit list's entries (exit $rc, $c): $(printf '%s' "$a" | tail -c 600)"; fi
  # a record of another edit.json is not taken; one that does not resolve is said, and the rest is there
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["fps"] = 30; d["tracks"][0]["entries"][1]["dur"] = 2; json.dump(d, open(f, "w"))' "$p/edit.json"
  a=$(vh timeline "$p" --resolved --json 2>&1 | python3 -c 'import json, sys; d = json.load(sys.stdin); print(d["shots"][1]["end_frame"], d["shots"][0].get("label"))' 2>&1)
  printf 'not json' > "$p/edit.json"
  b=$(vh timeline "$p" --resolved --json 2>&1); rc=$?
  if [ "$a" = "91 None" ] && [ $rc = 0 ] && python3 - "$b" <<'PY'
import json, sys
d = json.loads(sys.argv[1])
sys.exit(0 if d["shots"] == [] and d["missing"][0]["part"] == "shots" and "does not resolve" in d["missing"][0]["why"] and len(d["narration"]) == 2 and d["fps_from"] in ("BRIEF.md", "the default") else 1)
PY
  then ok "timeline --resolved: a build's record of another edit.json is not taken; an edit.json that does not resolve is said, and the other parts are there"
  else bad "timeline --resolved, a changed or broken edit.json: '$a', exit $rc: $(printf '%s' "$b" | tail -c 400)"; fi
  # shots.json, the frame rate from the BRIEF, the language asked for
  p="$t/s"; mkdir -p "$p/audio"; printf '# BRIEF\n- Output: 1080x1920, 25 fps, 10 s\n' > "$p/BRIEF.md"
  printf '%s' '{"shots": [{"id": "A", "start": 0, "end": 2.5, "reads": ["一"], "segment": "x"}, {"id": "B", "start": 2.5, "end": 4}]}' > "$p/shots.json"
  printf '%s' '{"provider": "t", "lang": "en", "duration": 1, "segments": [{"id": "e1", "start": 0, "end": 1, "text": "one"}]}' > "$p/audio/timeline.en.json"
  a=$(vh timeline "$p" --resolved en --json 2>&1); rc=$?
  b=$(vh timeline "$p" --resolved zh --json 2>&1); c=$?
  if [ "$rc:$c" = 0:0 ] && python3 - "$a" "$b" <<'PY'
import json, sys
a, b = json.loads(sys.argv[1]), json.loads(sys.argv[2])
ok = a["fps"] == 25 and a["fps_from"] == "BRIEF.md" and a["shots_from"] == "shots.json" and [x["start_frame"] for x in a["shots"]] == [0, 63] and a["shots"][1]["end_frame"] == 100 and a["frames"] == 100 and a["duration"] == 4 and a["duration_from"] == "the last end"
ok = ok and a["narration"][0]["text"] == "one" and a["sources"]["narration"]["path"] == "audio/timeline.en.json" and b["narration"] == [] and {m["part"] for m in a["missing"]} == {"captions", "beats"} and {m["part"] for m in b["missing"]} == {"narration", "captions", "beats"}
sys.exit(0 if ok else 1)
PY
  then ok "timeline --resolved on shots.json: seconds and frames at the BRIEF's rate (a boundary as the repo counts it), the language asked for, what is missing said"
  else bad "timeline --resolved on shots.json (exit $rc, $c): $(printf '%s' "$a$b" | tail -c 500)"; fi
  # a page with neither: its film's .render.json, from the film's own first frame; with no film, said; the template's example is no take
  p="$t/g"; mkdir -p "$p/out" "$p/audio"; printf '# BRIEF\n' > "$p/BRIEF.md"; : > "$p/film.html"
  printf '%s' '{"provider": "example", "segments": [{"id": "x", "start": 0, "end": 1, "text": "示例"}]}' > "$p/audio/timeline.zh.json"
  a=$(vh timeline "$p" --resolved --json 2>&1); rc=$?
  : > "$p/out/film.mp4"
  printf '%s' '{"version": 1, "fps": 30, "frames": 60, "first_frame": 30, "shots": [{"id": "P1", "start": 1, "end": 2, "segment": "s"}, {"id": "P2", "start": 2, "end": 3}]}' > "$p/out/film.mp4.render.json"
  b=$(vh timeline "$p" --resolved --json 2>&1); c=$?
  if [ "$rc:$c" = 0:0 ] && python3 - "$a" "$b" <<'PY'
import json, sys
a, b = json.loads(sys.argv[1]), json.loads(sys.argv[2])
why = {m["part"]: m["why"] for m in a["missing"]}
ok = a["shots"] == [] and "browser" in why["shots"] and "example" in why["narration"] and "narration" not in a["sources"] and a["fps"] == 30 and a["fps_from"] == "the default"
ok = ok and b["shots_from"] == "out/film.mp4.render.json" and [(x["id"], x["start"], x["start_frame"], x["end_frame"]) for x in b["shots"]] == [("P1", 0, 0, 30), ("P2", 1, 30, 60)] and b["frames"] == 60 and b["duration"] == 2 and b["sources"]["shots"]["path"] == "out/film.mp4.render.json"
sys.exit(0 if ok else 1)
PY
  then ok "timeline --resolved on a page: its own shots from its film's .render.json, with no browser; with no film that is said; the template's example is no take"
  else bad "timeline --resolved on a page (exit $rc, $c): $(printf '%s' "$a$b" | tail -c 600)"; fi
  # the record and the edit list agree after the narration is taken again; the table's other fields; a film that is a part; chapters from a render's record; what cannot be read
  a=$(python3 - "$VH_BASH" "$ROOT" "$t" <<'PY' 2>&1
import json, os, shutil, subprocess, sys
sh, root, t = sys.argv[1:]
sys.path.insert(0, f"{root}/tools")
import schemalite
sch = schemalite.load(f"{root}/tools/schemas/output/timeline.schema.json")
bad = []
def V(*a):
    return subprocess.run([sh, f"{root}/bin/vh", *a], capture_output=True, text=True, stdin=subprocess.DEVNULL)
def strict(text):
    def no(c):
        raise ValueError(f"{c} in the JSON")
    return json.loads(text, parse_constant=no)
def R(p, *a):
    r = V("timeline", p, "--resolved", *a, "--json")
    try:
        d = strict(r.stdout)
    except ValueError as e:
        bad.append(f"{os.path.basename(p)}: exit {r.returncode}, not JSON ({e}): {r.stdout[:120]!r} {r.stderr[-300:]}")
        return {"shots": [], "missing": [], "chapters": [], "narration": [], "captions": [], "beats": [], "frames": None, "duration": None}
    if r.returncode != 0 or "Traceback" in r.stderr:
        bad.append(f"{os.path.basename(p)}: exit {r.returncode}: {r.stderr[-300:]}")
    bad.extend(f"{os.path.basename(p)}: {x}" for x in schemalite.problems(sch, d)[:3])
    return d
def W(p, text):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb" if isinstance(text, bytes) else "w", **({} if isinstance(text, bytes) else {"encoding": "utf-8"})) as o:
        o.write(text if isinstance(text, (str, bytes)) else json.dumps(text, ensure_ascii=False))
def mk(n, brief="# BRIEF\n- Output: 1920x1080, 30 fps\n"):
    p = f"{t}/x/{n}"
    W(f"{p}/BRIEF.md", brief)
    return p
# a cue-timed edit list, its narration taken again after the build: the same frames as bin/vh edit list
p = mk("cue")
tl = lambda e: {"provider": "x", "lang": "zh", "duration": e, "segments": [{"id": "l1", "start": 0, "end": e, "text": "一", "words": []}, {"id": "l2", "start": e, "end": e + 1, "text": "二", "words": []}]}
W(f"{p}/audio/timeline.zh.json", tl(2.0))
W(f"{p}/edit.json", {"v": 1, "fps": 30, "size": [320, 180], "refs": {"timeline": "audio/timeline.zh.json"}, "sources": {"k": {"color": "#000000"}, "w": {"color": "#ffffff"}}, "tracks": [{"id": "V1", "entries": [{"id": "S01", "src": "k", "end": "@l1>"}, {"id": "S02", "src": "w", "dur": 1}]}]})
b = json.loads(V("edit", "build", p, "--json").stdout)
W(f"{p}/audio/timeline.zh.json", tl(4.0))
l = json.loads(V("edit", "list", p, "--json").stdout)
d = R(p)
if not (b["frames"] == 90 and l["frames"] == 150 and d["frames"] == 150 and [(x["id"], x["start_frame"], x["end_frame"]) for x in d["shots"]] == [("S01", 0, 120), ("S02", 120, 150)]):
    bad.append(f"the narration taken again: build {b['frames']}, list {l['frames']}, resolved {d['frames']}, {d['shots'][:2]}")
# shots.json: the table's other fields, as written
p = mk("fields")
W(f"{p}/shots.json", {"shots": [{"id": "A", "t0": 0, "t1": 2, "vo": "一句", "caption": "字幕", "transition": {"type": "cut"}, "segment": "x"}, {"id": "B", "start": 2, "end": 3}]})
d = R(p)
r = d["shots"][0] if d["shots"] else {}
if not (r.get("vo") == "一句" and r.get("caption") == "字幕" and r.get("transition") == {"type": "cut"} and r.get("start") == 0 and r.get("end") == 2 and r.get("end_frame") == 60 and "t0" not in r and d["shots"][1].get("vo") is None):
    bad.append(f"the table's other fields: {r}")
# a film rendered as a part: its shots and chapters from its first frame, cut to what it holds; its other fields; with a table of the whole film, the table's length
p = mk("part")
W(f"{p}/film.html", "x"); W(f"{p}/out/final.mp4", "x")
W(f"{p}/out/final.mp4.render.json", {"version": 1, "fps": 30, "frames": 30, "first_frame": 60, "shots": [{"id": "a", "start": 0, "end": 2}, {"id": "b", "start": 1.5, "end": 2.5, "vo": "这一句", "at": 2.25}, {"id": "c", "start": 2.5, "end": 5}, {"id": "d", "start": 5, "end": 6}],
                                    "chapters": [{"t": 0, "title": "before"}, {"t": 2.5, "title": "in it"}, {"t": 4, "title": "after"}]})
d = R(p)
if not ([(x["id"], x["start"], x["end"], x["start_frame"], x["end_frame"]) for x in d["shots"]] == [("b", 0.0, 0.5, 0, 15), ("c", 0.5, 1.0, 15, 30)] and d["shots"][0].get("vo") == "这一句" and d["shots"][0].get("at") == 0.25 and d["frames"] == 30
        and d["chapters"] == [{"t": 0.5, "frame": 15, "title": "in it"}]):
    bad.append(f"a film that is a part: {d['shots']}, {d['chapters']}, {d['frames']}")
W(f"{p}/shots.json", {"shots": [{"id": "A", "start": 0, "end": 10}]})
d = R(p)
if not (d["frames"] == 300 and d["duration_from"] == "the last end" and d["shots"][0]["end_frame"] == 300):
    bad.append(f"a part, and a table of the whole film: {d['frames']}, {d['duration_from']}, {d['shots']}")
os.remove(f"{p}/shots.json"); os.remove(f"{p}/out/final.mp4"); os.remove(f"{p}/out/final.mp4.render.json")
d = R(p)
if "chapters" not in {m["part"] for m in d["missing"]}:
    bad.append(f"a page with no record says so of its chapters: {d['missing']}")
# whatever cannot be read is a row of missing and exit 0, the other parts there: no permission, not UTF-8, not JSON, NaN
good = {"shots.json": {"shots": [{"id": "A", "start": 0, "end": 1}, {"id": "B", "start": 1, "end": 2}]}, "audio/timeline.zh.json": {"provider": "t", "lang": "zh", "segments": [{"id": "l1", "start": 0, "end": 1, "text": "一"}, {"id": "l2", "start": 1, "end": 2, "text": "二"}]},
        "audio/captions.json": [{"id": "c1", "start": 0, "end": 1, "zh": ["一"]}, {"id": "c2", "start": 1, "end": 2, "zh": ["二"]}], "audio/song.beats.json": {"bpm": 120, "beats": [0, 0.5, 1], "downbeats": [0]}}
part = {"shots.json": "shots", "audio/timeline.zh.json": "narration", "audio/captions.json": "captions", "audio/song.beats.json": "beats"}
nan = {"shots.json": '{"shots": [{"id": "A", "start": NaN, "end": 1}, {"id": "B", "start": 1, "end": Infinity}, {"id": "C", "start": 2, "end": 3}]}', "audio/timeline.zh.json": '{"provider": "t", "segments": [{"id": "l1", "start": NaN, "end": 1, "text": "一"}, {"id": "l2", "start": 1, "end": 2, "text": "二"}]}',
       "audio/captions.json": '[{"id": "c1", "start": 0, "end": NaN}, {"id": "c2", "start": 1, "end": 2}]', "audio/song.beats.json": '{"bpm": NaN, "beats": [0, NaN, 1], "downbeats": [NaN, 0]}'}
n = 0
for rel, name in part.items():
    for how, text in (("not UTF-8", b"\xff\xfe{\"a\": 1}"), ("not JSON", "not json"), ("a list where an object goes", "[1, 2]"), ("NaN", nan[rel]), ("no permission", None)):
        if how == "no permission" and os.geteuid() == 0:
            continue
        n += 1
        p = mk(f"bad{n}")
        for k, v in good.items():
            W(f"{p}/{k}", v)
        if how == "no permission":
            os.chmod(f"{p}/{rel}", 0)
        else:
            W(f"{p}/{rel}", text)
        d = R(p)
        if how == "no permission":
            os.chmod(f"{p}/{rel}", 0o644)
        said = {m["part"] for m in d["missing"]}
        others = [x for x in part.values() if x != name]
        if name not in said and not (how == "a list where an object goes" and name in ("shots", "captions")):
            bad.append(f"{rel}, {how}: {name} not in missing: {d['missing']}")
        if any(d[x] == [] for x in others):
            bad.append(f"{rel}, {how}: another part went with it: {[x for x in others if d[x] == []]}")
        if how == "NaN" and name != "shots" and not d[name]:
            bad.append(f"{rel}, {how}: the rows with a time went too")
# the record of a render, an edit list and a BRIEF that cannot be read: the same
for name, files in (("side", {"out/final.mp4": "x", "out/final.mp4.render.json": '{"fps": NaN, "frames": NaN, "first_frame": "x", "shots": "no", "chapters": [1, {"t": NaN}]}'}), ("side2", {"out/final.mp4": "x", "out/final.mp4.render.json": b"\xff\xfe"}),
                    ("edit", {"edit.json": b"\xff\xfe{"}), ("edit2", {"edit.json": "[1]"}), ("record", {"edit.json": '{"v": 1, "fps": 30, "size": [320, 180], "sources": {"k": {"color": "#000000"}}, "tracks": [{"id": "V1", "entries": [{"id": "S01", "src": "k", "dur": 1}]}]}', "out/edit.resolved.json": '{"edit": 7, "entries": "no"}'}),
                    ("brief", {"BRIEF.md": b"# \xff\n- Output: \xfe\n"})):
    p = mk(name)
    for k, v in files.items():
        W(f"{p}/{k}", v)
    R(p)
print("\n".join(bad) or "ok")
PY
  )
  [ "$a" = ok ] && ok "timeline --resolved: a build's record holds only while the files it read are as they were; the table's other fields stay; a film that is a part has its shots and chapters from its own first frame, cut to what it holds; no permission, not UTF-8, not JSON and NaN are each a row of missing, exit 0, the other parts there" \
    || bad "timeline --resolved on what it cannot read: $(printf '%s' "$a" | tail -c 1500)"
  # nothing logged; timeline's own arguments as they were; a failure's shape
  rm -f "$t/s/.ovh/activity.jsonl"
  vh timeline "$t/s" --resolved >"$t/human" 2>&1; rc=$?
  a=$(cat "$t/s/.ovh/activity.jsonl" 2>/dev/null | wc -l | tr -d ' ')
  grep -q 'shots.*shots.json' "$t/human" && grep -q '! captions' "$t/human" || rc=9
  vh timeline "$t/s" en >"$t/lint" 2>&1; c=$?
  b=$(cat "$t/s/.ovh/activity.jsonl" 2>/dev/null | wc -l | tr -d ' ')
  if [ "$rc:$a:$c:$b" = 0:0:0:2 ] && grep -q 'timeline: sound' "$t/lint" && grep -q 'timeline.en.json' "$t/lint"; then ok "timeline: --resolved is read-only and not logged, with its human lines; timeline <project> [zh|en] is the same check as ever, and logged"
  else bad "timeline's arguments: --resolved $rc, log $a; lint $c, log $b: $(tail -c 300 "$t/lint")"; fi
  rm -rf "$t"
}
