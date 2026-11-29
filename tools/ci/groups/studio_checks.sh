# shellcheck shell=bash

studio_checks() {   # bin/vh studio, now that Studio is installed apart from this clone (tools/studio_link.py): what it finds and says
  # with no Studio, an OVH Studio icon left on this clone, a stand-in preview it hands a film to (its projects/ made a link to this
  # clone's films, $OVH_PROJECTS set), a preview with films of its own, $OVH_STUDIO, an old launcher's --icon, --install's refusals;
  # bin/vh version. No network, no window: the preview is a stand-in script
  local t h e a b rc rc2 rc3
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); t=$(cd "$t" && pwd -P); h="$t/home"
  mkdir -p "$h" "$t/films/2026-01-01-one" "$t/mine/bin"; printf '# BRIEF\n' > "$t/films/2026-01-01-one/BRIEF.md"
  e=(env -u OVH_STUDIO HOME="$h" XDG_DATA_HOME="$h/.local/share" OVH_PROJECTS="$t/films" OVH_STUDIO_PREVIEW_DIR="$t/preview")
  a=$("${e[@]}" "$VH_BASH" "$ROOT/bin/vh" studio --where --json 2>/dev/null); "${e[@]}" "$VH_BASH" "$ROOT/bin/vh" studio one --json > "$t/o1" 2>/dev/null; rc=$?
  if [ $rc = 1 ] && python3 - "$a" "$t/o1" <<'PY'
import json, sys
a, b = json.loads(sys.argv[1]), json.load(open(sys.argv[2]))
sys.exit(0 if a["state"] == "missing" and a["studio"] is None and "bin/vh studio --install" in a["note"] and b["error"]["code"] == "missing_tool" else 1)
PY
  then ok "studio with no Studio here: --where says missing and how to get it; opening a film is exit 1, missing_tool"; else bad "studio with no Studio (exit $rc): $a"; fi
  # an icon v0.10.0 made, that opens this clone (which no longer has Studio)
  if [ "$(uname -s)" = Darwin ]; then mkdir -p "$h/Applications/OVH Studio.app/Contents/Resources"
    printf '{"version": 1, "repo": "%s", "kind": "shell"}' "$ROOT" > "$h/Applications/OVH Studio.app/Contents/Resources/ovh-studio.json"
  else mkdir -p "$h/.local/share/applications"; printf '[Desktop Entry]\nName=OVH Studio\nX-OVH-Repo=%s\n' "$ROOT" > "$h/.local/share/applications/ovh-studio.desktop"; fi
  a=$("${e[@]}" "$VH_BASH" "$ROOT/bin/vh" studio --where 2>/dev/null)
  b=$("${e[@]}" "$VH_BASH" "$ROOT/bin/vh" studio --icon open --json 2>/dev/null); rc=$?
  "${e[@]}" "$VH_BASH" "$ROOT/bin/vh" studio --icon quit >/dev/null 2>&1; rc2=$?
  case "$a" in "studio: icon_stale · "*"still opens this folder, which no longer has Studio: bin/vh studio --install"*) a=ok ;; esac
  if [ "$a" = ok ] && [ $rc = 1 ] && [ $rc2 = 0 ] && case "$b" in *'"missing_tool"'*) true ;; *) false ;; esac
  then ok "studio: an icon left on this clone is icon_stale with the fix; an old launcher's --icon open says how to get Studio (exit 1), --icon quit is 0"
  else bad "studio with an icon left on this clone: $a | --icon open exit $rc: $b | --icon quit exit $rc2"; fi
  # a stand-in preview: what it is handed, its projects/ made a link to this clone's films
  mkdir -p "$t/preview/bin" "$t/preview/tools/desk" "$t/preview/projects"; : > "$t/preview/tools/desk/studio.py"; printf 'the preview\n' > "$t/preview/projects/README.md"
  printf '#!/bin/sh\nprintf "%%s\\n" "$OVH_CORE" "$OVH_PROJECTS" "$@" > "%s/called"\n' "$t" > "$t/preview/bin/vh"; chmod +x "$t/preview/bin/vh"
  "${e[@]}" "$VH_BASH" "$ROOT/bin/vh" studio one > /dev/null 2>"$t/err"; rc=$?
  "${e[@]}" "$VH_BASH" "$ROOT/bin/vh" studio --icon open > /dev/null 2>&1; rc2=$?; b=$(tr '\n' '|' < "$t/called")
  if [ $rc = 0 ] && [ -L "$t/preview/projects" ] && [ "$(cd "$t/preview/projects" && pwd -P)" = "$(cd "$t/films" && pwd -P)" ] && [ $rc2 = 0 ] \
     && [ "$b" = "$(cd "$ROOT" && pwd -P)|$t/films|studio|--icon|open|" ] && grep -q 'still opens this folder' "$t/err"
  then ok "studio: a film is handed to the preview by its full path with \$OVH_CORE and \$OVH_PROJECTS set; its projects/ becomes a link to this clone's films; an old launcher's --icon goes on to it"
  else bad "studio with a stand-in preview (exit $rc, $rc2): called $b; projects/ $(ls -ld "$t/preview/projects" 2>&1)"; fi
  a=$("${e[@]}" "$VH_BASH" "$ROOT/bin/vh" studio one >/dev/null 2>&1; tr '\n' '|' < "$t/called")
  [ "$a" = "$(cd "$ROOT" && pwd -P)|$t/films|studio|$t/films/2026-01-01-one|" ] && ok "studio <film>: the stand-in got this clone, its films and the film's full path" || bad "studio <film>: the stand-in got $a"
  # a preview that keeps films of its own: left as it is, and said
  rm "$t/preview/projects"; mkdir -p "$t/preview/projects/2026-02-02-made-there"; printf '# BRIEF\n' > "$t/preview/projects/2026-02-02-made-there/BRIEF.md"
  "${e[@]}" "$VH_BASH" "$ROOT/bin/vh" studio one >/dev/null 2>"$t/err"; rc=$?
  a=$("${e[@]}" "$VH_BASH" "$ROOT/bin/vh" studio --where --json 2>/dev/null)
  if [ $rc = 0 ] && [ ! -L "$t/preview/projects" ] && [ -f "$t/preview/projects/2026-02-02-made-there/BRIEF.md" ] && grep -q 'of its own' "$t/err" \
     && python3 -c 'import json, sys; d = json.loads(sys.argv[1]); sys.exit(0 if d["preview_films"] == ["2026-02-02-made-there"] and "move them into" in d["note"] else 1)' "$a"
  then ok "studio: a preview with films of its own keeps its projects/, and --where and the open say which films and where they belong"
  else bad "studio with films in the preview (exit $rc): $a"; fi
  # $OVH_STUDIO: a Studio of your own wins; this clone itself never counts
  printf '#!/bin/sh\necho mine "$@" > "%s/mine-called"\n' "$t" > "$t/mine/bin/vh"; chmod +x "$t/mine/bin/vh"
  OVH_STUDIO="$t/mine" HOME="$h" XDG_DATA_HOME="$h/.local/share" OVH_PROJECTS="$t/films" OVH_STUDIO_PREVIEW_DIR="$t/nowhere" "$VH_BASH" "$ROOT/bin/vh" studio >/dev/null 2>&1; rc=$?
  a=$(OVH_STUDIO="$ROOT" HOME="$h" XDG_DATA_HOME="$h/.local/share" OVH_PROJECTS="$t/films" OVH_STUDIO_PREVIEW_DIR="$t/nowhere" "$VH_BASH" "$ROOT/bin/vh" studio --where --json 2>&1)
  if [ $rc = 0 ] && [ "$(cat "$t/mine-called" 2>/dev/null)" = "mine studio" ] && case "$a" in *"is this clone"*'"studio": null'*) true ;; *) false ;; esac
  then ok "studio: \$OVH_STUDIO names a Studio of your own and wins; \$OVH_STUDIO set to this clone is said and passed over"
  else bad "studio with \$OVH_STUDIO (exit $rc): $(cat "$t/mine-called" 2>&1) | $a"; fi
  # --install leaves a folder that is not a clean v0.10.0 checkout alone
  mkdir -p "$t/notgit"; a=$(HOME="$h" OVH_STUDIO_PREVIEW_DIR="$t/notgit" "$VH_BASH" "$ROOT/bin/vh" studio --install --json 2>/dev/null); rc=$?
  b=$(HOME="$h" OVH_STUDIO_PREVIEW_DIR="$t/notgit" "$VH_BASH" "$ROOT/bin/vh" studio --install --where 2>&1); rc3=$?
  if [ $rc = 1 ] && case "$a" in *'"refused"'*"not a Studio v0.10.0 checkout"*) true ;; *) false ;; esac && [ $rc3 = 2 ] && [ -z "$(ls -A "$t/notgit")" ]
  then ok "studio --install: a folder there that is no v0.10.0 checkout is refused and left as it is; --install with --where is a usage error"
  else bad "studio --install refusal (exit $rc, $rc3): $a | $b"; fi
  # bin/vh version: the release in CITATION.cff, the format and the command table's versions
  a=$(vh version --json); rc=$?
  if [ $rc = 0 ] && python3 - "$a" "$ROOT" <<'PY'
import json, re, sys
d, root = json.loads(sys.argv[1]), sys.argv[2]
cff = re.search(r'^version:\s*"?([^"\s]+)', open(f"{root}/CITATION.cff", encoding="utf-8").read(), re.M).group(1)
sys.exit(0 if d["core"] == cff and d["format"] == json.load(open(f"{root}/tools/artifacts.json"))["version"]
         and d["commands"] == json.load(open(f"{root}/tools/commands.json"))["version"] else 1)
PY
  then ok "version --json: the release from CITATION.cff, the project format and the command table's versions"; else bad "version --json: $a"; fi
  # the names Studio still imports from here (docs/project-format.md, 过渡期): every module on the list imports, every name is there
  (cd "$ROOT" && python3 - > "$t/imports" 2>&1) <<'PY'
import importlib, re, sys
sys.path.insert(0, "tools")
s = open("docs/project-format.md", encoding="utf-8").read()
rows = re.findall(r"^\| `([a-z_.]+)` \| (.+?) \| [^|]+ \|$", s[s.index("## 过渡期"):], re.M)
gone = [f"{m}.{n}" for m, names in rows for n in re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", names) if not hasattr(importlib.import_module(m), n)]
print(f"{len(rows)} modules, {sum(len(re.findall('`', x)) // 2 for _, x in rows)} names" if len(rows) >= 10 and not gone else f"rows {len(rows)}; gone: {gone}")
sys.exit(0 if len(rows) >= 10 and not gone else 1)
PY
  rc=$?; a=$(cat "$t/imports")
  grep -q '^export async function launchTab' "$ROOT/tools/textcheck/browser.mjs" || { rc=1; a="$a; tools/textcheck/browser.mjs exports no launchTab"; }
  if [ $rc = 0 ]; then ok "the names Studio imports from here (docs/project-format.md, 过渡期): $a, each there, and browser.mjs's launchTab"; else bad "Studio's import list (docs/project-format.md, 过渡期): $a"; fi
  rm -rf "$t"
}
