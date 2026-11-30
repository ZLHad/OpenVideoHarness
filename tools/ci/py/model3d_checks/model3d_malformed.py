import json, struct, subprocess, sys
sys.path.insert(0, "tools")
from model3d import fixture, glb
vh, t = sys.argv[1].split("|"), sys.argv[2]
def zeros(g, b):
    g["accessors"].append({"componentType": 5126, "type": "SCALAR", "count": 10**12})
    g["animations"][0]["samplers"][0]["input"] = len(g["accessors"]) - 1
def sparse(g, b):   # its indices read from the positions' floats: far past the 32 there are
    a = g["accessors"][0]; a.pop("min"); a.pop("max")
    a["sparse"] = {"count": 3, "indices": {"bufferView": 0, "componentType": 5125}, "values": {"bufferView": 0}}
def five(g, b):   # JOINTS_1 / WEIGHTS_1: every vertex a fifth bone, weight 0.2
    n, b = 32, bytearray(b) + bytes(-len(b) % 4)
    for data, comp, typ in ((bytes([1, 0, 0, 0]) * n, 5121, "VEC4"), (struct.pack("<4f", 0.2, 0, 0, 0) * n, 5126, "VEC4")):
        g["bufferViews"].append({"buffer": 0, "byteOffset": len(b), "byteLength": len(data)}); b += data
        g["accessors"].append({"bufferView": len(g["bufferViews"]) - 1, "componentType": comp, "count": n, "type": typ})
    at = g["meshes"][0]["primitives"][0]["attributes"]; at["JOINTS_1"], at["WEIGHTS_1"] = len(g["accessors"]) - 2, len(g["accessors"]) - 1
    g["buffers"][0]["byteLength"] = len(b)
    return bytes(b)
cases = {   # name: (what is broken, the exit, words of the finding)
    "node": (lambda g, b: g["nodes"].__setitem__(0, 5), 1, "nodes[0] is a number, not an object"),
    "loop": (lambda g, b: g["nodes"][3].update(children=[3]), 1, "nodes 3 (Rig) → 3 (Rig): each the child of the one before, a loop"),
    "sparse": (sparse, 1, "is past its 32 elements"),
    "view": (lambda g, b: g["bufferViews"][0].update(byteLength=10**9), 1, "bytes past the end of buffers[0]"),
    "vec9": (lambda g, b: g["accessors"][0].update(type="VEC9"), 1, 'type "VEC9": glTF'),
    "zeros": (zeros, 1, "1,000,000,000,000 elements and no bufferView"),
    "noskin": (lambda g, b: g["meshes"][0]["primitives"][0]["attributes"].pop("JOINTS_0"), 1, "have no JOINTS_0 and WEIGHTS_0: three turns skinning off"),
    "five": (five, 0, "32 of 32 vertices weighted to more than four bones (JOINTS_1 and on): three reads the first four"),
    "used": (lambda g, b: g.update(extensionsUsed=["KHR_draco_mesh_compression"]), 1, "lists KHR_draco_mesh_compression as used"),
    "tail": (lambda g, b: None, 0, "7 bytes after the")}
bad = []
for name, (change, want, words) in cases.items():
    g, blob = fixture.build(); out = change(g, blob); blob = out if isinstance(out, bytes) else blob   # a change that adds data gives the new blob
    glb.write_glb(f"{t}/{name}.glb", g, blob)
    if name == "tail":
        open(f"{t}/tail.glb", "ab").write(b"\0" * 7)
    r = subprocess.run([*vh, "model3d", "check", f"{t}/{name}.glb", "--json"], capture_output=True, text=True, timeout=60)
    try:
        rep = json.loads(r.stdout)
    except ValueError:
        rep = {}
    said = " | ".join(f["message"] for f in rep.get("findings", []))
    if r.returncode != want or rep.get("exit") != want or words not in said or "Traceback" in r.stderr:
        bad.append(f"{name}: exit {r.returncode} (want {want}): {said[:200] or r.stderr[-200:]}")
sys.exit("\n".join(bad) if bad else 0)
