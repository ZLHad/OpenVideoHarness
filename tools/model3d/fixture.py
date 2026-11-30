"""The test model, written on the spot (nothing downloaded, no binary in the repo): a column of two stacked cubes, 0.5 m
square and 2 m tall, skinned to two bones (Root at its foot, Tip at its middle), a 4x4 checker texture, and two clips:
"bend" (Tip turns 45 degrees about Z and back, 1 s) and "lift" (Root rises 0.5 m and comes down, 2 s). bin/vh model3d
check and the Three.js layer's test page (tools/ci.sh) both read it. Stdlib only.

usage: python3 tools/model3d/fixture.py <out.glb> [--scale K] [--faulty] [--mirrored] [--json]
       python3 tools/model3d/fixture.py --film <canvas-film project made with --three>
  --scale K   every length times K (100: a model made in centimetres and read as metres)
  --faulty    with what bin/vh model3d check --blender finds: a second top cap 0.2 mm over the first (z-fighting), a box
              beside the column with its faces wound inward, the middle ring's weights summing to 0.8 and one vertex
              bound to no bone
  --mirrored  and a box on the other side, its faces wound outward, on a node scaled [-1, 1, 1]: glTF and three draw a
              mirrored node's faces the other way round, so it is right, and bin/vh model3d check --blender finds nothing
              in it (engines/blender.md says how to try it; CI has no Blender)
  --json      print what it wrote: {"path", "bytes", "triangles", "vertices", "joints", "animations": {name: seconds}}
  --film P    the model as P/assets/models/box.glb and the layer's test film as P/src/50-shots.js (FILM below): 160 x 90,
              silent, 3 s. S01 holds the camera while the column bends in a loop, so t = 0.25 and t = 1.25 (clip time 0.25
              both) are the same picture and t = 0.5 is not; from 0.4 s to 1 s its pose() moves the column 0.5 m right,
              which a frame drawn after 0.5 keeps only if the layer does not put the world back each frame. S02 lifts it
              once from 1.5 s while the camera moves. Both draw a white square at (4, 4), 12 px, over the 3D's opaque
              background (#203040)
build(scale) → (the glTF JSON, the BIN chunk's bytes), for a test that changes a part before writing it (glb.write_glb).
"""
import json, math, struct, sys, zlib
from pathlib import Path

if __name__ == "__main__" and not __package__:   # run as a file: tools/ first on the path, not this folder
    sys.path[0] = str(Path(__file__).resolve().parents[1])
from model3d import glb   # noqa: E402

W, H = 0.25, 2.0   # half the width, the height (metres)


def rgbe(w, h, pixel):
    """A w x h Radiance .hdr (RGBE, flat scanlines; three's HDRLoader and Blender read it); pixel(x, y) → (r, g, b) floats.
    For a test sky: synthetic, nobody's photograph."""
    def enc(r, g, b):
        v = max(r, g, b)
        if v < 1e-32:
            return bytes(4)
        m, e = math.frexp(v)
        k = m * 256 / v
        return bytes((int(r * k), int(g * k), int(b * k), e + 128))
    head = f"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y {h} +X {w}\n".encode()
    return head + b"".join(enc(*pixel(x, y)) for y in range(h) for x in range(w))


def exr(w, h, pixel):
    """A w x h OpenEXR (scan lines, no compression, half-float B, G and R; three's EXRLoader and Blender read it), from
    the same pixel(x, y) as rgbe(): row 0 the top. 128 x 64 is about 50 kB."""
    def attr(name, kind, value):
        return name.encode() + b"\0" + kind.encode() + b"\0" + struct.pack("<i", len(value)) + value
    chans = b"".join(c.encode() + b"\0" + struct.pack("<iB3xii", 1, 0, 1, 1) for c in "BGR") + b"\0"   # 1: HALF; alphabetical
    box = struct.pack("<4i", 0, 0, w - 1, h - 1)
    head = (struct.pack("<ii", 20000630, 2) + attr("channels", "chlist", chans) + attr("compression", "compression", b"\0")
            + attr("dataWindow", "box2i", box) + attr("displayWindow", "box2i", box) + attr("lineOrder", "lineOrder", b"\0")
            + attr("pixelAspectRatio", "float", struct.pack("<f", 1.0)) + attr("screenWindowCenter", "v2f", struct.pack("<ff", 0, 0))
            + attr("screenWindowWidth", "float", struct.pack("<f", 1.0)) + b"\0")
    size = w * 3 * 2
    first = len(head) + 8 * h
    table = b"".join(struct.pack("<Q", first + y * (8 + size)) for y in range(h))
    rows = []
    for y in range(h):
        px = [pixel(x, y) for x in range(w)]
        rows.append(struct.pack("<ii", y, size) + b"".join(struct.pack(f"<{w}e", *(p[c] for p in px)) for c in (2, 1, 0)))
    return head + table + b"".join(rows)


def sky(w, h):
    """The test sky as pixel(x, y) for rgbe(w, h, …) or exr(w, h, …): a blue gradient down to a warm horizon, a dark ground, a bright sun to
    one side. Three's PMREM wants a map 64 px wide or more (a smaller one lights and blurs to black): 128 x 64 does."""
    def pixel(x, y):
        v = y / (h - 1)
        r, g, b = (0.25 + 0.6 * v, 0.35 + 0.4 * v, 0.9 - 0.4 * v) if v < 0.5 else (0.12, 0.1, 0.08)
        near = abs(x - w // 4) <= w // 64 and abs(y - h // 6) <= h // 32
        return (r + 6.0, g + 5.0, b + 3.5) if near else (r, g, b)
    return pixel


def png(w, h, pixel):
    """A w x h RGB PNG; pixel(x, y) → (r, g, b). Stored without compression, so the bytes are the same on every zlib."""
    raw = b"".join(b"\0" + bytes(c for x in range(w) for c in pixel(x, y)) for y in range(h))
    chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)   # noqa: E731
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 0)) + chunk(b"IEND", b""))


def build(scale=1.0, faulty=False, mirrored=False):
    pos, nor, uv, jnt, wgt, idx = [], [], [], [], [], []
    rows = [(0, (0, 0), (1, 0)), (1, (0, 1), (0.5, 0.5)), (2, (1, 0), (1, 0))]   # y, joints, weights of each ring
    # four sides, each two quads high; right × up = the outward normal, so the triangles wind counter-clockwise seen from outside
    for n, right in (((1, 0, 0), (0, 0, -1)), ((-1, 0, 0), (0, 0, 1)), ((0, 0, 1), (1, 0, 0)), ((0, 0, -1), (-1, 0, 0))):
        base = len(pos)
        for y, j, w in rows:
            for side in (-1, 1):   # left, then right, seen from outside
                pos.append((scale * W * (n[0] + side * right[0]), scale * y, scale * W * (n[2] + side * right[2])))
                nor.append(n); uv.append(((side + 1) / 2, y / 2)); jnt.append(j + (0, 0)); wgt.append(w + (0.0, 0.0))
        for r in (0, 2):
            a, b, c, d = base + r, base + r + 1, base + r + 3, base + r + 2
            idx += [a, b, c, a, c, d]
    # the caps: top (+Y, the Tip's) and bottom (-Y, the Root's)
    for y, n, jn, zs in ((H, (0, 1, 0), 1, (1, 1, -1, -1)), (0.0, (0, -1, 0), 0, (-1, -1, 1, 1))):
        base = len(pos)
        for x, z in zip((-1, 1, 1, -1), zs):
            pos.append((scale * W * x, scale * y, scale * W * z)); nor.append(n); uv.append(((x + 1) / 2, (z + 1) / 2))
            jnt.append((jn, 0, 0, 0)); wgt.append((1.0, 0.0, 0.0, 0.0))
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    if faulty:   # what bin/vh model3d check --blender finds: a second top cap 0.2 mm over the first, on vertices of its own
        base = len(pos)
        for x, z in zip((-1, 1, 1, -1), (1, 1, -1, -1)):
            pos.append((scale * W * x, scale * (H + 0.0002), scale * W * z)); nor.append((0, 1, 0)); uv.append(((x + 1) / 2, (z + 1) / 2))
            jnt.append((1, 0, 0, 0)); wgt.append((1.0, 0.0, 0.0, 0.0))
        idx += [base, base + 1, base + 2, base, base + 2, base + 3]
        wgt = [(0.5, 0.3, 0.0, 0.0) if w == (0.5, 0.5, 0.0, 0.0) else w for w in wgt]   # the middle ring's weights sum to 0.8
        wgt[28] = (0.0, 0.0, 0.0, 0.0)   # and the bottom cap's first vertex is bound to no bone

    blob, views, accessors = bytearray(), [], []

    def add(data, target=None):
        while len(blob) % 4:
            blob.append(0)
        views.append({"buffer": 0, "byteOffset": len(blob), "byteLength": len(data), **({"target": target} if target else {})})
        blob.extend(data)
        return len(views) - 1

    def acc(values, comp, typ, target=None, minmax=False):
        fmt = {5126: "f", 5121: "B", 5123: "H"}[comp]
        flat = [x for v in values for x in (v if isinstance(v, tuple) else (v,))]
        a = {"bufferView": add(struct.pack(f"<{len(flat)}{fmt}", *flat), target), "componentType": comp, "count": len(values), "type": typ}
        if minmax:
            cols = list(zip(*[v if isinstance(v, tuple) else (v,) for v in values]))
            a["min"], a["max"] = [min(c) for c in cols], [max(c) for c in cols]
        accessors.append(a)
        return len(accessors) - 1

    ap = acc(pos, 5126, "VEC3", 34962, minmax=True)
    an, at, aj, aw = acc(nor, 5126, "VEC3", 34962), acc(uv, 5126, "VEC2", 34962), acc(jnt, 5121, "VEC4", 34962), acc(wgt, 5126, "VEC4", 34962)
    ai = acc(idx, 5123, "SCALAR", 34963)
    ibm = [glb.IDENTITY, glb.IDENTITY[:13] + (-scale * 1.0,) + glb.IDENTITY[14:]]   # the joints at (0, 0, 0) and (0, 1, 0)
    aibm = acc(ibm, 5126, "MAT4")
    s45 = math.sin(math.radians(22.5)), math.cos(math.radians(22.5))
    bend_t, bend_q = acc([0.0, 0.5, 1.0], 5126, "SCALAR", minmax=True), acc([(0.0, 0.0, 0.0, 1.0), (0.0, 0.0, s45[0], s45[1]), (0.0, 0.0, 0.0, 1.0)], 5126, "VEC4")
    lift_t, lift_p = acc([0.0, 1.0, 2.0], 5126, "SCALAR", minmax=True), acc([(0.0, 0.0, 0.0), (0.0, 0.5 * scale, 0.0), (0.0, 0.0, 0.0)], 5126, "VEC3")
    checker = png(4, 4, lambda x, y: (224, 102, 46) if (x + y) % 2 else (242, 232, 213))
    image_view = add(checker)

    gltf = {
        "asset": {"version": "2.0", "generator": "OpenVideoHarness tools/model3d/fixture.py"},
        "scene": 0, "scenes": [{"name": "Scene", "nodes": [3]}],
        "nodes": [
            {"name": "Column", "mesh": 0, "skin": 0},
            {"name": "Root", "children": [2]},
            {"name": "Tip", "translation": [0.0, 1.0 * scale, 0.0]},
            {"name": "Rig", "children": [0, 1]},
        ],
        "meshes": [{"name": "Column", "primitives": [{"attributes": {"POSITION": ap, "NORMAL": an, "TEXCOORD_0": at, "JOINTS_0": aj, "WEIGHTS_0": aw},
                                                      "indices": ai, "material": 0, "mode": 4}]}],
        "skins": [{"name": "Rig", "joints": [1, 2], "inverseBindMatrices": aibm, "skeleton": 1}],
        "materials": [{"name": "Paint", "pbrMetallicRoughness": {"baseColorFactor": [1, 1, 1, 1], "baseColorTexture": {"index": 0},
                                                                 "metallicFactor": 0.0, "roughnessFactor": 0.6}}],
        "samplers": [{"magFilter": 9728, "minFilter": 9728, "wrapS": 10497, "wrapT": 10497}],
        "images": [{"name": "checker", "bufferView": image_view, "mimeType": "image/png"}],
        "textures": [{"sampler": 0, "source": 0}],
        "animations": [
            {"name": "bend", "channels": [{"sampler": 0, "target": {"node": 2, "path": "rotation"}}],
             "samplers": [{"input": bend_t, "output": bend_q, "interpolation": "LINEAR"}]},
            {"name": "lift", "channels": [{"sampler": 0, "target": {"node": 1, "path": "translation"}}],
             "samplers": [{"input": lift_t, "output": lift_p, "interpolation": "LINEAR"}]},
        ],
        "accessors": accessors, "bufferViews": views, "buffers": [{"byteLength": 0}],
    }
    s = 0.15 * scale
    bp = [(x * s, y * s, z * s) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]   # each wound outward
    boxes = []
    if faulty:   # and a box beside it, its faces wound inward (a closed part inside out)
        boxes.append(("Inverted", (0, 2, 1, 0, 3, 2), {"translation": [1.0 * scale, s, 0.0]}))
    if mirrored:   # a box wound outward on a mirrored node: right as it is
        boxes.append(("Mirrored", (0, 1, 2, 0, 2, 3), {"translation": [-1.0 * scale, s, 0.0], "scale": [-1.0, 1.0, 1.0]}))
    for name, order, place in boxes:
        bi = [f[k] for f in faces for k in order]
        gltf["meshes"].append({"name": name, "primitives": [{"attributes": {"POSITION": acc(bp, 5126, "VEC3", 34962, minmax=True)},
                                                              "indices": acc(bi, 5123, "SCALAR", 34963), "mode": 4}]})
        gltf["nodes"].append({"name": name, "mesh": len(gltf["meshes"]) - 1, **place})
        gltf["scenes"][0]["nodes"].append(len(gltf["nodes"]) - 1)
    gltf["buffers"][0]["byteLength"] = len(blob) + (-len(blob) % 4)
    return gltf, bytes(blob)


FILM = """// the Three.js layer's test film, written by tools/model3d/fixture.py --film (its docstring says what each frame shows)
Object.assign(FILM, {
  width: 160, height: 90, timeline: false, duration: 3, grain: 0, fadeOut: 0, images: {},
  three: {
    models: { box: "assets/models/box.glb" },
    camera: { pos: [0, 1.2, 4.2], at: [0, 1, 0], fov: 40 },
    lights: [{ type: "hemi", sky: "#ffffff", ground: "#3a3530", intensity: 1.4 }, { type: "sun", intensity: 2.2, pos: [2, 4, 3] }],
    background: "#203040",
  },
});
const square = () => { X.fillStyle = "#ffffff"; X.fillRect(4, 4, 12, 12); };
const SHOTS = [
  { id: "S01", at: 0, three: { play: { box: { clip: "bend", loop: true } },
    pose(t, s, { models }) { if (t > 0.4 && t < 1) models.box.root.position.x = 0.5; } }, draw: square },
  { id: "S02", at: 1.5, three: { play: { box: { clip: "lift", at: 1.5 } }, cam: { from: { pos: [0, 1.5, 4.6] }, to: { pos: [1.2, 1.4, 3.8], lens: 40 } } },
    draw: square },
];
"""


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__.strip(), file=sys.stdout if argv else sys.stderr)
        return 0 if argv else 2
    if argv[0] == "--film":
        if len(argv) != 2 or not (Path(argv[1]) / "three" / "layer.js").is_file():
            print("fixture.py: --film <a canvas-film project made with --three>", file=sys.stderr); return 2
        p = Path(argv[1])
        (p / "assets" / "models").mkdir(parents=True, exist_ok=True)
        glb.write_glb(p / "assets" / "models" / "box.glb", *build())
        (p / "src" / "50-shots.js").write_text(FILM, encoding="utf-8")
        return 0
    out, scale, as_json, faulty, mirrored, rest = None, 1.0, False, False, False, list(argv)
    while rest:
        a = rest.pop(0)
        if a == "--scale" and rest:
            try:
                scale = float(rest.pop(0))
            except ValueError:
                print("fixture.py: --scale takes a number", file=sys.stderr); return 2
        elif a == "--json":
            as_json = True
        elif a == "--faulty":
            faulty = True
        elif a == "--mirrored":
            mirrored = True
        elif a.startswith("-") or out:
            print(f"fixture.py: {a}? (-h for the usage)", file=sys.stderr); return 2
        else:
            out = a
    if not out or not (scale > 0):
        print("fixture.py: an output path, and a --scale above 0", file=sys.stderr); return 2
    gltf, blob = build(scale, faulty, mirrored)
    n = glb.write_glb(out, gltf, blob)
    if as_json:
        print(json.dumps({"path": out, "bytes": n, "triangles": 20, "vertices": 32, "joints": 2, "animations": {"bend": 1.0, "lift": 2.0}}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
