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
  if [ "$rc:$rc2:$rc3" = "0:1:0" ] && python3 "$ROOT/tools/ci/py/model3d_checks/model3d_test_model.py" "$a" "$b" "$c" </dev/null
  then ok "model3d check: the test model's triangles, vertices, texture (size, format, use), joints, clips and lengths, box in metres, origin and up; --tier prop with --max-faces and --max-texture fails it (exit 1); 100 times its size is said"
  else bad "model3d check ($rc, $rc2, $rc3): $(printf '%s' "$a" | tail -c 300) | $(printf '%s' "$b" | tail -c 300) | $(printf '%s' "$c" | tail -c 300)"; fi
  # what the Three.js layer cannot load fails (Draco required, an image not beside a .gltf); two clips of one name warn; a
  # file that is no glTF is a failed check (1), a usage error 2 (no file, a bad tier, gen: not here yet)
  python3 "$ROOT/tools/ci/py/model3d_checks/model3d_load_failures.py" "$t" </dev/null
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
  if python3 "$ROOT/tools/ci/py/model3d_checks/model3d_malformed.py" "$VH_BASH|$ROOT/bin/vh" "$t" </dev/null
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
  if [ "$rc:$rc2:$rc3" = "0:1:1" ] && python3 "$ROOT/tools/ci/py/model3d_checks/model3d_blender.py" "$a" "$b" "$c" </dev/null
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
  if python3 "$ROOT/tools/ci/py/model3d_checks/three_notice.py" </dev/null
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
