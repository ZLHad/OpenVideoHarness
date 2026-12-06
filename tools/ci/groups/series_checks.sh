# shellcheck shell=bash

series_checks() {   # bin/vh new --from: the next episode carries the earlier one's spec, style, outline skeleton, STYLE.md,
  # style refs, recipes and sound effects, and its frame, rate and engine unless given; its content is left behind, and so
  # are its length, its outline's times, its budget, effort and director (said instead); a --style given now keeps the
  # episode's own style
  local t p q r u a b rc rc2 rc3 rc4
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  local -x OVH_ENGINE_CACHE="$t/engines"
  hf_standin "$t/sb"; local PATH="$t/sb:$PATH"   # a scaffold, with no network
  OVH_PROJECTS="$t" vh new short ep1 --aspect 16:9 --style risograph >/dev/null 2>&1; p=$(ls -d "$t"/*-ep1)
  python3 "$ROOT/tools/ci/py/series_checks/episode_one_brief.py" "$p" </dev/null
  a=$(OVH_PROJECTS="$t" vh new short ep2 --from ep1 2>&1); rc=$?
  OVH_PROJECTS="$t" vh new short ep3 --from ep1 --aspect 9:16 --effort studio >/dev/null 2>&1; rc2=$?
  OVH_PROJECTS="$t" vh new short ep4 --from no-such-project >/dev/null 2>&1; rc3=$?
  b=$(OVH_PROJECTS="$t" vh new short ep5 --from ep1 --style ink-wash 2>&1); rc4=$?
  q=$(ls -d "$t"/*-ep2 2>/dev/null); r=$(ls -d "$t"/*-ep3 2>/dev/null); u=$(ls -d "$t"/*-ep5 2>/dev/null)
  if [ "$rc:$rc2:$rc3:$rc4" = 0:0:2:0 ] && [ -z "$(ls -d "$t"/*-ep4 2>/dev/null)" ] && python3 "$ROOT/tools/ci/py/series_checks/new_from_episode.py" "$p" "$q" "$r" "$u" </dev/null
  then case "$a|$b" in *"frame    : 1920x1080"*"not kept : Budget 不限 (the last episode's): this one has default"*"not kept : Effort quick"*"not kept : Director hook=own, rest=delegate"*"not kept : the length exactly 60s (1800 frames)"*"carried  : Assets record"*"effort   : standard"*"|"*"style    : --style given"*"the last one had styles/risograph"*)
      ok "new --from: the next episode gets the earlier one's frame, rate, spec, style section, outline skeleton, STYLE.md, style refs, recipes and sound effects (series.json), not its content, its length and outline times, nor its budget, effort and director (said, with the licence policy that came); an option given now wins, --style keeps its own style; a project that is not there is a usage error and leaves nothing" ;;
    *) bad "new --from, its lines: $(printf '%s' "$a$b" | grep -v '^ *next\|^              ' | tail -c 900)" ;; esac
  else bad "new --from (exits $rc:$rc2:$rc3:$rc4): $(printf '%s' "$a$b" | tail -c 400)"; fi
  OVH_PROJECTS="$t" vh new short cf1 --engine canvas-film >/dev/null 2>&1; OVH_PROJECTS="$t" vh new short cf2 --from cf1 >/dev/null 2>&1; rc=$?
  q=$(ls -d "$t"/*-cf2 2>/dev/null)
  if [ "$rc" = 0 ] && [ -f "$q/ENGINE_README.md" ] && grep -q '^- Engine: canvas-film' "$q/BRIEF.md"; then ok "new --from a canvas-film project: the episode is canvas-film too"
  else bad "new --from a canvas-film project (exit $rc)"; fi
  # the components an episode names: a folder with a slots.json is one (components/README.md); lib/ and LICENSES/ are not
  mkdir -p "$t/comps/page-turn" "$t/comps/lib" "$t/comps/LICENSES" "$t/ep/src"
  printf '{"version": 1, "name": "page-turn"}' > "$t/comps/page-turn/slots.json"; : > "$t/comps/lib/core.js"; : > "$t/comps/LICENSES/MIT.txt"
  printf '<script type="module" src="components/lib/global.js"></script>\n<script src="components/page-turn/component.js"></script>\n<!-- components/LICENSES/MIT.txt -->\n' > "$t/ep/src/film.html"
  if [ "$(python3 -c 'import sys; sys.path.insert(0, "tools"); import series; print(series.components_used(sys.argv[1], sys.argv[2]))' "$t/ep" "$t/comps")" = "['page-turn']" ]; then
    ok "new --from: the components an episode uses are the folders with a slots.json, not lib/ or LICENSES/"
  else bad "new --from, the components it lists: $(python3 -c 'import sys; sys.path.insert(0, "tools"); import series; print(series.components_used(sys.argv[1], sys.argv[2]))' "$t/ep" "$t/comps" 2>&1)"; fi
  rm -rf "$t"
}
