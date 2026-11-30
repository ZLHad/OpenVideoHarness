# shellcheck shell=bash

land_checks() {   # tools/land.py on a made-up repository with a local origin and a stand-in gh (no network): a PR stacked
  # on one squashed since (-s ours, its tree kept), done (the squash's tree, main moved on, --clean), a plain merge on a PR
  # already mergeable, --dry-run, a conflict, main moved on after --after (a plain merge, not -s ours), an ignored file,
  # land-deny (named, not repeated), a batch's several CHANGELOG entries, change notes in changes/ (two PRs that each add
  # one land in turn without a conflict), a release's message over GitHub's limit, and the PRs it refuses
  local t r k m; t=$(mktemp -d "${TMPDIR:-/tmp}/vh-land.XXXXXX")
  cp "$ROOT/tools/ci/py/land_checks/land_on_repos.py" "$t/test.py"
  python3 "$t/test.py" "$t" "$ROOT/tools/land.py" > "$t/out" 2>&1; r=$?
  while IFS=$'\t' read -r k m; do
    case $k in ok) ok "land: $m" ;; bad) bad "land: $m" ;; esac
  done < "$t/out"
  grep -qx end "$t/out" || bad "land: the test stopped (exit $r): $(tail -n 3 "$t/out" | tr '\n' ' ')"
  rm -rf "$t"
}
