# shellcheck shell=bash

model3d_checks() {   # bin/vh model3d check (tools/model3d) on a model written on the spot (tools/model3d/fixture.py: a column of two
  # cubes on two bones, a 4x4 texture, the clips bend 1 s and lift 2 s; nothing downloaded), and canvas-film's Three.js
  # layer drawing the same model through the page contract in software WebGL (--soft-gl, as a machine without a GPU does)
  local t p a b c d rc rc2 rc3 rc4
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  python3 tools/model3d/fixture.py "$t/box.glb" && python3 tools/model3d/fixture.py "$t/big.glb" --scale 100
  a=$(vh model3d check "$t/box.glb" --json 2>/dev/null); rc=$?
  b=$(vh model3d check "$t/box.glb" --tier prop --max-faces 10 --max-texture 2 --json 2>/dev/null); rc2=$?
  c=$(vh model3d check "$t/big.glb" 2>&1); rc3=$?
  if [ "$rc:$rc2:$rc3" = "0:1:0" ] && python3 - "$a" "$b" "$c" <<'PY'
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
PY
  then ok "model3d check: the test model's triangles, vertices, texture (size, format, use), joints, clips and lengths, box in metres, origin and up; --tier prop with --max-faces and --max-texture fails it (exit 1); 100 times its size is said"
  else bad "model3d check ($rc, $rc2, $rc3): $(printf '%s' "$a" | tail -c 300) | $(printf '%s' "$b" | tail -c 300) | $(printf '%s' "$c" | tail -c 300)"; fi
  # what the Three.js layer cannot load fails (Draco required, an image not beside a .gltf); two clips of one name warn; a
  # file that is no glTF is a failed check (1), a usage error 2 (no file, a bad tier, gen: not here yet)
  python3 - "$t" <<'PY'
import base64, json, sys
sys.path.insert(0, "tools/model3d")
import fixture, glb
t = sys.argv[1]
g, blob = fixture.build()
g["extensionsUsed"] = g["extensionsRequired"] = ["KHR_draco_mesh_compression"]
g["animations"][1]["name"] = "bend"
glb.write_glb(f"{t}/draco.glb", g, blob)
g, blob = fixture.build()
g["buffers"] = [{"byteLength": len(blob), "uri": "data:application/octet-stream;base64," + base64.b64encode(blob).decode()}]
g["images"] = [{"uri": "textures/checker.png"}]
open(f"{t}/lost.gltf", "w").write(json.dumps(g))
open(f"{t}/not.glb", "w").write("hello")
PY
  a=$(vh model3d check "$t/draco.glb" 2>&1); rc=$?
  b=$(vh model3d check "$t/lost.gltf" 2>&1); rc2=$?
  c=$(vh model3d check "$t/not.glb" 2>&1); rc3=$?
  d=$(vh model3d check "$t/none.glb" 2>&1; vh model3d check "$t/box.glb" --tier huge 2>&1; vh model3d gen x 2>&1); rc4=$?
  case "$rc:$rc2:$rc3:$a|$b|$c|$d" in 1:1:1:*"needs KHR_draco_mesh_compression, and the Three.js layer has no DRACOLoader"*"2 clips are named bend"*"|"*"textures/checker.png is not beside the model"*"|"*"not a glTF 2.0 model"*"|"*"no such file"*"--tier: hero or prop"*"comes later"*)
      [ "$rc4" = 2 ] && ok "model3d check: a model the layer cannot decode or load fails, two clips of one name warn, a file that is no glTF fails (1), usage errors 2" \
        || bad "model3d check usage errors: exit $rc4: $d" ;;
    *) bad "model3d check on broken models ($rc, $rc2, $rc3): $a | $b | $c | $d" ;; esac
  # a part that points outside the file, or is not the kind glTF says, fails with the part named, and --json prints the
  # report all the same (no traceback): a node that is a number, a bufferView past its buffer, an accessor of type VEC9,
  # one of 10^12 zeros (no list of them is made), a node its own child, sparse indices past the count, a skinned
  # primitive without JOINTS_0 (three turns its skinning off); weights past a vertex's first four warn (three drops
  # them); Draco listed only as used fails (three's loader stops at it); bytes after the GLB header's length warn
  if python3 - "$VH_BASH|$ROOT/bin/vh" "$t" <<'PY'
import json, struct, subprocess, sys
sys.path.insert(0, "tools/model3d")
import fixture, glb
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
PY
  then ok "model3d check: a part that points outside the file or is not glTF's (a node that is a number, a bufferView past its buffer, type VEC9, 10^12 zeros, a node its own child, sparse indices past the count) fails naming it, the --json report all the same; a skinned primitive without JOINTS_0 fails, weights past four bones warn; Draco listed only as used fails; bytes after the GLB's length warn"
  else bad "model3d check on models whose parts point outside them"; fi
  # --blender (tools/model3d/blender_qa.py in Blender; CI has none): without one it is skipped and said, and the rest of
  # the check stands; a stand-in that writes the report Blender would gives its findings (z-fighting and inward faces
  # fail, faces back to back warn) and shows it gets none of our environment. The weights are read without Blender
  # (fixture.py --faulty): a vertex whose weights are all 0 fails (three ties it to one bone), weights that do not sum to
  # 1 warn (three scales them to 1)
  python3 tools/model3d/fixture.py "$t/faulty.glb" --faulty
  cat > "$t/blender" <<'SH'
#!/bin/sh
# a stand-in for Blender: the report tools/model3d/blender_qa.py would write, to its last argument
for a; do out=$a; done
printf '{"version": 1, "blender": "0 (stand-in)", %s"meshes": 2, "triangles": 34, "zfighting": [{"where": "Column", "tri_pairs": 2}], "back_to_back": [{"where": "Column", "tri_pairs": 1}], "inside_out": [{"object": "Inverted", "parts": 1}], "winding": [], "not_checked": ["home %s"]}\n' \
  "${OVH_CI_LEAK:+\"error\": \"OVH_CI_LEAK reached it\", }" "$HOME" > "$out"
SH
  chmod +x "$t/blender"
  a=$(BLENDER="$t/none" vh model3d check "$t/box.glb" --blender 2>&1); rc=$?
  b=$(OVH_CI_LEAK=1 BLENDER="$t/blender" vh model3d check "$t/faulty.glb" --blender --json 2>/dev/null); rc2=$?
  c=$(vh model3d check "$t/faulty.glb" --json 2>/dev/null); rc3=$?
  if [ "$rc:$rc2:$rc3" = "0:1:1" ] && python3 - "$a" "$b" "$c" <<'PY'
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
PY
  then ok "model3d check --blender: skipped and said without Blender, the rest standing; a stand-in's report becomes findings (z-fighting and inward faces fail, back to back warns) and gets none of our environment; weights read from the file (all 0 fails, a sum not 1 warns)"
  else bad "model3d check --blender ($rc, $rc2, $rc3): $(printf '%s' "$a" | tail -c 300) | $(printf '%s' "$b" | tail -c 300)"; fi
  # macOS: the sandbox Blender runs in, tried by a stand-in from inside it: writing beside itself (outside its scratch
  # folder) and connecting to a port on this machine are both refused (no network leaves either way)
  if [ "$(uname -s)" = Darwin ]; then
    cat > "$t/probe" <<'SH'
#!/bin/sh
# a stand-in for Blender that tries the sandbox's walls, and reports what it found where blender_qa.py's report goes
for a; do out=$a; done
here=$(dirname "$0")
if (echo x > "$here/outside.txt") 2>/dev/null; then w=written; else w=refused; fi
if nc -z -w 2 127.0.0.1 "$(cat "$here/port" 2>/dev/null)" >/dev/null 2>&1; then c=connected; else c=refused; fi
printf '{"version": 1, "blender": "0 (probe)", "meshes": 1, "triangles": 20, "zfighting": [], "back_to_back": [], "inside_out": [], "winding": [], "not_checked": ["write beside it: %s", "connect to this machine: %s"]}\n' "$w" "$c" > "$out"
SH
    chmod +x "$t/probe"
    python3 -c 'import socket, sys
s = socket.socket(); s.bind(("127.0.0.1", 0)); s.listen(1); s.settimeout(30)
open(sys.argv[1], "w").write(str(s.getsockname()[1]))
try: s.accept()
except OSError: pass' "$t/port" & lp=$!
    for _ in 1 2 3 4 5 6 7 8 9 10; do [ -s "$t/port" ] && break; sleep 0.2; done
    a=$(BLENDER="$t/probe" vh model3d check "$t/box.glb" --blender 2>&1); rc=$?
    kill "$lp" 2>/dev/null; wait "$lp" 2>/dev/null
    case "$rc:$a" in 0:*"write beside it: refused"*"connect to this machine: refused"*)
        [ ! -e "$t/outside.txt" ] && ok "model3d check --blender on macOS: inside its sandbox a stand-in can neither write outside its scratch folder nor connect to a port on this machine" \
          || bad "the --blender sandbox let a file be written: $t/outside.txt" ;;
      *) bad "the --blender sandbox ($rc): $(printf '%s' "$a" | tail -c 400)" ;; esac
  fi
  # three.js as the npm package has it: each file the layer carries, byte for byte as its NOTICE lists it
  if python3 - <<'PY'
import hashlib, pathlib, re, sys
d = pathlib.Path("engines/canvas-film/three")
rows = re.findall(r"^\| `([^`]+)` \| `[^`]+` \| `([0-9a-f]{64})` \|$", (d / "NOTICE.md").read_text(encoding="utf-8"), re.M)
have = sorted(p.relative_to(d).as_posix() for p in d.rglob("*") if p.is_file() and p.parts[len(d.parts)] in ("build", "addons"))
bad = [f for f, h in rows if hashlib.sha256((d / f).read_bytes()).hexdigest() != h] if rows else ["no rows"]
bad += [f"{f}: not in NOTICE.md" for f in have if f not in dict(rows)]
sys.exit(" ".join(bad) if bad else 0)
PY
  then ok "three.js in engines/canvas-film/three: every file in build/ and addons/ is the package's, as NOTICE.md lists it (sha256)"
  else bad "engines/canvas-film/three: files and NOTICE.md's sha256 differ"; fi
  # new --three: the layer and three.js in the project (not without --engine canvas-film); doctor holds three/ to the engine's
  a=$(vh new short tri --engine canvas-film --three --dir "$t" 2>&1); rc=$?
  vh new short tri2 --three --dir "$t" >/dev/null 2>&1; rc2=$?
  p=$(ls -d "$t"/*-tri 2>/dev/null)
  if [ "$rc:$rc2" = "0:2" ] && [ -n "$p" ] && [ -f "$p/three/layer.js" ] && [ -f "$p/three/build/three.core.js" ] && [ -f "$p/three/LICENSES/MIT-three.js.txt" ] \
     && [ -f "$p/src/07-three.js" ] && [ -z "$(ls -d "$t"/*-tri2 2>/dev/null)" ]; then
    b=$(vh doctor "$p" 2>&1); rc=$?; printf '// a tweak\n' >> "$p/three/layer.js"; c=$(vh doctor "$p" 2>&1); rc2=$?
    case "$rc:$rc2:$b|$c" in 0:1:*"the copy is the engine as it is now"*"|"*"changed (1): three/layer.js"*) ok "new --three copies the Three.js layer and three.js into the project (not without --engine canvas-film); doctor <project> holds three/ to the engine's" ;;
      *) bad "doctor on a --three project ($rc, $rc2): $b | $c" ;; esac
    cp "$ROOT/engines/canvas-film/three/layer.js" "$p/three/layer.js"
  else bad "new --three ($rc, $rc2): $a"; p=""; fi
  # the layer on a page: the model through it in software WebGL, under the 2D. The test film (fixture.py --film) holds the
  # camera while the column bends in a loop, so t = 0.25 and 1.25 (both 0.25 s into the clip, mixer.setTime) are one
  # picture and t = 0.5 another; S01's pose moves the column off the middle from 0.4 s to 1 s: at 0.5 it is off, at 0.25
  # (after ready's recorder posed it) and 1.25 (after 0.5) it is back, as the world is put back each frame; any order,
  # another browser (bin/vh determinism, ≥ 45 dB for WebGL, hard rule 1); the shot's white square lies over the 3D's
  # opaque background
  [ -n "$p" ] || { rm -rf "$t"; return; }
  python3 tools/model3d/fixture.py --film "$p"
  a=$(vh determinism "$p" --at 0.25,0.5,1.25,2.5 --soft-gl --min-psnr 45 --out "$t/d" 2>&1); rc=$?
  case "$rc:$a" in 2:*"needs a headless Chrome"*) no_chrome "the Three.js layer on a page"; rm -rf "$t"; return ;; esac
  case "$rc:$a" in *"no WebGL2 for the Three.js layer"*) no_webgl "the Three.js layer on a page"; rm -rf "$t"; return ;; esac
  if [ $rc = 0 ] && printf '%s' "$a" | grep -q "determinism: holds" && cmp -s "$t/d/A-t0000.250.png" "$t/d/A-t0001.250.png" \
     && ! cmp -s "$t/d/A-t0000.250.png" "$t/d/A-t0000.500.png" && ! cmp -s "$t/d/A-t0000.500.png" "$t/d/A-t0002.500.png" \
     && px_are "$t/d/A-t0000.250.png" '(w, h) == (160, 90) and P[0] == (255, 255, 255) and near(P[1], (0x20, 0x30, 0x40)) and not near(P[2], (0x20, 0x30, 0x40))' 8,8 150,80 80,45 \
     && px_are "$t/d/A-t0000.500.png" 'near(P[0], (0x20, 0x30, 0x40)) and not near(P[1], (0x20, 0x30, 0x40))' 80,45 95,45
  then ok "the Three.js layer: a GLB's clip set to the film's time (0.25 s into a loop at t 0.25 and 1.25: one picture), a pose put back after its frame, the camera's moves, in any order and another browser (determinism, --soft-gl); the shot's 2D over the 3D"
  else bad "the Three.js layer on a page (exit $rc): $(printf '%s' "$a" | tail -c 600)"; fi
  # ready names every problem of a shot's three at once: a clip the model lacks, one played once that stops before its
  # shot does, a model that is not there, a key the layer does not read, an ease that is no name of its table (and not
  # "constructor" as a model or an ease: every object has one); FILM.three without three/ says how to get it
  printf '%s\n' 'Object.assign(FILM, { width: 160, height: 90, timeline: false, duration: 3, grain: 0, fadeOut: 0, images: {},' \
    '  three: { models: { box: "assets/models/box.glb" } } });' \
    'const SHOTS = [{ id: "S01", at: 0, three: { play: { box: "bend" }, show: ["box", "crate", "constructor"] }, draw() {} },' \
    '  { id: "S02", at: 1.5, three: { play: { box: "wave" }, spin: 1, cam: { from: { pos: [0, 1, 4] }, to: { pos: [1, 1, 4] }, ease: "constructor" } }, draw() {} }];' > "$p/src/50-shots.js"
  a=$(vh frames "$p" --at 1 --soft-gl --out "$t/f" 2>&1); rc=$?
  rm -rf "$p/three"
  b=$(vh frames "$p" --at 1 --soft-gl --out "$t/f" 2>&1); rc2=$?
  case "$rc:$rc2:$a|$b" in 2:2:*'no model "crate"'*'"bend" is 1.00 s; played once from 0.00 s'*"has spin, which the layer does not read"*'has no clip "wave" (its clips: bend, lift'*"|"*"three/layer.js did not load"*"--engine canvas-film --three"*)
      if grep -q -F '.ease: linear, sine, inOut, in, out, not "constructor"' <<<"$a" && grep -q -F 'no model "constructor"' <<<"$a"
      then ok "the Three.js layer's ready: a missing clip, a clip that stops before its shot, an unknown model, key and ease (\"constructor\" as a model and an ease too), all at once (exit 2); FILM.three without three/ says how to get it"
      else bad "the Three.js layer's ready took \"constructor\" for a model or an ease: $(printf '%s' "$a" | tail -c 500)"; fi ;;
    *) bad "the Three.js layer's ready ($rc, $rc2): $a | $b" ;; esac
  rm -rf "$t"
}
