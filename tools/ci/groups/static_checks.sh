# shellcheck shell=bash

static_checks() {
  local f n out
  # shell: parse with the bash that will run it, lint, and ban commands that only exist on one platform
  n=0; while IFS= read -r f; do "$VH_BASH" -n "$f" || { bad "bash -n $f"; n=$((n + 1)); }; done < <(files bin/vh '*.sh')
  [ $n = 0 ] && ok "shell syntax ($("$VH_BASH" -c 'echo $BASH_VERSION'))"
  # the system's bash too, on a machine whose first bash is another: CI's macOS job runs this very file under bash 3.2, which reads a heredoc
  # inside $( ) as shell (a \' in a Python string there opens a quote): it would stop at the first line, where a run here says nothing
  if [ -x /bin/bash ] && [ "$(/bin/bash -c 'echo $BASH_VERSION')" != "$("$VH_BASH" -c 'echo $BASH_VERSION')" ]; then
    n=0; while IFS= read -r f; do /bin/bash -n "$f" || { bad "/bin/bash -n $f"; n=$((n + 1)); }; done < <(files bin/vh '*.sh')
    [ $n = 0 ] && ok "shell syntax, the system's bash ($(/bin/bash -c 'echo $BASH_VERSION'))"
  fi
  if command -v shellcheck >/dev/null; then
    if out=$(files bin/vh '*.sh' | xargs shellcheck -S warning 2>&1); then ok "shellcheck -S warning"; else echo "$out"; bad "shellcheck"; fi
  else skip "shellcheck" "not installed; CONTRIBUTING.md shows how to run it through uv"; fi
  # BSD-only or GNU-only flags, matched where a command starts: a statement start, a pipe, after if / while / until / do /
  # then / else, after `{`, `(`, `!` or a case arm, and behind a wrapper (xargs, sudo, exec, env, time, nohup, nice, command)
  # with its flags, VAR=value tokens or arguments. A small quote-aware scanner blanks comments, single-quoted strings,
  # double-quoted strings without $ or backticks, and heredoc bodies first (line numbers kept): a heredoc opens only at a
  # `<<name` outside quotes and comments with whitespace before it (not `<<<`, `1<<n` or a `<<EOF` in a comment), and its
  # terminator is matched ignoring leading tabs and trailing blanks, so a stray `<<` cannot blank the rest of a file.
  # A line may opt out with a trailing "# portable-ok: <why>"
  local np='(^|[;&|(){}!`]|\$\()[[:space:]]*((if|while|until|do|then|else|elif|xargs|sudo|exec|env|time|nohup|nice|command)([[:space:]]+(-[^[:space:]]*|[A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*|[A-Za-z0-9_.{}-]+))*[[:space:]]+)*(sed -i|stat -[cf] |md5 -q|md5sum|readlink -f|grep -[a-zA-Z]*P|date -[djv] |xargs -r|find [^;|]*-printf|base64 -D|sort -V|tac( |$))'   # portable-ok: the list itself
  local awkprog=''; IFS= read -r -d '' awkprog <<'AWK' || true   # a heredoc, not $(…): the awk text has a backtick
BEGIN { term = "" }
term != "" { t = $0; sub(/^\t+/, "", t); sub(/[ \t]+$/, "", t); if (t == term) term = ""; print ""; next }
/portable-ok/ { print ""; next }
{ line = $0; out = ""; q = ""; buf = ""; n = length(line); i = 1
  while (i <= n) {
    c = substr(line, i, 1)
    if (q == "") {
      if (c == "#" && (i == 1 || substr(line, i - 1, 1) ~ /[ \t;]/)) break
      if (c == "\\") { out = out c substr(line, i + 1, 1); i += 2; continue }
      if (c == "'" || c == "\"") { q = c; buf = ""; i++; continue }
      if (c == "<" && substr(line, i, 2) == "<<" && substr(line, i + 2, 1) != "<" && (i == 1 || substr(line, i - 1, 1) ~ /[ \t]/)) {
        rest = substr(line, i + 2); sub(/^-/, "", rest)
        if (match(rest, /^["']?[A-Za-z_][A-Za-z0-9_]*/)) { term = substr(rest, RSTART, RLENGTH); gsub(/["']/, "", term) }
      }
      out = out c; i++
    } else {
      if (q == "\"" && c == "\\") { buf = buf c substr(line, i + 1, 1); i += 2; continue }
      if (c == q) { out = out ((q == "\"" && buf ~ /[$`]/) ? q buf q : q q); q = ""; i++; continue }
      buf = buf c; i++
    }
  }
  print out }
AWK
  out=$(while IFS= read -r f; do awk "$awkprog" "$f" | grep -n -E "$np" | sed "s#^#$f:#"; done < <(files bin/vh '*.sh'))
  if [ -n "$out" ]; then echo "$out"; bad "non-portable shell commands (use a helper that works with both BSD and GNU tools)"
  else ok "no BSD-only / GNU-only shell commands"; fi
  # python: compile everything, then pyflakes when available
  n=0; while IFS= read -r f; do python3 -m py_compile "$f" 2>/dev/null || { bad "py_compile $f"; n=$((n + 1)); }; done < <(files 'tools/*.py' 'styles/_swatch/*.py' 'styles/*/swatch.py')
  [ $n = 0 ] && ok "python syntax"
  if python3 -m pyflakes --version >/dev/null 2>&1; then
    if out=$(files 'tools/*.py' 'styles/_swatch/*.py' 'styles/*/swatch.py' | xargs python3 -m pyflakes 2>&1); then ok "pyflakes"; else echo "$out"; bad "pyflakes"; fi
  else skip "pyflakes" "not installed; CONTRIBUTING.md shows how to run it through uv"; fi
  # Blender style scenes: the static check render.sh runs before Blender (no os, subprocess, open, random, handlers …),
  # and the GPL header every file that imports bpy carries (engines/blender.md, "许可证")
  n=0; while IFS= read -r f; do
    python3 styles/_swatch/blender_prep.py scan "$f" || { bad "blender_prep.py scan $f"; n=$((n + 1)); }
  done < <(files 'styles/*/swatch.py')
  out=$(files '*.py' | python3 "$ROOT/tools/ci/py/static_checks/blender_gpl_header.py")
  [ -z "$out" ] || { echo "$out" | sed 's/$/: imports a Blender module but has no GPL-3.0-or-later SPDX header in its first 3 lines/'; n=$((n + 1)); bad "GPL header on Blender scripts"; }
  [ $n = 0 ] && ok "Blender scenes: static check and GPL headers"
  # js: node --check detects ES modules by syntax (node ≥ 22)
  n=0; while IFS= read -r f; do node --check "$f" 2>/dev/null || { node --check "$f"; bad "node --check $f"; n=$((n + 1)); }; done < <(files '*.js' '*.mjs')
  [ $n = 0 ] && ok "js syntax"
  if python3 tools/audio/test_music_clock.py; then ok "music clock: JS/Python agree on bar time and invalid maps"; else bad "music clock"; fi
  if python3 tools/audio/test_time_map.py; then ok "time map: JS/Python agree on maps and every kind of time reference; events.json headers; time_map.py check"; else bad "time map"; fi
  # the example time-map solver (engines/canvas-film/examples): its synthetic spec solves to a map timemap check takes, and
  # a card's text made longer between two fixed points (a pin at 15 s, a segment end at 32 s) moves knots in that span alone
  local ex="$ROOT/engines/canvas-film/examples" d; d=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  if python3 "$ex/time-map-solve.py" "$ex/time-map-spec.json" "$d/a.map.json" >/dev/null && vh timemap check "$d/a.map.json" >/dev/null \
    && python3 "$ROOT/tools/ci/py/static_checks/time_map_solver.py" "$ex/time-map-solve.py" "$ex/time-map-spec.json" "$d" </dev/null
  then ok "time-map solver example: its spec solves to a map timemap check takes; an edit between two pins moves that span's knots alone"
  else bad "time-map solver example (engines/canvas-film/examples/time-map-solve.py)"; fi
  rm -rf "$d"
  # media: videos live in the GitHub releases "media" and "styles-media" (tools/media.txt, tools/fetch_media.sh), so a
  # clone stays small; a style's 2 s preview.mp4 and the 33 older 5 s swatches are the exception (bin/vh style check, in
  # style_checks, holds a spec-2 swatch.mp4 out of git). No file over 8 MB either.
  out=$(files | while IFS= read -r f; do
      lc=$(printf '%s' "$f" | tr '[:upper:]' '[:lower:]')   # [[ ]], not case: bash 3.2 can't parse case inside $( ); lower-cased: .GIF too
      if [[ ! "$f" =~ ^styles/[^/]+/media/(swatch|preview)\.mp4$ && "$lc" =~ \.(mp4|mov|webm|mkv|gif)$ ]]; then echo "$f: a video (put it in the media release, see tools/fetch_media.sh)"; continue; fi
      if [ -f "$f" ]; then s=$(wc -c < "$f"); [ "$s" -gt 8000000 ] && echo "$f: $((s / 1000000)) MB, over 8 MB"; fi
    done)
  if [ -n "$out" ]; then echo "$out"; bad "videos or large files in git"; else ok "no videos or files over 8 MB in git"; fi
  # every read of a service's key goes through tools/keys.py (tools/ci/py/static_checks/keyreads.py; it ran with Studio's settings page
  # until Studio left this repository)
  if out=$(python3 "$ROOT/tools/ci/py/static_checks/keyreads.py" 2>&1); then ok "keys: $out"; else bad "keys: $out"; fi
  # one way to find a module and one name for each (tools/ci/py/static_checks/module_paths.py): sys.path written only by
  # a package's header or CI's tools/, a module of tools/assets, audio, model3d, scout or web imported with its package
  if out=$(python3 "$ROOT/tools/ci/py/static_checks/module_paths.py" 2>&1 </dev/null); then ok "modules: $out"; else echo "$out"; bad "modules: found one way, named one way"; fi
  # cross-platform primitives: fcntl / O_NOFOLLOW only in tools/ovh_filelock.py, killpg / getpgid only in tools/procutil.py,
  # plus behavioral tests for ovh_filelock, procutil, platform_env and keys' wincred backend
  if out=$(python3 "$ROOT/tools/ci/py/static_checks/portable_primitives.py" 2>&1 </dev/null); then ok "portable primitives: $out"; else echo "$out"; bad "portable primitives"; fi
  # cross-platform browser CDP transport & Node path hygiene (WebSocket CDP stub, 12 MB frame, stuck kill, fileURLToPath guard)
  if out=$(python3 "$ROOT/tools/ci/py/static_checks/browser_portable.py" 2>&1 </dev/null); then ok "browser portable: $out"; else echo "$out"; bad "browser portable"; fi
  # cross-platform ovh Python CLI parity (wrappers, doctor, new, style apply, platform default TTS)
  if out=$(python3 "$ROOT/tools/ci/py/static_checks/cli_portable.py" 2>&1 </dev/null); then ok "cli portable: $out"; else echo "$out"; bad "cli portable"; fi
  if out=$(python3 "$ROOT/tools/ci/py/static_checks/packs_portable.py" 2>&1 </dev/null); then ok "packs portable: $out"; else echo "$out"; bad "packs portable"; fi
  if out=$(python3 "$ROOT/tools/ci/py/static_checks/bench_portable.py" 2>&1 </dev/null); then ok "bench portable: $out"; else echo "$out"; bad "bench portable"; fi
  if out=$(python3 "$ROOT/tools/ci/py/static_checks/strategy_portable.py" 2>&1 </dev/null); then ok "strategy portable: $out"; else echo "$out"; bad "strategy portable"; fi
  if command -v ffmpeg >/dev/null && command -v ffprobe >/dev/null; then
    if out=$(python3 "$ROOT/tools/ci/py/static_checks/av_review_portable.py" 2>&1 </dev/null); then ok "av-review portable: $out"; else echo "$out"; bad "av-review portable"; fi
  else skip "av-review portable" "needs ffmpeg and ffprobe"; fi
  if out=$(python3 "$ROOT/tools/ci/py/static_checks/sound_packs_portable.py" 2>&1 </dev/null); then ok "sound packs: $out"; else echo "$out"; bad "sound packs"; fi
  if out=$(VH_BASH="$VH_BASH" python3 "$ROOT/tools/ci/py/static_checks/video_types_portable.py" 2>&1 </dev/null); then ok "video types: $out"; else echo "$out"; bad "video types"; fi
  if out=$(python3 "$ROOT/tools/ci/py/static_checks/showcase_starters_portable.py" 2>&1 </dev/null); then ok "showcase starters: $out"; else echo "$out"; bad "showcase starters"; fi
  if out=$(VH_BASH="$VH_BASH" python3 "$ROOT/tools/ci/py/static_checks/engine_cache_portable.py" 2>&1 </dev/null); then ok "engine cache: $out"; else echo "$out"; bad "engine cache"; fi
}
