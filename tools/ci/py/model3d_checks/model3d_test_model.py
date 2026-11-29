import json, sys
a, b = json.loads(sys.argv[1]), json.loads(sys.argv[2]); c = sys.argv[3]; bad = []
k = a["counts"]
if (k["triangles"], k["vertices"], k["meshes"], k["materials"], k["skins"], k["joints"], k["animations"]) != (20, 32, 1, 1, 1, 2, 2): bad.append(f"counts {k}")
if [(x["format"], x["width"], x["height"], x["where"], x["used_by"]) for x in a["textures"]] != [("png", 4, 4, "embedded", ["Paint.baseColor"])]: bad.append(f"textures {a['textures']}")
if [(x["name"], x["duration"]) for x in a["animations"]] != [("bend", 1.0), ("lift", 2.0)]: bad.append(f"clips {a['animations']}")
if a["skins"][0]["joint_names"] != ["Root", "Tip"]: bad.append(f"skins {a['skins']}")
if a["bbox"]["size"] != [0.5, 2.0, 0.5] or a["origin"] != "base centre" or a["tallest"] != "y" or a["verdict"] != "pass" or a["tier"] != "hero": bad.append(f"box {a['bbox']} {a['origin']} {a['tallest']}")
if sorted(f["kind"] for f in b["findings"] if f["severity"] == "fail") != ["model3d.faces", "model3d.texture"] or b["limits"] != {"faces": 10, "texture": 2} or b["exit"] != 1: bad.append(f"over the limits: {b['findings']}")
if "200.00 m across" not in c or "glTF is metres" not in c: bad.append(f"a model 100 times its size: {c[-300:]}")
sys.exit("\n".join(bad) if bad else 0)
