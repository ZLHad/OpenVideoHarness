# shellcheck shell=bash
# SC2034 is off in this file: doc_checks sets CI for no_chrome and no_webgl (tools/ci/lib.sh), which read
# it. tools/ci.sh as one file read it there; this file on its own does not
# shellcheck disable=SC2034

doc_checks() {
  local head out bytes
  head=$(head -3 AGENTS.md)
  if [ "$(tail -n +4 AGENTS.md)" = "$(cat CLAUDE.md)" ] && [ -n "$head" ]; then ok "AGENTS.md generated from CLAUDE.md"
  else bad "AGENTS.md is out of sync with CLAUDE.md: run bin/vh sync-agents"; fi
  # Codex reads at most project_doc_max_bytes of AGENTS.md (32768 by default, Codex CLI 0.164) and drops the rest
  # unsaid: the entry files stay under it, and what they outgrow moves into playbook/ (CLAUDE.md says where to read)
  local cb ab; cb=$(wc -c < CLAUDE.md | tr -d ' '); ab=$(wc -c < AGENTS.md | tr -d ' ')
  if [ "$cb" -le 32768 ] && [ "$ab" -le 32768 ]; then ok "CLAUDE.md ($cb bytes) and AGENTS.md ($ab) within the 32768 bytes Codex reads"
  else bad "CLAUDE.md is $cb bytes and AGENTS.md $ab: over the 32768 Codex reads of AGENTS.md (the rest is dropped); move a part into playbook/"; fi
  # the plugin the two marketplaces install (.claude-plugin/marketplace.json for Claude Code, .agents/plugins/marketplace.json
  # for Codex): its skills are skills/'s folders, copied by bin/vh sync-agents; the names agree everywhere; its version moves
  # when the skills change and only then (so a commit that leaves them is no new version)
  out=$(python3 "$ROOT/tools/ci/py/doc_checks/plugin_skills.py" </dev/null 2>&1)
  if [ -z "$out" ]; then ok "the plugin the marketplaces install: skills/'s skill folders, copied whole; one name in the two marketplaces and two manifests; a version that moves with the skills"
  else bad "the plugin: $out"; fi
  sk=$(mktemp -d "${TMPDIR:-/tmp}/vh-skills.XXXXXX");
  # install-skill says when it could not write a stub (exit 1), and the plugin's version follows its skills (tools/plugin_version.py)
  mkdir -p "$sk/g/.claude"; : > "$sk/g/.claude/skills"; HOME="$sk/g" bash bin/vh install-skill claude >/dev/null 2>&1; rg=$?
  pv=$(python3 tools/plugin_version.py --check 2>&1); rpv=$?
  if [ $rg = 1 ] && [ $rpv = 0 ]; then ok "install-skill exits 1 when a stub cannot be written; the plugin's version and skills.sha256 match its skills"
  else bad "install-skill's exit when it cannot write ($rg), the plugin's version ($rpv): $pv"; fi
  rm -rf "$sk"
  bytes=$(wc -c < AGENTS.md)
  if [ "$bytes" -le 32768 ]; then ok "AGENTS.md fits Codex's default 32 KiB project guidance limit ($((bytes)) bytes)"
  else bad "AGENTS.md exceeds Codex's default 32 KiB project guidance limit; move task-specific detail into the playbook"; fi
  # the command table (tools/commands.json): its own rules, its stages those of playbook/01's 总表
  if out=$(python3 tools/commands.py check 2>&1); then ok "$out: each with a summary, when, stages (playbook/01's), reads, writes, usage; subcommands in their usage"
  else echo "$out"; bad "tools/commands.json"; fi
  # bin/vh commands --brief: each command once on one short line, a stage's alone with --stage, and --json the same either way
  if out=$(python3 "$ROOT/tools/ci/py/doc_checks/commands_brief.py" </dev/null); then ok "commands --brief: $out"; else bad "commands --brief: $out"; fi
  # the ways out of a check's findings (tools/remedies.json): each kind checkrec.py writes, each run a real command, each
  # recipe filter finding a recipe, each doc there
  if out=$(python3 tools/remedies.py check 2>&1); then ok "$out"; else echo "$out"; bad "tools/remedies.json"; fi
  # checkrec.py's docstring reworded so its kinds cannot be found: a sentence, not a traceback
  rk=$(mktemp -d "${TMPDIR:-/tmp}/vh-rk.XXXXXX"); sed 's/^  kind      /  kinds:    /' tools/checkrec.py > "$rk/checkrec.py"; cp tools/commands.json "$rk/"
  out=$(python3 -c 'import pathlib, sys; sys.path.insert(0, "tools"); import remedies; remedies.HERE = pathlib.Path(sys.argv[1]); print("\n".join(remedies.check()))' "$rk" 2>&1)
  case "$out" in *"its docstring has no"*) ok "tools/remedies.py: a checkrec.py docstring it cannot read is said in a sentence" ;;
    *) bad "tools/remedies.py on a reworded docstring: $out" ;; esac
  rm -rf "$rk"
  # the table of outside modules (tools/modules.json): its own rules (commands that exist, adapters in the repo, keys as
  # variable names, probes over https with the key in a header), and its HyperFrames pin the one bin/vh and styles/_swatch install
  if out=$(python3 tools/doctor.py --check 2>&1) && python3 "$ROOT/tools/ci/py/doc_checks/modules_table.py" </dev/null
  then ok "$out: each with a purpose, version, licence, needs, adapters in the repo and real commands; the HyperFrames pin is bin/vh's, styles/_swatch's and the registry probe's"
  else echo "$out"; bad "tools/modules.json"; fi
  # every `bin/vh <command>` in the docs exists; the table names exactly the commands bin/vh dispatches, and CLAUDE.md's
  # 命令行 line is the table's (bin/vh sync-agents writes it)
  if python3 "$ROOT/tools/ci/py/doc_checks/docs_commands.py" </dev/null
  then ok "docs name only real bin/vh commands; tools/commands.json and CLAUDE.md's 命令行 line name the ones bin/vh dispatches"; else bad "docs vs bin/vh commands"; fi
  # the rules that are stated in more than one place say the same: quick's one question, what bin/vh check takes, and the
  # paper type's steps, which are not gates of their own
  out=""
  local place; for place in CLAUDE.md playbook/quick.md playbook/01-pipeline.md bin/vh; do grep -q '最多问 1 个' "$place" || out="$out $place does not say quick asks at most 1 question;"; done
  grep -q '出片前跑一次 `bin/vh check <' CLAUDE.md || out="$out CLAUDE.md's floor does not say what bin/vh check takes;"
  grep -qE '^[0-9]+\. \*\*Gate|Stop after each gate|bin/vh tts <项目> dashscope' video-types/06-paper-explainer.md && out="$out video-types/06 has gates of its own, or a paid provider as the way to run tts;"
  grep -q '没附论文时' video-types/06-paper-explainer.md || out="$out video-types/06 does not say what to do with no paper attached;"
  grep -q '^3\. \*\*建项目.*--lang en.*用户的语言.*video-types/02-knowledge-short.md' CLAUDE.md || out="$out CLAUDE.md's step 3 does not say what to do for someone who does not write Chinese;"
  grep -q '≤ 42 字符' video-types/02-knowledge-short.md || out="$out the caption rule CLAUDE.md's step 3 points to is not in video-types/02;"
  if [ -z "$out" ]; then ok "docs agree: quick's one question in CLAUDE.md, playbook/quick.md, playbook/01 and what bin/vh new writes; what bin/vh check takes; video-types/06's steps are no gates of their own; step 3 for someone who does not write Chinese"
  else bad "docs that disagree:$out"; fi
  # the front pages (tools/readme.py): every count the READMEs and the overview diagrams state is the repo's (commands,
  # styles, recipes …), their links and images are in the repo, and the two READMEs have the same sections and links
  if out=$(python3 tools/readme.py check 2>&1); then ok "$out"; else echo "$out"; bad "the READMEs against the repo (python3 tools/readme.py lists the counts)"; fi
  # the change notes (changes/<name>.md, tools/changes.py): each one entry, a bold title and its lines
  if out=$(python3 tools/changes.py check 2>&1); then ok "change notes: $out"; else echo "$out"; bad "change notes in changes/ (one entry a file: a bold title, then its lines)"; fi
  # the research notes (docs/research): each in both languages, the two with as many sections (## and ###), table rows and
  # figures, and as many list items in each ## section; both indexes list every note, in the same order, and nothing
  # that is not one
  if out=$(python3 "$ROOT/tools/ci/py/doc_checks/research_notes.py" </dev/null); then ok "docs/research: $out"; else bad "docs/research: $out"; fi
  # the group table (tools/ci-shards.txt): a group and its seconds a line, each group once and a function here; a group
  # function (named *_checks or *_report, in tools/ci.sh or the files it sources) that is not in it is called by one that
  # is (or it would run in no run and no shard). Finding none of them, or fewer than the table's groups (the files moved,
  # a glob that matched nothing), fails: the loop would have checked nothing
  local g a="" b="" c="" d e r1 r2 r3 r4 nf=0 ng few=""
  # (the table itself, not the one this run took: a run of some groups, OVH_CI_SHARDS or --changed, is not a broken table)
  a=$(groups_in tools/ci-shards.txt | awk 'NF != 2 || $2 !~ /^[0-9]+$/ || seen[$1]++ { printf " %s", $0 }')
  for g in $(groups_in tools/ci-shards.txt | awk '{ print $1 }'); do declare -F "$g" >/dev/null || b="$b $g"; done
  for g in $(sed -n -E 's/^([a-z0-9_]+_(checks|report))\(\) \{.*/\1/p' tools/ci.sh tools/ci/lib.sh tools/ci/groups/*.sh); do
    nf=$((nf + 1))
    groups_in tools/ci-shards.txt | awk -v g="$g" '$1 == g { f = 1 } END { exit !f }' || grep -q -E "^[[:space:]]+$g([[:space:];]|\$)" tools/ci.sh tools/ci/lib.sh tools/ci/groups/*.sh || c="$c $g"
  done
  ng=$(groups_in tools/ci-shards.txt | wc -l | tr -d ' ')
  [ "$nf" -gt 0 ] && [ "$nf" -ge "$ng" ] || few=" (found $nf *_checks and *_report functions in tools/ci.sh and tools/ci/, fewer than the $ng groups of the table)"
  if [ -z "$a$b$c$few" ]; then ok "tools/ci-shards.txt: each group once with its seconds, each a function in tools/ci.sh; every *_checks and *_report function runs"
  else bad "tools/ci-shards.txt:${a:+ (lines that are not one group and its whole seconds, once:$a)}${b:+ (no such function:$b)}${c:+ (never run:$c)}$few"; fi
  # a table that leaves nothing to run (empty, gone) stops tools/ci.sh with exit 2, never "all checks passed"; a group
  # that is no function fails the run
  d=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); : > "$d/empty.txt"; printf 'readpath_report 0\nno_such_checks 1\n' > "$d/bogus.txt"
  seq 1 256 | sed 's/.*/no_such_checks_& 1/' > "$d/many.txt"   # 256 failures: an exit status of 256 % 256 = 0 was a pass
  a=$(OVH_CI_SHARDS="$d/empty.txt" tools/ci.sh 2>&1); r1=$?
  b=$(OVH_CI_SHARDS="$d/gone.txt" tools/ci.sh --shard 1/2 2>&1); r2=$?
  c=$(OVH_CI_SHARDS="$d/bogus.txt" tools/ci.sh --shard 1/1 2>&1); r3=$?
  e=$(OVH_CI_SHARDS="$d/many.txt" tools/ci.sh 2>&1); r4=$?
  rm -rf "$d"
  if [ "$r1:$r2:$r3:$r4" = 2:2:1:1 ] && grep -q 'no groups to run' <<<"$a" && grep -q 'no groups to run' <<<"$b" \
     && grep -q 'names no_such_checks, which is no function' <<<"$c" && grep -q '256 check(s) failed' <<<"$e" && ! grep -q 'all checks passed' <<<"$a$b$c$e"
  then ok "tools/ci.sh: an empty table and none stop it (exit 2: no groups to run); a group that is no function fails the run (exit 1), and so do 256 (exit 1, not 256 % 256)"
  else bad "tools/ci.sh on broken tables (empty: exit $r1, gone: exit $r2, a group that is no function: exit $r3, 256 of them: exit $r4): $(printf '%s | %s | %s | %s' "$a" "$b" "$c" "$e" | tail -c 400)"; fi
  # no headless Chrome for the page tools, or no WebGL2 for the Three.js layer: a skip here, a failure on CI (CI=true),
  # where a skip would pass a run that drew nothing
  a=$( (CI=true; fails=0; no_chrome "a page group" >/dev/null; no_webgl "a Three.js check" >/dev/null; echo "$fails") )
  b=$( (CI=""; fails=0; skipped=""; no_chrome "a page group" >/dev/null; no_webgl "a Three.js check" >/dev/null; echo "$fails:$skipped") )
  if [ "$a|$b" = "2|0:a page group, a Three.js check" ]; then ok "no Chrome for the page tools, no WebGL for the Three.js layer: a skip on this machine, a failure on CI (CI=true)"
  else bad "no_chrome and no_webgl on CI and off it (failures, then failures:skipped): $a | $b"; fi
  # the workflow and the ruleset: each context the ruleset requires is the name of a job in ci.yml, and the job that
  # reports checks (macos-latest) runs whatever became of its shards (if: always(); a required check that is skipped
  # counts as passed)
  if a=$(python3 "$ROOT/tools/ci/py/doc_checks/ruleset_checks.py" </dev/null); then ok "$a"; else bad "workflow and ruleset: $a"; fi
  # engines/blender.md's crowd along a path: the sketch runs as written (numpy), and is a function of t: the same t gives
  # the same positions, the head of the queue is further along the route than its tail, nothing is NaN; and it is continuous through the
  # route's end (u clipped at 1 once made the leaders jump and the crowd collapse there): no frame's step far above the
  # others' for the leader over 40 s or for anyone round its arrival, and the crowd keeps its width past the end
  if ! command -v uv >/dev/null; then skip "engines/blender.md's queue sketch" "needs uv"
  elif a=$(uv run -q --no-project --with numpy python "$ROOT/tools/ci/py/doc_checks/blender_crowd_sketch.py" engines/blender.md 2>&1 </dev/null); then ok "engines/blender.md: the crowd-along-a-path sketch runs as written, is a function of t (the same t, the same positions; the head ahead of the tail) and is continuous through the route's end"
  else bad "engines/blender.md's queue sketch: $a"; fi
}
