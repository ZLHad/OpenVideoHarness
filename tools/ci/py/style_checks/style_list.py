import json, subprocess, sys
def run(*a):
    r = subprocess.run([sys.executable, "tools/styles.py", "list", *a], capture_output=True, text=True)
    return r.returncode, r.stdout
fams = [f["id"] for f in json.load(open("styles/families.json", encoding="utf-8"))["families"]]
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
_, txt = run()
import re
heads = [l for l in txt.splitlines() if re.fullmatch(r"\S.* · [a-z0-9-]+ \(\d+\)", l)]
if len(heads) != len({s["family"] for s in d["styles"]}): bad.append("the text list has not one heading a family")
print("; ".join(bad) or f"{len(got)} styles once each in {len(heads)} families, in order; --type, --aspect (portrait takes both) filter; a tag word it does not know exits 2")
sys.exit(1 if bad else 0)
