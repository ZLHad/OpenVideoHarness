import hashlib, json, sys
sys.path.insert(0, "tools")
from assets import ledger
p, a, b, c, d, e = sys.argv[1:]; a, b = json.loads(a), json.loads(b); bad = []
if [r["id"] for r in a["results"]] != ["kloofendal_48d_partly_cloudy_puresky", "sunflowers_puresky"] or a["results"][0]["max_resolution"] != "16k":
    bad.append(f"search: {[r['id'] for r in a['results']]}")
r, path = b["record"], "assets/hdri/studio_small_09/studio_small_09_2k.hdr"
if (r["id"], r["path"], r["license"]["class"], r["source"]["provider"], r["source"]["url"], r["source"]["author"], b["env"]) != \
   ("hdri-studio_small_09-2k", path, "cc0", "polyhaven", "https://polyhaven.com/a/studio_small_09", "Sergej Majboroda", path):
    bad.append(f"get's record: {r}")
if ledger.validate(r) or r["sha256"] != hashlib.sha256(open(f"{p}/{path}", "rb").read()).hexdigest(): bad.append(f"the record: {ledger.validate(r)}")
if "is here already" not in c or "got hdri-studio_small_09-2k-exr" not in c: bad.append(f"again, and an exr: {c[-300:]}")
recs = json.load(open(f"{p}/assets/ledger.json"))["assets"]
if sorted(x["id"] for x in recs) != ["hdri-studio_small_09-2k", "hdri-studio_small_09-2k-exr"]: bad.append(f"the ledger: {[x['id'] for x in recs]}")
import os
if "its md5 is not the one Poly Haven lists" not in d or os.path.exists(f"{p}/assets/hdri/sunflowers_puresky"): bad.append(f"a wrong md5: {d[-300:]}")
for want in ("is not an HDRI on Poly Haven", "Poly Haven has no no_such_hdri", "comes in 1k, 2k, 4k, not 8k", "no subcommand 'nope'", "no such folder"):
    if want not in e: bad.append(f"usage: no {want!r} in {e[-400:]}")
if e.count("exit 2") != 5: bad.append(f"usage errors are 2: {e[-300:]}")
sys.exit("\n".join(bad) if bad else 0)
