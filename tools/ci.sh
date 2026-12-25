#!/usr/bin/env bash
# ci.sh — the repo's own checks: the same run locally before a push and in GitHub Actions (.github/workflows/ci.yml).
#
#   tools/ci.sh                      everything the installed tools allow (shellcheck, pyflakes, ffmpeg are optional locally)
#   tools/ci.sh --smoke              only the bin/vh smoke tests
#   tools/ci.sh --shard i/n          shard i of n: the groups tools/ci-shards.txt deals to it (CI's macOS job runs 1/2 and 2/2)
#   tools/ci.sh --changed [base]     the groups what changed since base (origin/main) needs (tools/ci-paths.txt): for the runs
#                                    while you work; a full run before a push
#   tools/ci.sh --committed [opt]    check HEAD in a clean temporary checkout: what a push sends, not the working tree
#   VH_BASH=/bin/bash tools/ci.sh    run bin/vh and the syntax checks under another bash (macOS ships bash 3.2)
#
# Why each group exists: the v0.2.1 review found macOS-only sed/stat/md5 flags that broke every Linux user, a
# doc/CLI mismatch, and a CLI that exited 0 on typos. These checks keep those from coming back. The groups (the *_checks
# functions, a file each in tools/ci/groups/, with the helpers they share in tools/ci/lib.sh) and the order they run
# in are listed in tools/ci-shards.txt, with their time on CI's macOS runner.
# A run ends with how long it took, each group's seconds and the ten slowest checks.
# Exit status: 0 when every check passed, 1 when any failed (the count is in the last line), 2 when it could not run
# (a usage error; no groups to run).
set -uo pipefail
unset CDPATH   # an exported one could send this relative cd elsewhere (as in bin/vh)
cd "$(dirname "${BASH_SOURCE[0]}")/.." || exit 2
ROOT=$(pwd)
VH_BASH=${VH_BASH:-bash}
export OVH_LOCAL_MD=/dev/null/LOCAL.md   # this machine's LOCAL.md stays out of every check (one that needs it writes its own)
export OVH_PACKS_DIR=/dev/null/packs    # this machine's own packs stay out of every check (one that needs packs sets its own)
export OVH_STRATEGY=/dev/null/strategy   # and the person's strategy ledger with the lessons kept beside it
fails=0
# each check's time: since the check before it, or since its group began (EPOCHREALTIME in bash 5; whole seconds in 3.2)
CI_TIMES=() CI_GROUPS=() CI_LAST=0 CI_NOW=0
skipped=""

# the helpers (tools/ci/lib.sh), then every group (tools/ci/groups/<group>.sh: a group's checks and the helpers only it
# calls). They only define functions; the dispatch below runs the groups. shellcheck checks each file on its own
source "$ROOT/tools/ci/lib.sh"
# shellcheck source=/dev/null
for ci_f in "$ROOT"/tools/ci/groups/*.sh; do source "$ci_f"; done

# the groups (tools/ci-shards.txt): one a line, in the order a full run takes them, with their seconds on CI's macOS runner.
# OVH_CI_SHARDS=<file>: another table (doc_checks runs tools/ci.sh on broken ones)
CI_TABLE=${OVH_CI_SHARDS:-$ROOT/tools/ci-shards.txt}
groups_in() { sed -e 's/#.*//' -e '/^[[:space:]]*$/d' "$1"; }   # groups_in <table>: its lines, comments and blanks left out
groups() { groups_in "$CI_TABLE"; }
shard_of() { # shard_of <i> <n>: the groups of shard i of n, in the table's order. The longest first, each to the shard with
  # the fewest seconds so far (ties: the earlier group, the lower shard), so the same table always deals the same shards
  groups | awk -v i="$1" -v n="$2" '{ name[NR] = $1; w[NR] = $2 + 0; o[NR] = NR }
    END { for (a = 2; a <= NR; a++) { x = o[a]; for (b = a - 1; b >= 1 && w[o[b]] < w[x]; b--) o[b + 1] = o[b]; o[b + 1] = x }
          for (a = 1; a <= NR; a++) { m = 1; for (s = 2; s <= n; s++) if (load[s] < load[m]) m = s; to[o[a]] = m; load[m] += w[o[a]] }
          for (a = 1; a <= NR; a++) if (to[a] == i) print name[a] }'
}
run_groups() { # run_groups <group…>: each group's checks, timed; then how long the run took, each group's seconds as
  # tools/ci-shards.txt takes them (to copy there when the shards drift apart) and the ten slowest checks
  local ci_g ci_g0 ci_t0 s ms m tab=$'\t'   # (ci_…: a group runs in this shell, and what it sets without local lands here)
  clock; ci_t0=$CI_NOW
  for ci_g in "$@"; do
    declare -F "$ci_g" >/dev/null || { bad "${CI_TABLE#"$ROOT"/} names $ci_g, which is no function in tools/ci.sh: nothing of it ran"; continue; }
    clock; ci_g0=$CI_NOW; CI_LAST=$CI_NOW; "$ci_g"; clock; CI_GROUPS+=("$ci_g $(( (CI_NOW - ci_g0 + 500) / 1000 ))")
  done
  s=$(( (CI_NOW - ci_t0 + 500) / 1000 ))
  printf '%s took %d min %02d s. Each group in seconds, as tools/ci-shards.txt takes them:\n' "$CI_RUN" $((s / 60)) $((s % 60))
  printf '  %s\n' ${CI_GROUPS[@]+"${CI_GROUPS[@]}"}
  echo "The ten slowest checks, in seconds (from the check before, or from the start of its group):"
  # (awk reads every line: a head that stops early leaves GNU sort writing into a closed pipe, which it says)
  printf '%s\n' ${CI_TIMES[@]+"${CI_TIMES[@]}"} | sort -t "$tab" -k1,1nr | awk 'NR <= 10' | while IFS="$tab" read -r ms m; do
    printf '  %5d.%d  %s\n' $((ms / 1000)) $((ms % 1000 / 100)) "$m"; done
}
usage="usage: tools/ci.sh [--smoke | --shard i/n | --changed [base] | --committed [--smoke | --shard i/n | --changed [base]]]"
case "${1:-all}" in
  --committed)   # exactly what a push would send: HEAD in a clean temporary checkout, uncommitted changes left out
    shift
    ci_tmp=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX") || exit 2
    # removed when the run ends, and when a Ctrl-C (INT), a stopped task (TERM to the group) or HUP ends it: those used
    # to leave the checkout behind, still registered as a git worktree (about 110 MB). A SIGKILL still does (git worktree prune)
    trap '[ ! -e "$ci_tmp/head" ] || git worktree remove --force "$ci_tmp/head"; rmdir "$ci_tmp"' EXIT
    trap 'exit 130' INT; trap 'exit 143' TERM; trap 'exit 129' HUP
    git worktree add -q --detach "$ci_tmp/head" HEAD || exit 2
    (cd "$ci_tmp/head" && tools/ci.sh "$@"); exit $? ;;
  --shard)   # i/n, 1 <= i <= n
    case "$#:${2:-}" in 2:[1-9]*/[1-9]*) ;; *) echo "$usage" >&2; exit 2 ;; esac
    i=${2%/*} n=${2#*/}
    case "$i$n" in *[!0-9]*) echo "$usage" >&2; exit 2 ;; esac
    [ "$i" -le "$n" ] || { echo "$usage" >&2; exit 2; }
    CI_RUN="Shard $i/$n" list=$(shard_of "$i" "$n") ;;
  --changed)   # the groups what changed since base (origin/main) needs: tools/ci_select.py, by tools/ci-paths.txt
    [ $# -le 2 ] || { echo "$usage" >&2; exit 2; }
    CI_RUN="The run of what changed" list=$(python3 tools/ci_select.py ${2:+"$2"} --why) || exit 2 ;;
  --smoke) [ $# = 1 ] || { echo "$usage" >&2; exit 2; }
    CI_RUN="The smoke tests" list=$(groups | awk '$1 !~ /^(static_checks|doc_checks|readpath_report)$/ { print $1 }') ;;
  all) [ $# -le 1 ] || { echo "$usage" >&2; exit 2; }
    CI_RUN="The run" list=$(groups | awk '{ print $1 }') ;;
  *) echo "$usage" >&2; exit 2 ;;
esac
# Scratch files belong to this CI run.
CI_TMP=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX") || exit 2
CI_TMP=${CI_TMP//\/\//\/}   # TMPDIR may end in a slash
export TMPDIR="$CI_TMP"
export OVH_KEYSTORE=none
unset OVH_PROJECTS
trap 'rm -rf "$CI_TMP"' EXIT
trap 'exit 143' TERM
trap 'exit 129' HUP
trap 'exit 130' INT
# no group to run is never a pass: a table gone, emptied or unreadable would make every run "all checks passed"
[ -n "$list" ] || { echo "tools/ci.sh: no groups to run (${CI_TABLE#"$ROOT"/} is missing or empty, or this shard was dealt none)" >&2; exit 2; }
# shellcheck disable=SC2086   # one group a word
run_groups $list
# a run of some groups says so: a shard, --smoke, --changed or another table passes only what it ran
ci_all=$(groups_in "$ROOT/tools/ci-shards.txt" | wc -l | tr -d ' ') ci_ran=$(printf '%s\n' $list | wc -l | tr -d ' ')
[ "$ci_ran" -lt "$ci_all" ] && printf '\033[33m! Ran %s of the %s groups in tools/ci-shards.txt; tools/ci.sh runs them all, as before a push\033[0m\n' "$ci_ran" "$ci_all"
[ -n "$skipped" ] && printf '\033[33m! skipped, so not checked: %s\033[0m\n' "$skipped"   # said again at the end: a pass is not a pass of these
[ $fails = 0 ] && ok "all checks passed" || printf '\033[31m%s check(s) failed\033[0m\n' "$fails"
# 1, not the count: an exit status is the count modulo 256, and 256 failed checks would have been a pass
[ "$fails" = 0 ] || exit 1
