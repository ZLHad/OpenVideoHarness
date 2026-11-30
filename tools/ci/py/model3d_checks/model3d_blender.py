import json, sys
a, b, c = sys.argv[1], json.loads(sys.argv[2]), json.loads(sys.argv[3]); bad = []
if "--blender checks did not run: BLENDER is" not in a or "within hero" not in a: bad.append(f"no Blender: {a[-300:]}")
kinds = sorted((f["kind"], f["severity"]) for f in b["findings"] if f["kind"] in ("model3d.zfighting", "model3d.normals", "model3d.hidden", "model3d.blender"))
if kinds != [("model3d.blender", "info"), ("model3d.hidden", "warn"), ("model3d.normals", "fail"), ("model3d.zfighting", "fail")]: bad.append(f"the stand-in's findings: {kinds}")
home = next((f["message"] for f in b["findings"] if f["message"].startswith("not checked: home ")), "")
if "/vh-model3d-" not in home or b["blender"].get("error"): bad.append(f"Blender's environment: {home} {b['blender'].get('error')}")
w = (c["meshes"][0].get("weights") or [{}])[0]
sums = [f for f in c["findings"] if "do not sum to 1" in f["message"]]
if (w.get("verts"), w.get("unweighted"), w.get("not_one")) != (36, 1, 8) or {f["kind"] for f in c["findings"] if f["severity"] == "fail"} != {"model3d.weights"} \
   or [f["severity"] for f in sums] != ["warn"]: bad.append(f"weights {w} {c['findings']}")
sys.exit("\n".join(bad) if bad else 0)
