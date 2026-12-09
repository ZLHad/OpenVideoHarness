import json, os, subprocess, sys
fx = sys.argv[1]; p = f"{fx}/styles/fx-one/tokens.json"
good = json.load(open(p, encoding="utf-8"))
env = {**os.environ, "OVH_STYLES_ROOT": fx}
def check(**change):
    t = json.loads(json.dumps(good));
    for k, v in change.items():
        if v is None: t.pop(k, None)
        elif k == "tags_pace": t["tags"]["pace"] = v
        elif k == "card_line": t["card"].pop("line")
        else: t[k] = v
    json.dump(t, open(p, "w", encoding="utf-8"), ensure_ascii=False)
    r = subprocess.run([sys.executable, "tools/styles.py", "check", "fx-one", "--meta"], capture_output=True, text=True, env=env)
    return r.returncode, r.stdout
bad = []
for change, word in (({"family": "nope"}, "no family in styles/families.json"), ({"tags_pace": "slow"}, "tags.pace 'slow'"),
                     ({"tags": dict(good["tags"], tone="nope")}, "tags.tone 'nope'"),
                     ({"tags": dict(good["tags"], tone=[])}, "tags.tone []"),
                     ({"tags": {k: v for k, v in good["tags"].items() if k != "tone"}}, "tags.tone None"),
                     ({"video_types": ["99"]}, "video_types ['99']"), ({"card_line": 1}, "card needs"), ({"tags": None}, "tags needs"),
                     ({"swatch": {"spec": 2, "duration": 12}}, "duration 12"), ({"slug": "other"}, "slug 'other'")):
    rc, out = check(**change)
    if rc != 1 or word not in out: bad.append(f"{change}: {rc} {out.strip()[:160]}")
rc, out = check()
if rc != 0: bad.append(f"the good tokens failed: {out.strip()[:200]}")
print("; ".join(bad) or "an unknown family, tag word or video type, a missing card cell or tags, a length outside the spec and a slug that is not the folder's are each refused and named")
sys.exit(1 if bad else 0)
