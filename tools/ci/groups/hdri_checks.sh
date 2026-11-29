# shellcheck shell=bash

hdri_checks() {   # bin/vh hdri (tools/assets/hdri.py) on Poly Haven's answers recorded in their shape (tools/assets/fixtures/hdri:
  # the lists trimmed, the files synthetic, a 128 x 64 test sky), no network; then build-up's three painter under that sky
  # in the Three.js layer (components/build-up/sample/three-film.js at 160 x 90, software WebGL)
  local t p a b c d e rc rc2 rc3 rc4 fx=tools/assets/fixtures/hdri
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  vh new short tw --engine canvas-film --three --dir "$t" >/dev/null 2>&1; p=$(ls -d "$t"/*-tw 2>/dev/null)
  [ -n "$p" ] || { bad "hdri: no project to get into (bin/vh new … --three)"; rm -rf "$t"; return; }
  a=$(vh hdri search sky --category outdoor --json --offline "$fx" 2>/dev/null); rc=$?
  b=$(vh hdri get "$p" studio_small_09 --json --offline "$fx" 2>/dev/null); rc2=$?
  c=$(vh hdri get "$p" studio_small_09 --offline "$fx" 2>&1; vh hdri get "$p" studio_small_09 --format exr --offline "$fx" 2>&1); rc3=$?
  d=$(vh hdri get "$p" sunflowers_puresky --res 1k --offline "$fx" 2>&1); rc4=$?
  e=$(for x in "get $p rock_wall_08" "get $p no_such_hdri" "get $p studio_small_09 --res 8k" "nope"; do
        # shellcheck disable=SC2086   # each line is the arguments, split on purpose
        vh hdri $x --offline "$fx" 2>&1; echo "exit $?"; done; vh hdri search sky --offline "$t/none" 2>&1; echo "exit $?")
  if [ "$rc:$rc2:$rc3:$rc4" = "0:0:0:1" ] && python3 - "$p" "$a" "$b" "$c" "$d" "$e" <<'PY'
import hashlib, json, sys
sys.path.insert(0, "tools/assets")
import ledger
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
PY
  then ok "hdri: Poly Haven's HDRIs by words and category, most downloaded first; get puts one in assets/hdri/<id>/ under Poly Haven's name, md5 checked, on record (CC0, page, authors, sha256: a valid record) with FILM.three.env's line; the same again is left as it is, an EXR beside it; a wrong md5 is deleted (1); a texture, an unknown id or size, an unknown subcommand: 2"
  else bad "hdri ($rc, $rc2, $rc3, $rc4): $(printf '%s' "$c$d" | tail -c 400)"; fi
  # build-up in the Three.js layer: the tower a floor at a time under the test sky (env and background from the HDRI just
  # got, the light from a copy of it 64 px across: the layer's box filter on the GPU), the pieces an InstancedMesh the
  # component's three painter sets each frame; a second shot puts the sun out in its pose, and the sky alone lights the
  # tower; any order, another browser
  vh components add "$p" build-up >/dev/null && cp components/build-up/sample/three-film.js "$p/src/50-shots.js" \
    && printf '%s\n' 'Object.assign(FILM, { width: 160, height: 90, duration: 8 });' 'FILM.three.envLight = 64;' \
      'SHOTS.push({ id: "S02", at: 6, three: { pose(t, s, W3) { BUILD.three(MESH, BUILD.state(TOWER, 99), TOWER, THREE); W3.scene.getObjectByName("light0").intensity = 0; } }, draw() {} });' \
      >> "$p/src/50-shots.js"
  a=$(vh determinism "$p" --at 0.2,2.5,5.9,7 --soft-gl --out "$t/d" 2>&1); rc=$?
  case "$rc:$a" in 2:*"needs a headless Chrome"*) no_chrome "build-up in the Three.js layer"; rm -rf "$t"; return ;; esac
  case "$rc:$a" in *"no WebGL2 for the Three.js layer"*) no_webgl "build-up in the Three.js layer"; rm -rf "$t"; return ;; esac
  if [ $rc = 0 ] && printf '%s' "$a" | grep -q "determinism: holds" && ! cmp -s "$t/d/A-t0000.200.png" "$t/d/A-t0002.500.png" \
     && px_are "$t/d/A-t0000.200.png" 'P[0][2] > P[0][0] + 8 and not P[1][0] > P[1][2] + 40' 80,3 80,45 \
     && px_are "$t/d/A-t0005.900.png" 'P[0][0] > P[0][2] + 40' 80,45 \
     && px_are "$t/d/A-t0007.000.png" 'max(P[0]) > 24' 80,45
  then ok "build-up in the Three.js layer: a tower a floor at a time (its three painter on an InstancedMesh, set from t) under an HDRI that lights it (the sun out, it still does) and shows behind it, the light from a smaller copy, the same in any order and another browser (determinism, --soft-gl)"
  else bad "build-up in the Three.js layer (exit $rc): $(printf '%s' "$a" | tail -c 600)"; fi
  # an EXR (fixture.py's, a real OpenEXR of the same sky) through EXRLoader, shown sharp behind a box that nothing lights:
  # no lights and envIntensity 0 leave it black; one page, one frame
  cp -R "$p" "$t/exr" && printf '%s\n' 'Object.assign(FILM, { width: 160, height: 90, timeline: false, duration: 2, grain: 0, fadeOut: 0, images: {},' \
    '  three: { env: "assets/hdri/studio_small_09/studio_small_09_2k.exr", envIntensity: 0, lights: [], background: "env", camera: { pos: [0, 1.5, 6], at: [0, 2.5, 0], fov: 50 },' \
    '    build({ THREE, scene }) { const m = new THREE.Mesh(new THREE.BoxGeometry(2, 2, 2), new THREE.MeshStandardMaterial({ color: "#ffffff" })); m.position.y = 2.5; scene.add(m); } } });' \
    'const SHOTS = [{ id: "S01", at: 0, three: {}, draw() {} }];' > "$t/exr/src/50-shots.js"
  a=$(vh frames "$t/exr" --at 1 --soft-gl --out "$t/fx" 2>&1); rc=$?
  # a machine without the template's CJK faces (the Linux runner) draws in a fallback and says so, which is exit 1; that
  # alone is fine here (no text on this page), as in the canvas-film template's frames
  if [ $rc = 1 ] && printf '%s' "$a" | grep -q 'fonts this machine does not have' \
    && ! printf '%s\n' "$a" | grep -E 'while loading:|^  t=[0-9.]+ s:|just after the last frame' | grep -qv 'fonts this machine does not have'; then rc=0; fi
  if [ $rc = 0 ] && px_are "$t/fx/film-t0001.000.png" 'max(P[0]) <= 12 and P[1][2] > P[1][0] + 8 and P[2][0] > P[2][2] + 8' 80,45 80,3 80,88
  then ok "the Three.js layer: an EXR read and shown sharp behind (its sky above, its ground below); no lights and envIntensity 0 leave the box black"
  else bad "an EXR in the Three.js layer (exit $rc): $(printf '%s' "$a" | tail -c 600)"; fi
  rm -rf "$t"
}
