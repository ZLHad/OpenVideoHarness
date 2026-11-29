# shellcheck shell=bash

readpath_report() {   # how much an agent reads before it starts, per effort level and type: printed as a baseline, no limit yet
  local out
  if out=$(python3 tools/readpath.py 2>&1); then printf '%s\n' "$out" | sed 's/^/  /'; ok "read path printed above (a baseline; no limit yet)"
  else echo "$out"; bad "tools/readpath.py"; fi
  # what a standard film reads before it starts is less than what it reads by the first draft, and the headings CLAUDE.md's
  # step 2 names are the ones it counts (playbook/01's 总表 and 规格, nothing of the stops): a renamed one stops the table,
  # it does not shrink it
  if out=$(python3 "$ROOT/tools/ci/py/readpath_report/read_path_table.py" </dev/null); then ok "read path: $out"; else bad "read path: $out"; fi
  out=$(python3 -c 'import sys; sys.path.insert(0, "tools"); import readpath; print(len(readpath.upto("playbook/01-pipeline.md", "### 没有这一节")))' 2>&1); [ $? = 1 ] && case "$out" in *"has no heading starting with"*) ok "read path: a heading that is gone stops the table" ;; *) bad "read path, a heading that is gone: $out" ;; esac || bad "read path, a heading that is gone: $out"
}
