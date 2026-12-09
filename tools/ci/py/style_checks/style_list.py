import json, subprocess, sys
def run(*a):
    r = subprocess.run([sys.executable, "tools/styles.py", "list", *a], capture_output=True, text=True)
    return r.returncode, r.stdout
lib = json.load(open("styles/families.json", encoding="utf-8"))
fams = [f["id"] for f in lib["families"]]
import pathlib
dirs = sorted(p.parent.name for p in pathlib.Path("styles").glob("*/tokens.json") if not p.parent.name.startswith("_"))
_, out = run("--json"); d = json.loads(out)
got = [s["slug"] for s in d["styles"]]
bad = []
if sorted(got) != dirs: bad.append("--json does not list each style once")
order = [fams.index(s["family"]) for s in d["styles"]]
if order != sorted(order): bad.append("not grouped in families.json's order")
_, o6 = run("--type", "06", "--json")
if not all("06" in s["video_types"] for s in json.loads(o6)["styles"]) or not json.loads(o6)["styles"]: bad.append("--type 06")
_, op = run("--aspect", "portrait", "--json")
asp = {s["tags"]["aspect"] for s in json.loads(op)["styles"]}
if not asp or "landscape" in asp: bad.append(f"--aspect portrait gave {asp}")
want = sorted(s["slug"] for s in d["styles"] if s["tags"]["aspect"] in ("portrait", "both"))
if sorted(s["slug"] for s in json.loads(op)["styles"]) != want: bad.append("--aspect portrait left out a style for both")
rc, _ = run("--pace", "slow")
if rc != 2: bad.append(f"--pace slow exited {rc}, not 2")
tones = lib["tags"]["tone"]["values"]
for tone in tones:
    rc, out = run("--tone", tone, "--json")
    expected = [s for s in d["styles"] if s["tags"].get("tone") == tone]
    if rc != 0 or not expected or json.loads(out)["styles"] != expected:
        bad.append(f"--tone {tone}: expected a non-empty list with all matching styles")
rc, out = run("--tone", "trust", "--type", "06", "--json")
expected = [s for s in d["styles"] if s["tags"].get("tone") == "trust" and "06" in s["video_types"]]
if rc != 0 or not expected or json.loads(out)["styles"] != expected: bad.append("--tone trust --type 06")
rc, out = run("--tone", "unknown", "--json")
if rc != 2 or json.loads(out)["error"]["code"] != "usage": bad.append(f"--tone unknown: {rc} {out}")
_, txt = run()
import re
heads = [l for l in txt.splitlines() if re.fullmatch(r"\S.* · [a-z0-9-]+ \(\d+\)", l)]
if len(heads) != len({s["family"] for s in d["styles"]}): bad.append("the text list has not one heading a family")
if "--tone" not in txt.splitlines()[-1]: bad.append("the text list's footer omits --tone")
print("; ".join(bad) or f"{len(got)} styles in {len(heads)} families, in order, with type, aspect and all {len(tones)} tone filters")
sys.exit(1 if bad else 0)
