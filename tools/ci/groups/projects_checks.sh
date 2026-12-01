# shellcheck shell=bash

projects_checks() {   # bin/vh projects and a project's identity: what bin/vh new writes, what a read leaves alone, --assign, a moved
  # folder, a broken project as one row, what is not walked into, and the time on 30 projects
  local t a b rc i base
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); t=$(cd "$t" && pwd -P); base="$t/many"; mkdir -p "$base"   # (a row's path is the real one, as status has it)
  # bin/vh new writes the identity; status and new --json say the id; an older project has none, and reading writes nothing
  a=$(OVH_PROJECTS="$base" vh new math ci-one --json 2>/dev/null)
  mkdir -p "$base/old-one"; printf '# BRIEF：旧项目\n- Effort: quick\n' > "$base/old-one/BRIEF.md"
  mkdir -p "$base/out/skipped" "$base/old-one/out/x" "$base/node_modules/y" "$base/.hidden/z"
  for i in out/skipped old-one/out/x node_modules/y .hidden/z; do printf '# BRIEF\n' > "$base/$i/BRIEF.md"; done
  mkdir -p "$base/group/docs"; printf '# BRIEF：放在 docs 里\n' > "$base/group/docs/BRIEF.md"
  find "$base" | sort > "$t/before"
  b=$(OVH_PROJECTS="$base" vh projects --json 2>&1); rc=$?
  OVH_PROJECTS="$base" vh projects >"$t/human" 2>&1 || rc=$?
  find "$base" | sort > "$t/after"
  if [ $rc = 0 ] && cmp -s "$t/before" "$t/after" && python3 "$ROOT/tools/ci/py/projects_checks/projects_list.py" "$a" "$b" "$base" </dev/null
  then ok "projects: bin/vh new writes .ovh/project.json and says the id; the list has every folder holding BRIEF.md (not in out/, node_modules, hidden folders), with its state, next step and last activity; an older project's id is null; listing writes nothing"
  else bad "bin/vh projects (exit $rc): $(printf '%s' "$a$b" | tail -c 500) $(diff "$t/before" "$t/after" | head -5)"; fi
  # --assign writes the missing ones and no other; again changes nothing; a moved folder keeps its id; a copy is said
  OVH_PROJECTS="$base" vh projects --assign --json > "$t/a1" 2>&1; rc=$?
  OVH_PROJECTS="$base" vh projects --assign --json > "$t/a2" 2>&1
  mv "$base/old-one" "$base/moved-one"
  OVH_PROJECTS="$base" vh projects --json > "$t/a3" 2>&1
  cp -R "$base/moved-one" "$base/copied-one"
  OVH_PROJECTS="$base" vh projects --json > "$t/a4" 2>&1
  if [ $rc = 0 ] && python3 "$ROOT/tools/ci/py/projects_checks/projects_assign.py" "$t" "$base" </dev/null
  then ok "projects --assign: gives only the projects without one an id, again changes nothing; a moved folder keeps its id; a copied folder is said (same_id_as)"
  else bad "bin/vh projects --assign (exit $rc): $(tail -c 300 "$t/a1") $(tail -c 300 "$t/a4")"; fi
  rm -rf "$base/copied-one"
  # a project that cannot be read: one row with an error, the others as they were; the same through a real one, a BRIEF with no read permission
  a=$(python3 "$ROOT/tools/ci/py/projects_checks/projects_unreadable.py" "$base" </dev/null 2>&1)
  [ "$a" = ok ] && ok "projects: a project that cannot be read is one row with an error, and the list goes on" || bad "projects on a broken project: $a"
  # a --root: added to the list, the same folder twice is one row; one that is not there is a usage error; the current film
  mkdir -p "$t/other/p2/out" "$t/empty"; printf '# BRIEF：另一个\n- Effort: quick\n' > "$t/other/p2/BRIEF.md"; : > "$t/other/p2/out/final.mp4"
  a=$(OVH_PROJECTS="$t/empty" vh projects --root "$t/other" --root "$t/other/" --json 2>&1); rc=$?
  b=$(OVH_PROJECTS="$t/empty" vh projects --root "$t/nope" 2>&1); i=$?
  if [ $rc = 0 ] && [ $i = 2 ] && python3 "$ROOT/tools/ci/py/projects_checks/projects_root.py" "$a" </dev/null
  then ok "projects --root: looked in too, the same folder once; the film it names; a root that is not there is a usage error (exit 2)"
  else bad "bin/vh projects --root (exit $rc, $i): $(printf '%s' "$a$b" | tail -c 400)"; fi
  # a record of a later version is left as it is and said; a link and its folder go by the folder's name; an empty --root is refused; a name that is not UTF-8 prints
  a=$(python3 "$ROOT/tools/ci/py/projects_checks/projects_records.py" "$VH_BASH" "$ROOT" "$t" </dev/null 2>&1)
  [ "$a" = ok ] && ok "projects: a record of a later version is left as it is and said; a folder and a link to it go by the folder's name; an empty --root is a usage error; a name that is not UTF-8 prints" \
    || bad "bin/vh projects on odd trees: $(printf '%s' "$a" | tail -c 900)"
  # the time: 30 projects, each with a log of a few hundred lines
  mkdir -p "$t/thirty"
  python3 "$ROOT/tools/ci/py/projects_checks/thirty_projects.py" "$t/thirty" </dev/null
  a=$(OVH_PROJECTS="$t/thirty" vh projects --json 2>&1); rc=$?
  if [ $rc = 0 ] && python3 "$ROOT/tools/ci/py/projects_checks/projects_speed.py" "$a" </dev/null
  then ok "projects: 30 projects with logs of 400 lines stay quick (a bound for a slow runner, 15 s)"
  else bad "bin/vh projects on 30 projects (exit $rc): $(printf '%s' "$a" | tail -c 300)"; fi
  # one film, or a few, named: a row each, the one projects.row makes
  mkdir "$t/named"
  if a=$(python3 "$ROOT/tools/ci/py/projects_checks/projects_named.py" "$VH_BASH" "$ROOT" "$t/named" </dev/null 2>&1)
  then ok "projects <project>… --json: a row each, row()'s, in the listing's record with no roots ($a: the showcase films and the review fixtures); the order given, a folder once, --assign; no project or with --root: exit 2"
  else bad "projects with films named: $(printf '%s' "$a" | tail -c 900)"; fi
  rm -rf "$t"
}
