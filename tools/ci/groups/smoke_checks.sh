# shellcheck shell=bash

smoke_checks() {
  local slug="ci-smoke-$$" dir t rc langs a h o u ad g
  vh help >/dev/null && vh --help >/dev/null && ok "bin/vh help exits 0" || bad "bin/vh help"
  vh no-such-command >/dev/null 2>&1; rc=$?; [ $rc = 2 ] && ok "unknown command exits 2 (a usage error)" || bad "unknown command exited $rc"
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")   # a throwaway HOME: an old bin/vh would install the skill for a bad target
  HOME="$t" vh install-skill no-such-target >/dev/null 2>&1; rc=$?; [ $rc = 2 ] && ok "install-skill rejects unknown targets" || bad "install-skill bad target exited $rc"
  rm -rf "$t"
  vh types >/dev/null && vh effort quick >/dev/null && vh style list >/dev/null && ok "types · effort · style list" || bad "types / effort / style list"
  # effort: the table comes from playbook/01, the caps and the floors from CLAUDE.md (a renamed heading must not drop them)
  a=$(vh effort studio 2>&1)
  case "$a" in *"独立评审"*"评审有上限"*"任何档位都不降"*"bin/vh check"*) ok "effort studio prints its column, the review caps and the floors" ;;
    *) bad "effort studio: table, caps or floors missing" ;; esac
  # -h prints a usage and exits 0 without running the command (setup -h used to install everything, sync-agents -h rewrote
  # AGENTS.md, and others took -h as a video, project or preset name). Every dispatched command without a help of its own
  # is tried, on a copy of bin/vh whose ROOT has only tools/ and with uv and npm stubbed out: if the check ever broke, setup
  # would stop at its first cd and nothing would be downloaded
  local cmds n
  cmds=$(python3 "$ROOT/tools/ci/py/smoke_checks/dispatched_commands.py" </dev/null) || bad "bin/vh's own-help list"
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); mkdir "$t/bin" "$t/stub"; cp bin/vh "$t/bin/vh"; ln -s "$ROOT/tools" "$t/tools"
  printf '#!/bin/sh\nexit 1\n' > "$t/stub/uv"; cp "$t/stub/uv" "$t/stub/npm"; chmod +x "$t/stub/uv" "$t/stub/npm"
  rc=0; for a in $cmds "style check"; do
    for h in -h --help; do
      # shellcheck disable=SC2086   # "style check" is two words on purpose
      o=$(HOME="$t" PATH="$t/stub:$PATH" "$VH_BASH" "$t/bin/vh" $a "$h" 2>&1) && case "$o" in "usage: bin/vh $a "*|"usage: bin/vh $a"|"usage: bin/vh $a"$'\n'*) continue ;; esac
      bad "bin/vh $a $h: '$(printf '%s' "$o" | head -1)'"; rc=1
    done
  done; rm -rf "$t"
  n=$(printf '%s\n' $cmds | grep -c .)
  if [ $rc = 1 ]; then :; elif [ "$n" -gt 5 ]; then ok "-h and --help print a usage for the $n commands without a help of their own, and style check"
  else bad "only $n commands found in bin/vh's dispatch for the -h check"; fi
  # the help is printed from tools/commands.json: bin/vh -h has a usage for every command there, bin/vh commands lists
  # each one once (--stage: a stage's, by its id or a part of its name, those listed under it first), --json the same in
  # the same order; a stage or an option it does not know is a usage error (2, stderr only), and so is a mistyped command,
  # with the nearest names. sync-agents, on a copy, writes CLAUDE.md's 命令行 line from the table, then AGENTS.md;
  # --check says what is out of date and writes nothing (1), 0 once it is written; an option it does not know is 2
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); mkdir "$t/bin"; cp bin/vh "$t/bin/vh"; ln -s "$ROOT/tools" "$t/tools"
  if python3 "$ROOT/tools/ci/py/smoke_checks/help_and_commands.py" "$VH_BASH" "$t" </dev/null
  then ok "bin/vh -h has a usage for each command of tools/commands.json, bin/vh commands lists each once (--stage by id or name, --json in the same order); a bad stage or option is 2 on stderr, a mistyped command 2 with the nearest name; sync-agents writes CLAUDE.md's 命令行 line from the table, --check says what is out of date and writes nothing"
  else bad "the help and bin/vh commands from tools/commands.json"; fi
  rm -rf "$t"
  # doctor reads tools/modules.json. In a sandbox (stub programs on the PATH, fake keys, empty caches): a node under the
  # minimum and an ffmpeg without libx264 and ffprobe are said, a dated yt-dlp far over its age is outdated, a key is set
  # or not and its value never shown. --probe --offline answers the services from recorded responses: a key taken (and
  # the models bin/vh uses listed), MiniMax's refusal with its hint, a 401 whose message echoes the key masked (only the
  # status and the error code are said, no run of six of the key's characters), no key skipped. Live against two servers
  # on this machine: a redirect is not followed (the second server hears nothing) and a base address over plain http to
  # another host is not called. A module not made for this platform says what to use instead; a needed module that is not
  # usable takes the one needing it off ok (needs.programs, also checked in the table). Without python3 on the PATH,
  # bin/vh doctor still says node, ffmpeg, uv, git and Chrome and exits 0. Usage errors exit 2 before any probe;
  # bin/vh doctor --json on this machine lists every module
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  if python3 "$ROOT/tools/ci/py/smoke_checks/doctor_modules.py" "$VH_BASH" "$t" </dev/null
  then ok "doctor from tools/modules.json: an old node, an ffmpeg without libx264, an aged yt-dlp and keys set or not are said, no six of a key's characters ever; --probe: a key taken, MiniMax's refusal, a 401 echoing a masked key (status and code only), no key skipped, a redirect not followed, an http base elsewhere not called; the platform's alternative; needs.programs; no python3 still reports and exits 0; usage errors 2 before any probe; bin/vh doctor --json here lists every module"
  else bad "bin/vh doctor and tools/modules.json"; fi
  rm -rf "$t"
  # doctor's two lines about the host: skills (bin/vh install-skill writes stubs that read skills/<name>/SKILL.md in the
  # clone, so a git pull updates what a host reads; a whole copy stayed as it was when skills/ moved on: one six weeks old
  # once still said "three review gates") and caches (in a sandbox that keeps writes to the workspace, a first render
  # fails on a download it cannot store). A made-up home: nothing installed is no problem; a fresh install is a stub with
  # the skill's own frontmatter and ok (bin/vh's awk and doctor's Python render the same stub); an edited stub, a whole
  # copy and a skill the folder has not got are outdated with the command that writes them again; a clone path with & and
  # # in it is written as it is, and a CRLF checkout writes the same stub; a stub whose clone has gone is outdated, not
  # another clone's; a stub this clone wrote for a skill it no longer has is said, and install-skill removes it (alone in
  # its folder, naming this clone; nothing else); a cache folder that cannot be written is named with the variable that moves it
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  if python3 "$ROOT/tools/ci/py/smoke_checks/install_skill_stubs.py" "$t" "$VH_BASH" </dev/null
  then ok "install-skill writes stubs that read skills/ in the clone (the skill's own frontmatter, a clone path with & and # as it is, the same from a CRLF checkout) and removes the ones it wrote for skills the clone no longer has, nothing else; doctor's skills and caches lines: nothing installed is no problem, a fresh install is ok, an edited stub, a whole copy, a missing skill, a stub whose clone has gone and one for a skill the clone no longer has are outdated with the command that writes them again, another clone's copy is left alone; a cache folder that cannot be written is named with the variable that moves it"
  else bad "doctor's skills and caches lines"; fi
  rm -rf "$t"
  # ManimGX, an optional backend for Manim scenes (tools/modules.json; CI does not install it): doctor lists it, and with
  # no manimgx on the PATH says it is missing and how to install it (a uv tool, Python 3.13, the pinned version); a
  # manimgx that says another version is told apart from the pin, the pinned one is ok while uv and ffmpeg (what it
  # needs) are there, and not while they are not. Stand-ins on a PATH of their own: the machine's own do not count
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  if python3 "$ROOT/tools/ci/py/smoke_checks/doctor_manimgx.py" "$t" </dev/null
  then ok "doctor: ManimGX (an optional Manim backend) is missing here and says how to install it; another version than the pinned one is told apart; the pinned one wants uv and ffmpeg"
  else bad "doctor's ManimGX entry"; fi
  rm -rf "$t"
  # usage errors exit 2, failures 1: these commands with no arguments or a wrong one (new with an option that has no
  # value included; a project, video or folder that is not there); new into a folder that is there already is a failure.
  # Every message of a usage error or a refusal is on stderr and stdout stays empty; the usage that was asked for (-h)
  # is on stdout, exit 0. Nothing here reaches uv or a browser; a project that is not there is not made (tts did)
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); a=""; u=""; mkdir "$t/empty"; : > "$t/v.mp4"; : > "$t/a.wav"; cp -R tools/assets/fixtures/project "$t/fx"
  for c in deliver clean timeline remap timemap storyboard rhythm cover-preview "style compare" "style apply" "style apply dark-math" \
           "style apply no-such $t" "effort loud" new "new math" "new nope ci-x" "new math ci-x --style" "new math ci-x --effort" \
           "new math ci-x --lang" "new math ci-x --bogus" "new math ci-x --style no-such" versions proxy thumbs \
           textcheck fonts "fonts nope" frames render determinism cues patch activity status gate \
           tts "tts $t/no-such" sheet "sheet $t/no-such.mp4" "sheet $t/no-such.mp4 --out $t/x.png" "sheet $t/no-such.mp4 $t/x.png" gif "gif $t/no-such.mp4" "gif $t/v.mp4 --from 3 --to 5" "gif $t/v.mp4 640 15 9" "sheet $t/fx" "deliver $t/fx" hf-init "hf-init $t/no-such" "hf-init $t/empty 4k" "hf-init $t/empty 2:3" \
           check "check --bogus" "check $t/no-such.mp4 --bogus" "check $t/no-such.mp4 --allow" "check $t/no-such.mp4 --against" "check $t/no-such.mp4 --against $t/no-such-ref.mp4" \
           "check $t/no-such.mp4" \
           captions "captions $t/empty --media-end" "captions $t/empty --cps" "captions $t/empty --en-max" "captions $t/empty --bogus" \
           "captions $t/no-such" "captions $t/empty" "captions $t/empty zh" mix "style check no-such" "style check --bogus" "style register" \
           "mux $t/no-such.mp4 $t/no-such.wav $t/o.mp4" "mux $t/v.mp4 $t/a.wav $t/no-dir/o.mp4" \
           assets "assets no-such" "assets list $t/no-such" "assets check $t/empty" "assets add" "assets add $t/no-such $t/v.mp4" "assets credits" \
           "assets remove $t/fx no-such-id" "assets add $t/fx $t/no-such.png" "assets add $t/fx $t/v.mp4 --class nope" "assets check $t/fx --policy loose"; do
    # shellcheck disable=SC2086   # several words on purpose
    OVH_PROJECTS="$t" vh $c >"$t/out" 2>"$t/err"; rc=$?
    [ $rc = 2 ] || a="$a | $c exited $rc"
    { [ ! -s "$t/out" ] && [ -s "$t/err" ]; } || u="$u | $c"
  done
  OVH_PROJECTS="$t" vh new math ci-twice >/dev/null 2>&1; OVH_PROJECTS="$t" vh new math ci-twice >"$t/out" 2>"$t/err"; rc=$?
  { [ ! -s "$t/out" ] && [ -s "$t/err" ]; } || u="$u | new over a project"
  for c in deliver new effort tts sheet gif hf-init status clean "style apply" "style apply dark-math" "new math" "new math ci-h" "new math ci-h --style dark-math" \
           assets "assets add" "assets check"; do
    for h in -h --help; do
      # shellcheck disable=SC2086   # several words on purpose
      OVH_PROJECTS="$t" vh $c $h >"$t/out" 2>"$t/err"; rc2=$?
      { [ $rc2 = 0 ] && [ -s "$t/out" ] && [ ! -s "$t/err" ]; } || u="$u | $c $h"
    done
  done
  [ -z "$(ls -d "$t"/*-ci-h "$t"/*--h "$t"/*---help 2>/dev/null)" ] || u="$u | new -h made a folder"
  [ -z "$a" ] && [ $rc = 1 ] && [ -z "$(ls -d "$t"/*-ci-x 2>/dev/null)" ] && [ ! -e "$t/no-such" ] \
    && ok "usage errors exit 2 (new, effort, style, deliver, clean, timeline, remap, timemap, storyboard, rhythm, cover-preview, versions, proxy, thumbs, textcheck, fonts, frames, render, determinism, cues, patch, activity, status, gate, desk, tts, sheet, gif, hf-init, check, captions, mix, mux, assets: no arguments, an option where the video goes or with no value, a project, video, timeline, input or output folder that is not there, a frame it does not know); new over a project is 1" \
    || bad "usage errors:$a (new twice exited $rc; a project made: $(ls -d "$t"/no-such 2>/dev/null))"
  [ -z "$u" ] && ok "usage errors and refusals are on stderr with nothing on stdout, the usage that was asked for (-h) on stdout with exit 0" \
    || bad "messages on the wrong stream:$u"
  # sheet --gray: every tile in luma only, anywhere among the arguments, its own name; a red square on a green ground of
  # another lightness parts in it, and the colour sheet keeps its colour
  if ! command -v uv >/dev/null || ! command -v ffmpeg >/dev/null; then skip "sheet --gray" "needs uv and ffmpeg"
  else
    ffmpeg -nostdin -v error -y -f lavfi -i "color=c=0x3CB43C:s=320x180:d=2:r=24" -vf "drawbox=x=100:y=50:w=80:h=80:c=0xC83C3C:t=fill" -pix_fmt yuv420p "$t/rg.mp4"
    mkdir -p "$t/rgp/out"; printf '# BRIEF\n' > "$t/rgp/BRIEF.md"; cp "$t/rg.mp4" "$t/rgp/out/rg.mp4"
    vh sheet "$t/rg.mp4" 2 1 "$t/gray.png" --gray >/dev/null 2>&1; rc=$?
    vh sheet --gray "$t/rg.mp4" 2 1 "$t/gray2.png" >/dev/null 2>&1; rc2=$?
    vh sheet "$t/rg.mp4" 2 1 "$t/col.png" >/dev/null 2>&1; rc3=$?
    a=$(vh sheet "$t/rgp/out/rg.mp4" --gray 2>/dev/null)
    if [ "$rc:$rc2:$rc3" = 0:0:0 ] && case "$a" in *"/out/check/rg-sheet-gray-"*.png) true ;; *) false ;; esac \
       && uv run -q --no-project --with pillow python "$ROOT/tools/ci/py/smoke_checks/sheet_gray.py" "$t/gray.png" "$t/gray2.png" "$t/col.png" </dev/null
    then ok "sheet --gray: every tile in luma only (red on green parts by lightness), --gray before or after the video, its own file name in the project's out/check; without it the colour stays"
    else bad "sheet --gray ($rc/$rc2/$rc3): $a"; fi
  fi
  # arg_dir finds the project among a page tool's arguments, to pick the browser it renders with and the project render's
  # gate check reads: a flag that takes no value in front of it must not swallow it (frames --covers, --no-title and cues
  # --chapters took the project for their value and found "."; render --alpha and --fresh too, until arg_dir had them). The
  # flags are read out of the tools' own parsers: each branch of an option loop that takes no value (frames, render,
  # determinism, cues, fonts check, patch, textcheck), argparse's flags with no value (readcheck, storyboard, rhythm) and
  # thumbs' (tools/proxy.py), so a flag a tool gains fails here until arg_dir has it; none may take a value in another of
  # them. A flag with a value still hides its value (--out o <project>). The function is read out of bin/vh
  mkdir "$t/proj"; a=""
  ad=$(awk '/^arg_dir\(\) \{/,/^\}/' bin/vh)
  if bare=$(python3 "$ROOT/tools/ci/py/smoke_checks/film_tool_flags.py" </dev/null); then
    # shellcheck disable=SC2086
    for c in $bare -h --help --covers=A,B --out=o; do
      o=$("$VH_BASH" -c "$ad"$'\n''arg_dir "$@"' _ "$c" "$t/proj"); [ "$o" = "$t/proj" ] || a="$a | $c gave '$o'"
    done
  else a=" $bare"; fi
  for c in --out --at --range --strip --ratios --fps --browser --runtime --note --shot --texts; do
    o=$("$VH_BASH" -c "$ad"$'\n''arg_dir "$@"' _ "$c" value --covers --no-title "$t/proj"); [ "$o" = "$t/proj" ] || a="$a | $c value gave '$o'"
  done
  o=$("$VH_BASH" -c "$ad"$'\n''arg_dir "$@"' _ --out o "$t/page.html"); [ "$o" = "$t" ] || a="$a | a page gave '$o'"
  [ -z "$a" ] && ok "arg_dir: a flag without a value in front of the project (--covers, --no-title, --chapters …) does not hide it; one with a value hides only its value" \
    || bad "arg_dir:$a"
  rm -rf "$t"
  # a project: effort and style are written in, and the quick gate waiver is recorded
  dir=$(ls -d "$ROOT"/projects/*-"$slug" 2>/dev/null); [ -z "$dir" ] || rm -rf "$dir"
  if vh new math "$slug" --effort quick --style dark-math >/dev/null; then
    dir=$(ls -d "$ROOT"/projects/*-"$slug")
    grep -q '^- Effort: quick' "$dir/BRIEF.md" && grep -q 'Effort: quick' "$dir/REVIEW.md" && [ -f "$dir/style-refs/dark-math/STYLE.md" ] \
      && grep -q '^- Style refs (repo presets): `styles/dark-math`' "$dir/BRIEF.md" && ! grep -q '^## Style preset' "$dir/BRIEF.md" \
      && ok "bin/vh new --effort quick --style" || bad "bin/vh new: effort or style not written into the project"
    # the type doc is named, not pasted, and the marker tools/vhdraw.py reads for the type is there
    grep -q '^- Type doc: `video-types/01-math-science-explainer.md`' "$dir/BRIEF.md" && grep -q '^<!-- from 01-math-science-explainer.md -->$' "$dir/BRIEF.md" \
      && ! grep -q '^+ TYPE:' "$dir/BRIEF.md" && ok "bin/vh new names the type doc and keeps the type marker" || bad "bin/vh new: Type doc line or type marker missing"
    rm -rf "$dir"
  else bad "bin/vh new math"; fi
  # --engine canvas-film: the canvas engine's template instead of the type's engine (nothing to install), 16:9 for any type
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  if vh new short cf --engine canvas-film --dir "$t" >/dev/null; then
    dir=$(ls -d "$t"/*-cf)
    [ -f "$dir/film.html" ] && [ -f "$dir/src/50-shots.js" ] && [ -f "$dir/audio/timeline.zh.json" ] && [ -f "$dir/ENGINE_README.md" ] && [ ! -e "$dir/index.html" ] \
      && grep -q '^- Output: 1920x1080,' "$dir/BRIEF.md" && grep -q '^- Engine: canvas-film' "$dir/BRIEF.md" \
      && ok "bin/vh new --engine canvas-film copies the engine's template at 1920x1080" || bad "bin/vh new --engine canvas-film: the template or the BRIEF's Output and Engine lines are missing"
  else bad "bin/vh new short --engine canvas-film"; fi
  # doctor <project>: the copied engine against the engine now; an older copy (a module missing, a file edited, one of
  # its own) is listed with a diff command, and nothing in the project changes
  if [ -n "${dir:-}" ] && [ -d "$dir" ]; then
    a=$(vh doctor "$dir" 2>&1); rc=$?
    rm "$dir/src/06-time-map.js" && grep -v '06-time-map' "$dir/film.html" > "$t/f.html" && mv "$t/f.html" "$dir/film.html"
    printf '// a tweak\n' >> "$dir/src/00-core.js"; printf '// its own\n' > "$dir/src/40-own.js"; printf '// the film\n' >> "$dir/src/50-shots.js"
    snap() { find "$dir" -type f -exec cksum {} + | LC_ALL=C sort; }
    before=$(snap); b=$(vh doctor "$dir" 2>&1); rc2=$?; after=$(snap)
    case "$rc:$a" in 0:*"the copy is the engine as it is now"*)
      case "$rc2:$b" in 1:*"changed (2): film.html +1 −0, src/00-core.js +0 −1"*"missing (1): src/06-time-map.js (film.html does not load it either)"*"extra (1): src/40-own.js"*"diff -u "*)
          [ "$before" = "$after" ] && ok "doctor <project>: a fresh copy is the engine; an older one lists changed, missing and extra files and a diff command, read-only" \
            || bad "doctor <project> changed the project" ;;
        *) bad "doctor on an older copy (exit $rc2): $b" ;; esac ;;
      *) bad "doctor on a fresh canvas-film project (exit $rc): $a" ;; esac
  fi
  vh new short cf2 --engine canvas-film --aspect 9:16 --dir "$t" >/dev/null 2>&1; rc=$?
  vh new short cf3 --engine no-such --dir "$t" >/dev/null 2>&1; a=$?
  [ $rc = 2 ] && [ $a = 2 ] && [ -z "$(ls -d "$t"/*-cf2 "$t"/*-cf3 2>/dev/null)" ] && ok "bin/vh new refuses a vertical canvas-film and an unknown --engine" \
    || bad "bin/vh new --engine: --aspect 9:16 exited $rc, an unknown engine $a"
  # --engine page: no engine, one film.html of the agent's own and its card, any type at any frame, nothing installed;
  # bin/vh status sends the agent to the card instead of the type doc
  if vh new short pg --engine page --dir "$t" >/dev/null 2>&1 && vh new promo pg2 --engine page --aspect 1:1 --dir "$t" >/dev/null 2>&1; then
    dir=$(ls -d "$t"/*-pg); d2=$(ls -d "$t"/*-pg2)
    a=$(python3 "$ROOT/tools/status.py" "$dir" --json 2>/dev/null | python3 -c 'import json, sys; print(" ".join(x or "" for x in json.load(sys.stdin)["next_step"]["read"]))' 2>/dev/null)
    case " $a " in *" engines/page/README.md "*) printf '%s' "$a" | grep -q 'video-types/' && a="(the type doc too) $a" ;; *) a="(no card) $a" ;; esac
    [ -f "$dir/film.html" ] && [ -f "$dir/ENGINE_README.md" ] && [ ! -e "$dir/src" ] && [ ! -e "$dir/index.html" ] && [ ! -e "$dir/node_modules" ] \
      && grep -q '^- Output: 1080x1920,' "$dir/BRIEF.md" && grep -q '^- Engine: page (ENGINE_README.md)' "$dir/BRIEF.md" \
      && grep -q 'content="width=1080, height=1920"' "$dir/film.html" && grep -q '^const W = 1080, H = 1920,' "$dir/film.html" \
      && grep -q '^const W = 1080, H = 1080,' "$d2/film.html" && grep -q '^- Output: 1080x1080,' "$d2/BRIEF.md" && case "$a" in "("*) false ;; esac \
      && ok "bin/vh new --engine page: one film.html at the frame asked for (short 1080x1920, 1:1 1080x1080) and its card; status reads the card, not the type doc" \
      || bad "bin/vh new --engine page: film.html, its size, the BRIEF's Output and Engine lines or status's reads are wrong (reads: $a)"
  else bad "bin/vh new --engine page"; fi
  vh new short pg3 --engine page --three --aspect 9:16 --dir "$t" >/dev/null 2>&1; rc=$?; dir=$(ls -d "$t"/*-pg3 2>/dev/null)
  vh new short pg4 --three --no-install --dir "$t" >/dev/null 2>&1; rc2=$?
  [ "$rc:$rc2" = 0:2 ] && [ -f "$dir/three/addons/postprocessing/OutputPass.js" ] && grep -q '^const W = 1080, H = 1920,' "$dir/film.html" && [ -z "$(ls -d "$t"/*-pg4 2>/dev/null)" ] \
    && ok "bin/vh new --engine page --three: a 3D film.html at the frame asked for, with the pinned three.js; --three with another engine is refused" || bad "bin/vh new --three on a page and on HyperFrames exited $rc:$rc2"
  rm -rf "$t"
  # tts picks the uv dependencies from --provider too (a fake uv prints the command instead of running it; a script is there,
  # as with none tts writes the sample and fetches nothing)
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); printf '#!/bin/sh\necho "$*"\n' > "$t/uv"; chmod +x "$t/uv"; mkdir -p "$t/audio"; echo "A line." > "$t/audio/script.txt"
  a=$(PATH="$t:$PATH" vh tts "$t" --provider edge --lang en; PATH="$t:$PATH" DASHSCOPE_API_KEY=ci vh tts "$t" --provider=dashscope)
  case "$a" in *"--with edge-tts "*"--provider edge"*"--with dashscope "*) ok "tts --provider picks the provider's dependencies" ;;
    *) bad "tts --provider: uv got '$a'" ;; esac
  # a provider with no key: said before anything is fetched, synthesized or deleted, with the key it needs and what works
  # with none (a stand-in uv that runs what comes after "python", so nothing is fetched)
  mkdir -p "$t/nk/audio" "$t/nkbin"; printf '@a 一句。\n' > "$t/nk/audio/script.txt"; printf 'take' > "$t/nk/audio/voiceover.wav"
  printf '#!/bin/sh\ncase "$*" in *"--with dashscope"*) echo "uv was asked for dashscope" >&2; exit 9 ;; esac\nwhile [ "$1" != python ]; do shift; done; shift\nexec python3 "$@"\n' > "$t/nkbin/uv"; chmod +x "$t/nkbin/uv"
  a=""
  for u in dashscope:DASHSCOPE_API_KEY elevenlabs:ELEVENLABS_API_KEY gemini:GEMINI_API_KEY gemini-lite:GEMINI_API_KEY minimax:MINIMAX_API_KEY; do
    b=$(PATH="$t/nkbin:$PATH" env -u DASHSCOPE_API_KEY -u ELEVENLABS_API_KEY -u GEMINI_API_KEY -u MINIMAX_API_KEY -u MINIMAX_TOKEN_PLAN_KEY "$VH_BASH" "$ROOT/bin/vh" tts "$t/nk" "${u%%:*}" 2>&1); rc=$?
    case "$rc:$b" in 1:*"set "*"${u#*:}"*"needs no key"*) ;; *) a="$a | ${u%%:*} (exit $rc): $b" ;; esac
  done
  if [ -z "$a" ] && [ "$(cat "$t/nk/audio/voiceover.wav")" = take ] && [ ! -e "$t/nk/audio/vo" ]; then ok "tts: a provider with no key says the key it needs and what works with none, before anything is fetched or the last take deleted"
  else bad "tts with no key:$a"; fi
  # --resume with every line voiced asks the provider nothing, so it needs no key; with one left it does (the run is made with a
  # key, a budget and no dashscope package, which fails after writing _run.json)
  if command -v ffmpeg >/dev/null; then
    printf -- '- Budget: ¥1\n' >> "$t/nk/BRIEF.md"   # dashscope is billed per use: no budget, and it stops before _run.json
    b=$(PATH="$t/nkbin:$PATH" DASHSCOPE_API_KEY=ci python3 "$ROOT/tools/audio/tts.py" "$t/nk" --provider dashscope 2>&1); rc=$?
    c=$(env -u DASHSCOPE_API_KEY python3 "$ROOT/tools/audio/tts.py" "$t/nk" --provider dashscope --resume 2>&1); r2=$?
    ffmpeg -v error -f lavfi -i 'sine=d=0.4:r=24000' -y "$t/nk/audio/vo/zh/01.wav"
    d=$(env -u DASHSCOPE_API_KEY python3 "$ROOT/tools/audio/tts.py" "$t/nk" --provider dashscope --resume 2>&1); r3=$?
    if [ "$rc:$r2:$r3" = 1:1:0 ] && case "$c" in *"set DASHSCOPE_API_KEY"*) true ;; *) false ;; esac && [ -s "$t/nk/audio/voiceover.zh.wav" ]; then ok "tts --resume: with every line voiced no key is asked for and the take is joined; with one left the key is"
    else bad "tts --resume and the key ($rc/$r2/$r3): $b | $c | $d"; fi
  else skip "tts --resume and the key" "no ffmpeg"; fi
  # Ctrl-C (to the process group, as a terminal sends it) while a command runs through uv run ends bin/vh by SIGINT (130
  # to a shell; the caller sees the Ctrl-C), even when uv itself exits 2 ("Failed to get PID of child process", the race
  # when its Python has just exited): a fake uv that does exactly that, under each command that goes through uv. It waits
  # on a background sleep (a trapped signal ends a wait at once; a loop of short sleeps could outlive it on a slow runner),
  # and the Ctrl-C goes only once it has started: sent earlier, it reached bin/vh before uv did and the check hung (11-29)
  printf '#!/bin/sh\np=""\ntrap '"'"'kill "$p" 2>/dev/null; echo "error: Failed to get PID of child process" >&2; exit 2'"'"' INT\nsleep 60 &\np=$!\n: > "$UVMARK"\nwait "$p"\n' > "$t/uv"
  if a=$(python3 "$ROOT/tools/ci/py/smoke_checks/uv_run_ctrl_c.py" "$t" "$VH_BASH" "$ROOT/bin/vh" </dev/null); then ok "Ctrl-C ends every command that runs through uv run by SIGINT, also when uv exits 2 as its Python exits"
  else bad "Ctrl-C under uv run (command, exit; want -2, death by SIGINT): $a"; fi
  rm -rf "$t"
  # tts: a Gemini 429 that names a per-day quota fails at once, though it asks for 30 s; a per-minute one is still waited
  # out and retried; one naming no daily quota fails at once only past 90 s (a stub on 127.0.0.1; waits recorded, not slept)
  if a=$(GEMINI_API_KEY=ci-stub python3 "$ROOT/tools/ci/py/smoke_checks/tts_gemini_429.py" 2>&1 </dev/null); then ok "tts: a Gemini 429 naming a per-day quota fails at once; a per-minute one is retried; past 90 s fails at once"
  else bad "tts: Gemini 429 handling: $a"; fi
  # tts --join block --candidates 3 and voices audition against a Gemini stub on 127.0.0.1 that speaks a tone burst per
  # character (pitch by voice; the 2nd take of each block 25 % higher) and transcribes what it spoke (讲一讲 twice; 那 heard as
  # 哪 for one voice): the take nearest the median voice is kept, a slow line and the repeat are warned of, the audition
  # measures each voice's pitch and speech rate and names the misread word; without a key, nothing is synthesized
  if ! command -v uv >/dev/null || ! command -v ffmpeg >/dev/null; then skip "tts --candidates · voices audition" "needs uv and ffmpeg"
  elif a=$(uv run -q --no-project --with numpy python "$ROOT/tools/ci/py/smoke_checks/tts_candidates.py" 2>&1 </dev/null); then ok "tts --candidates keeps the take nearest the median voice per block; a slow line and a repeated phrase are warned of; --resume hears a block swapped by hand again, the rest not; voices audition measures pitch, speech rate and misreads; --align local hears each line on this machine, one at a time, none sent to Gemini, a year heard as digits taken as the script's 一九五三"
  else bad "tts --candidates / voices audition on the Gemini stub: $a"; fi
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); printf '%s\n' '一句试音。' > "$t/t.txt"
  a=$(env -u GEMINI_API_KEY "$VH_BASH" "$ROOT/bin/vh" voices audition --provider gemini --voices Kore,Puck --text "$t/t.txt" 2>&1); rc=$?
  case "$rc:$a" in 1:*"set GEMINI_API_KEY"*"nothing was synthesized"*) [ ! -e "$t/audition-t" ] && ok "voices audition without a key says so and writes nothing" || bad "voices audition without a key wrote files" ;;
    *) bad "voices audition without a key: exit $rc: $a" ;; esac
  rm -rf "$t"
  # recipes: every recipe's frontmatter validates, list filters agree with the files, bad values are errors
  vh recipes check >/dev/null && ok "recipes check (frontmatter, README index, sketches)" || bad "bin/vh recipes check"
  a=$(vh recipes list --intent carry,enter --energy 5 --engine three --ids)
  if python3 "$ROOT/tools/ci/py/smoke_checks/recipes_filters.py" "$a" </dev/null
  then ok "recipes list --intent --energy --engine match the files"; else bad "recipes list filters: got '$(echo $a)'"; fi
  a=$(vh recipes list --type long --ids 2>/dev/null); rc=$?; c=$(vh recipes list --type long --ids 2>&1 >/dev/null); b=$(vh recipes list --type recap --ids 2>/dev/null); r2=$?
  if [ "$rc:$r2" = 0:0 ] && [ -n "$a" ] && [ -n "$b" ] && case "$c" in *"also the cards for data, math, paper"*) true ;; *) false ;; esac && [ "$(vh recipes list --type paper --ids | grep -c .)" -le "$(printf '%s\n' "$a" | grep -c .)" ]
  then ok "recipes list --type long and recap: the types' own words, and the cards of the types they share a language with, said on stderr"
  else bad "recipes list --type long, recap ($rc/$r2): $c"; fi
  vh recipes list --intent no-such-intent >/dev/null 2>&1; rc=$?; [ $rc = 2 ] && ok "recipes list rejects an unknown vocabulary value" || bad "recipes list --intent no-such-intent exited $rc"
  # --sequences: the whole-film skeletons, which list leaves out; filtered by the fields a skeleton has, the rest refused
  a=$(vh recipes list --sequences --ids); b=$(vh recipes list --sequences --seconds 17 --type short --ids)
  e=$(vh recipes list --sequences --intent hook 2>&1 >/dev/null); rc=$?; vh recipes list --sequences --grammar >/dev/null 2>&1; rc2=$?
  c=$(vh recipes list --ids); d=0; for x in recipes/sequences/*.md; do [ "${x##*/}" = README.md ] || d=$((d + 1)); done
  if [ "$rc:$rc2" = 2:2 ] && [ "$(printf '%s\n' "$a" | grep -c .)" = "$d" ] && grep -qx breakdown-reel <<<"$a" && grep -qx launch-15s <<<"$a" \
     && [ "$b" = breakdown-reel ] && ! grep -qx breakdown-reel <<<"$c" && grep -q "do not filter" <<<"$e"
  then ok "recipes list --sequences: every skeleton (none of them in the recipe list), --seconds and --type narrow it, a recipe-only filter or --grammar with it is refused"
  else bad "recipes list --sequences ($rc/$rc2): $(echo $a) | $b | $e"; fi
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  sed 's/^id: .*/id: ci-copy/' recipes/seam/flash-cut.md > "$t/ok.md"; sed 's/^energy: .*/energy: 9/' "$t/ok.md" > "$t/bad.md"
  a=$(vh recipes check "$t/bad.md" 2>&1); rc=$?
  vh recipes check "$t/ok.md" >/dev/null && [ $rc = 1 ] && case "$a" in *energy*) true ;; *) false ;; esac \
    && ok "recipes check passes a valid copy and names the bad field" || bad "recipes check on a copy (bad one exited $rc)"
  sed 's/^qa: .*/qa: {peak:4}/' "$t/ok.md" > "$t/yaml.md"   # YAML reads {peak:4} as one key, "peak:4"
  a=$(vh recipes check "$t/yaml.md" 2>&1); rc=$?
  [ $rc = 1 ] && case "$a" in *"space after"*) true ;; *) false ;; esac \
    && ok "recipes check refuses frontmatter that YAML would read differently" || bad "recipes check on {peak:4} exited $rc"
  vh recipes check --json >/dev/null 2>&1; rc=$?
  [ $rc = 2 ] && ok "recipes check treats an option as bad usage" || bad "recipes check --json exited $rc"
  # the shot-grammar cards (recipes/shot/, kind grammar): listed by grammar, every grammar with --grammar alone (also
  # before another option); a card without one of its sections is refused (not sent to the recipes' template), and one
  # with nothing under 什么时候别用; a code twice in one grammar, and a README row that is not the card's; --grammar takes
  # no recipe filter, an unknown grammar is said as one, an empty --grammar= as naming none
  a=$(vh recipes list --grammar size --ids | tr '\n' ' '); vh recipes list --grammar zoom >/dev/null 2>"$t/e1"; rc=$?
  vh recipes list --grammar size --intent hook >/dev/null 2>&1; rc2=$?
  d=$(vh recipes list --grammar --ids | wc -l | tr -d ' '); e=$(vh recipes list --grammar 2>/dev/null | tail -n 1); vh recipes list --grammar= >/dev/null 2>"$t/e2"; rc4=$?
  sed -e 's/^id: .*/id: ci-card/' -e 's/^## 什么时候别用/## 别处/' recipes/shot/close-up.md > "$t/card.md"
  b=$(vh recipes check "$t/card.md" 2>&1); rc3=$?
  python3 "$ROOT/tools/ci/py/smoke_checks/empty_section_card.py" recipes/shot/close-up.md </dev/null > "$t/empty.md"
  f=$(vh recipes check "$t/empty.md" 2>&1); rc5=$?
  c=$(python3 "$ROOT/tools/ci/py/smoke_checks/grammar_code_twice.py" </dev/null 2>&1 | tr '\n' ' ')
  if [ "$a" = "close-up extreme-close extreme-wide long medium medium-close wide " ] && [ "$rc:$rc2:$rc3:$rc4:$rc5" = 2:2:1:2:1 ] && [ "$c" = "1 1 " ] \
     && [ "$d" = "$(ls recipes/shot/*.md | wc -l | tr -d ' ')" ] && grep -q "^$d shot-grammar cards" <<<"$e" \
     && grep -q "zoom is no grammar" "$t/e1" && grep -q "names no grammar" "$t/e2" \
     && grep -q "missing body section(s): ## 什么时候别用 (every shot-grammar card has" <<<"$b" && ! grep -q "_TEMPLATE" <<<"$b" && grep -q "## 什么时候别用: no item under it" <<<"$f"
  then ok "recipes list --grammar lists the shot-grammar cards by grammar, all of them alone; check refuses a card without its sections or with none under one, a code twice in a grammar, a README row that is not the card's; --grammar takes no recipe filter, and says an unknown or a missing grammar"
  else bad "the shot-grammar cards: [$a] [$d] [$e] exit $rc:$rc2:$rc3:$rc4:$rc5, [$c] | $(printf '%s' "$b$f" | tail -c 300) | $(cat "$t/e1" "$t/e2" | head -c 200)"; fi
  # a recipe's README row is the whole row its card makes (its one-liner too: only energy, length and status were held to
  # the card), however it is spaced (a row with blanks after it was never compared; one spaced otherwise is said to be),
  # and a sequence that lacks a section is pointed to a sequence, not to the recipes' template
  sed -e 's/^id: .*/id: ci-seq/' -e 's/^## 限额/## 别的/' recipes/sequences/launch-15s.md > "$t/seq.md"
  b=$(vh recipes check "$t/seq.md" 2>&1); rc=$?
  c=$(python3 "$ROOT/tools/ci/py/smoke_checks/readme_row_spacing.py" </dev/null 2>&1 | tr '\n' ' ')
  if [ "$rc" = 1 ] && grep -q "## 限额 (every sequence has" <<<"$b" && ! grep -q "_TEMPLATE" <<<"$b" && [ "$c" = "1 1 1 0 " ]
  then ok "recipes check: a README row is the whole row its card makes (a one-liner that differs too), however it is spaced (spacing alone is said as such); a sequence without a section is pointed to the sequences"
  else bad "recipes check on a README row and a sequence (exit $rc, rows $c): $(printf '%s' "$b" | tail -c 300)"; fi
  a=$(vh recipes list -h 2>&1); rc=$?; b=$(vh recipes check --help 2>&1); rc2=$?
  case "$rc:$rc2|$a|$b" in "0:0|"*"usage: bin/vh recipes list"*"|"*"usage: bin/vh recipes list"*) ok "recipes list -h and check --help print the help" ;;
    *) bad "recipes list -h / check --help exited $rc / $rc2: $(printf '%s' "$a" | head -c 200)" ;; esac
  # help, not a run: captions -h and --help print the usage (it took -h for a project's name, exit 2); tools/fetch_media.sh
  # -h and --help print theirs and fetch nothing (-h was a word, and matched every path with "-h" in it: a dead URL here,
  # so nothing could come down either way), and an option it does not know is 2
  a=$(vh captions -h 2>&1); rc=$?; b=$(vh captions --help 2>&1); rc2=$?
  c=$(VH_MEDIA_URL=http://127.0.0.1:9/none tools/fetch_media.sh -h 2>&1); rc3=$?
  d=$(VH_MEDIA_URL=http://127.0.0.1:9/none tools/fetch_media.sh --help 2>&1); rc4=$?
  VH_MEDIA_URL=http://127.0.0.1:9/none tools/fetch_media.sh -x >/dev/null 2>&1; rc5=$?
  case "$rc:$rc2:$rc3:$rc4:$rc5|$a|$b|$c|$d" in "0:0:0:0:2|usage: bin/vh captions"*"|usage: bin/vh captions"*"|"*"usage: tools/fetch_media.sh"*"|"*"usage: tools/fetch_media.sh"*)
      case "$c$d" in *"fetch "*|*"could not download"*) bad "tools/fetch_media.sh --help went on to fetch: $(printf '%s' "$c$d" | tail -c 300)" ;;
        *) ok "captions -h and --help print the usage; tools/fetch_media.sh -h and --help print theirs and fetch nothing, an option it does not know exits 2" ;; esac ;;
    *) bad "the help of captions and tools/fetch_media.sh (exit $rc:$rc2:$rc3:$rc4:$rc5): $(printf '%s | %s' "$a" "$c" | head -c 400)" ;; esac
  # doctor's size of the reference repos is worked out, not written in: from the ones fetched when there are some, else
  # what install.sh tells the one installing
  a=$(python3 "$ROOT/tools/ci/py/smoke_checks/install_says_refs.py" </dev/null 2>&1)
  b=$(grep -o 'reference repos (about [0-9.]* [MG]B' install.sh | grep -o '[0-9.]* [MG]B')
  case "$a" in "0/37 repos fetched; an agent fetches the one a doc points to when it first needs it"*"all 37 now: bash references/fetch.sh (about $b)"*"31/37 repos fetched;"*"(about 255 MB, at the size of the 31 here)"*)
      ok "doctor: the reference repos' size from the ones fetched (31 of 37 at 214 MB: about 255 MB), else as install.sh says it ($b)" ;;
    *) bad "doctor's line for the reference repos: $a (install.sh says: ${b:-nothing found})" ;; esac
  # the reference repos come on first use: references/fetch.sh <dir> says what, from where and how big before it fetches one,
  # for each kind of fetch (full, sparse, text only), through a stand-in git; one asked for by name that does not come exits 1;
  # every repo has a size; an unknown name exits 2; a full fetch with no network is one line and exit 0; install.sh fetches
  # them all only with --refs
  ft=$(mktemp -d "${TMPDIR:-/tmp}/vh-fetch.XXXXXX"); mkdir -p "$ft/references" "$ft/bin"; cp references/fetch.sh "$ft/references/"
  printf '#!/bin/sh\ncase "$1" in clone) [ -n "$FAIL" ] && { echo "fatal: could not resolve host" >&2; exit 128; }; for a; do d=$a; done; mkdir -p "$d/.git" ;; esac\nexit 0\n' > "$ft/bin/git"; chmod +x "$ft/bin/git"
  fe() { env PATH="$ft/bin:$PATH" "$@" bash "$ft/references/fetch.sh" ${FA[@]+"${FA[@]}"} 2>&1; }
  FA=(PDoomVideo); a=$(fe); FA=(hyperframes); b=$(fe); FA=(vox-director); c=$(fe)   # full, sparse, text only
  FA=(Paper-Cut); d=$(fe FAIL=1); rd=$?; FA=(no-such-repo); e=$(fe); re=$?; rm -rf "$ft/references/repos"; FA=(); f=$(fe FAIL=1); rf=$?
  sz=$(sed -n '/^SIZES="/,/^"/p' references/fetch.sh | tr " " "\n" | grep -v '^SIZES\|^"\|^$' | paste - - | cut -f1 | sort)
  names=$(grep -E '^(full|sparse|textonly) ' references/fetch.sh | awk '{print $3}' | sort)
  if case "$a" in "fetching PDoomVideo from github.com/JohnHeibel/PDoomVideo (about "*" MB, read-only"*) true ;; *) false ;; esac \
    && case "$b" in "fetching hyperframes from github.com/heygen-com/hyperframes (about "*) true ;; *) false ;; esac \
    && case "$c" in "fetching vox-director from github.com/Alisa0808/vox-director (under 1 MB, read-only"*) true ;; *) false ;; esac \
    && [ $rd = 1 ] && case "$d" in *"skip Paper-Cut (clone failed: fatal: could not resolve host)"*) true ;; *) false ;; esac \
    && [ $re = 2 ] && case "$e" in "no reference repo named no-such-repo"*) true ;; *) false ;; esac \
    && [ $rf = 0 ] && [ "$(printf '%s\n' "$f" | wc -l | tr -d ' ')" = 1 ] && case "$f" in "skipped $(printf '%s\n' "$names" | wc -l | tr -d ' ') (no network?"*) true ;; *) false ;; esac \
    && [ -n "$names" ] && [ "$sz" = "$names" ] && grep -q 'REFS=0;' install.sh && grep -q -- '--refs) REFS=1' install.sh
  then ok "references/fetch.sh: one repo by name says what, where from and how big first (full, sparse and text only), exits 1 when it did not come, 2 for an unknown name; every repo has a size; all of them with no network: one line, exit 0; install.sh only with --refs"
  else bad "references/fetch.sh ($rd/$re/$rf): $a | $b | $c | $d | $e | $(printf '%s' "$f" | head -c 200)"; fi
  rm -rf "$ft"
  # doctor --first, the installer's last lines: ready only when a first film has what it needs; each missing one with how to
  # get it; in a Chinese locale a missing Chinese font is not ready; on Linux the render browser's missing libraries are not
  # ready, and libraries it could not ask about are "not checked" (exit 3), not ready; an outdated agent is told to update;
  # with no python3 at all (bin/vh's bare doctor) it is not ready either (exit 1)
  a=$(python3 "$ROOT/tools/ci/py/smoke_checks/doctor_readiness.py" </dev/null 2>&1)
  ft=$(mktemp -d "${TMPDIR:-/tmp}/vh-nopy.XXXXXX"); mkdir -p "$ft/bin"
  for f in /usr/bin/* /bin/*; do n=$(basename "$f"); case "$n" in python*|pydoc*) continue ;; esac; [ -e "$ft/bin/$n" ] || [ -L "$ft/bin/$n" ] || ln -s "$f" "$ft/bin/$n"; done
  for n in node ffmpeg git; do command -v "$n" >/dev/null && ln -sf "$(command -v "$n")" "$ft/bin/$n"; done
  b=$(PATH="$ft/bin" "$VH_BASH" "$ROOT/bin/vh" doctor --first 2>&1); rb=$?; rm -rf "$ft"
  if case "$a" in "ready not not ready not unchecked not"*) true ;; *) false ;; esac \
    && case "$a" in *"✓ Ready for a first film: Node, FFmpeg, Python 3, uv, a browser to render with, Claude Code"*"downloads its own Chrome once"*"- Voice: the first bin/vh tts downloads the local voice once (about 2.6 GB"*"--provider edge needs only a small package"*) true ;; *) false ;; esac \
    && case "$a" in *"  uv (it runs the Python tools"*"  a browser to render with → get chrome"*"  Claude Code or Codex →"*"- Voice: bin/vh tts --provider edge (free, online; only a small package)"*) true ;; *) false ;; esac \
    && case "$a" in *"  a Chinese font (Chinese text would draw as boxes) → sudo apt install fonts-noto-cjk"*"! Chinese text: no Chinese font here"*) true ;; *) false ;; esac \
    && case "$a" in *"the render browser's system libraries (libnspr4.so, libnss3.so) → sudo apt install libnspr4 libnss3"*"? Nearly ready"*"not checked:"*"Claude Code is out of date (1.0) → update it"*) true ;; *) false ;; esac \
    && [ $rb = 1 ] && case "$b" in *"python3  not found"*) true ;; *) false ;; esac
  then ok "doctor --first: ready only with Node, FFmpeg, Python 3, uv, a browser (or a platform whose first render brings one) and its libraries, an agent, a Chinese font in a Chinese locale; each missing one with how to get it; libraries not asked about are not checked (3); an old agent is told to update; no python3: not ready (1)"
  else bad "doctor --first (no python3: exit $rb): $(printf '%s' "$a" | head -c 900) | $(printf '%s' "$b" | head -3)"; fi
  # the big first downloads (tools/audio/firstuse.py) are said by bin/vh before they start: tts with the local voice and with
  # --align local, voices audition with the local voice, pace --align whisper (uv and the Hub stood in for: uv says the
  # packages are not cached); uv then runs without -q, so its download lines show; a project with no script gets the sample
  # and no package at all; the model's progress reaches the terminal even inside the redirect a loader runs in. Apple Silicon:
  # the lines; elsewhere these do not run, and nothing is said
  ft=$(mktemp -d "${TMPDIR:-/tmp}/vh-firstuse.XXXXXX"); mkdir -p "$ft/bin" "$ft/p/audio" "$ft/q"; echo "一句话" > "$ft/p/audio/script.txt"; : > "$ft/t.txt"
  printf '#!/bin/sh\necho "uv $*" >> "%s/calls"\ncase "$*" in *--offline*) exit 1 ;; esac\nexit 0\n' "$ft" > "$ft/bin/uv"; chmod +x "$ft/bin/uv"
  fu() { env PATH="$ft/bin:$PATH" HF_HOME="$ft/hf" "$VH_BASH" "$ROOT/bin/vh" "$@" 2>&1; }
  a=$(fu tts "$ft/p"); b=$(fu tts "$ft/p" --align local); c=$(fu voices audition --provider qwen --voices x --text "$ft/t.txt"); d=$(fu pace "$ft/p" --align whisper)
  calls=$(cat "$ft/calls" 2>/dev/null); : > "$ft/calls"; e=$(fu tts "$ft/q"); re=$?; qcalls=$(cat "$ft/calls" 2>/dev/null)
  g=$(python3 "$ROOT/tools/ci/py/smoke_checks/firstuse_progress.py" "$ft/hf" </dev/null)
  case "$(uname -s) $(uname -m)" in
    "Darwin arm64")
      if case "$a" in *"first use of the local voice: about 2.6 GB to download once"*"--provider edge needs only a small package"*) true ;; *) false ;; esac \
        && case "$b" in *"first use of the local Whisper and the local voice: about 6.2 GB"*) true ;; *) false ;; esac \
        && case "$c" in *"first use of the local voice"*) true ;; *) false ;; esac && case "$d" in *"first use of the local Whisper: about 3.6 GB"*"--align gemini"*) true ;; *) false ;; esac \
        && printf '%s\n' "$calls" | grep -q '^uv run --no-project --with mlx-audio' && ! printf '%s\n' "$calls" | grep -q '^uv run -q --no-project --with mlx-audio' \
        && [ $re = 1 ] && [ -z "$qcalls" ] && [ -s "$ft/q/audio/script.txt" ] && [ "${g:-0}" -ge 2 ]
      then ok "first downloads: tts, tts --align local, voices audition and pace --align whisper say theirs first (size, the way around), uv shows its lines; no script: the sample and no package; the model's progress gets past a redirect"
      else bad "first downloads: $a | $b | $c | $d | calls: $(printf '%s' "$calls" | head -c 300) | no script ($re): $qcalls | progress lines: $g"; fi ;;
    *)
      if ! printf '%s' "$a$b$c$d" | grep -q "first use of" && [ $re = 1 ] && [ -z "$qcalls" ] && [ "${g:-0}" -ge 2 ]
      then ok "first downloads: not on this platform (the local voice and Whisper are Apple Silicon only), so nothing said; no script: the sample and no package; the model's progress gets past a redirect"
      else bad "first downloads here: $a | $b | no script ($re): $qcalls | progress lines: $g"; fi ;;
  esac
  rm -rf "$ft"
  # the download mirrors: this machine's settings (tools/settings.py) in a file of their own, read on every bin/vh run. With
  # "mirror": "cn" bin/vh exports the variables of tools/mirrors.txt for what it runs; a source the person set stays theirs (the
  # variable, npm's registry in an .npmrc, uv's index in a uv.toml); once it is not cn, the ones a bin/vh before exported
  # (inherited, as Studio's agents have them) are taken out again, and a value of the person's own is left
  mt=$(mktemp -d "${TMPDIR:-/tmp}/vh-mirror.XXXXXX"); mh="$mt/home"; mkdir -p "$mh"
  local swpin chrome_rc chrome_note
  swpin=$(python3 "$ROOT/tools/hf_browser.py" pin "$ROOT/styles/_swatch") || swpin=""
  if [ -n "$swpin" ]; then   # a ready swatch browser, so settings mirror cn stays offline in this test
    mkdir -p "$mh/.cache/hyperframes/chrome/chrome-headless-shell/test-$swpin"
    touch "$mh/.cache/hyperframes/chrome/chrome-headless-shell/test-$swpin/chrome-headless-shell"
  fi
  if [ -d "$ROOT/styles/_swatch/node_modules/hyperframes" ]; then chrome_rc=0; chrome_note="(swatch)"
  else chrome_rc=1; chrome_note="no swatch install"; fi
  mv_() { env -u npm_config_registry -u HF_ENDPOINT -u UV_DEFAULT_INDEX -u UV_INDEX_URL -u ELECTRON_MIRROR -u UV_PYTHON_INSTALL_MIRROR -u OVH_MIRROR -u NPM_CONFIG_USERCONFIG HOME="$mh" XDG_CONFIG_HOME="$mt/c" "$@"; }
  envj() { python3 -c 'import json, sys; d = json.load(sys.stdin); e = d["environment"]; print(d["mirror"], " ".join(f"{k}={e[k]}" for k in sorted(e)), [k["kind"] for k in d.get("kept_own", [])])'; }
  a=$(mv_ bin/vh settings mirror --get; mv_ bin/vh settings mirror cn --why "a test" >/dev/null; mv_ bin/vh settings --json | envj
      mv_ npm_config_registry=https://mine.example bin/vh settings --json | envj
      mv_ bin/vh settings mirror off >/dev/null
      mv_ OVH_MIRROR=cn npm_config_registry=https://registry.npmmirror.com HF_ENDPOINT=https://hf-mirror.com UV_DEFAULT_INDEX=https://mine.example/simple bin/vh settings --json | envj
      mv_ bin/vh settings mirror nope 2>/dev/null; echo "exit $?")
  want="auto
cn ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/ HF_ENDPOINT=https://hf-mirror.com UV_DEFAULT_INDEX=https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple UV_PYTHON_INSTALL_MIRROR=https://registry.npmmirror.com/-/binary/python-build-standalone npm_config_registry=https://registry.npmmirror.com []
cn ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/ HF_ENDPOINT=https://hf-mirror.com UV_DEFAULT_INDEX=https://mirrors.tuna.tsinghua.edu.cn/pypi/web/simple UV_PYTHON_INSTALL_MIRROR=https://registry.npmmirror.com/-/binary/python-build-standalone npm_config_registry=https://mine.example ['npm']
off ELECTRON_MIRROR=None HF_ENDPOINT=None UV_DEFAULT_INDEX=https://mine.example/simple UV_PYTHON_INSTALL_MIRROR=None npm_config_registry=None []
exit 2"
  # a registry of the person's own in their .npmrc and a uv.toml: not exported over, and said
  mv_ bin/vh settings mirror cn >/dev/null; printf 'registry=https://corp.example/npm/\n' > "$mh/.npmrc"; mkdir -p "$mt/c/uv"; printf 'index-url = "https://corp.example/pypi/simple"\n' > "$mt/c/uv/uv.toml"
  b=$(mv_ bin/vh settings --json | envj; mv_ bin/vh settings | grep -c 'your own source stays'); rm -f "$mh/.npmrc" "$mt/c/uv/uv.toml"
  wantb="cn ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/ HF_ENDPOINT=https://hf-mirror.com UV_DEFAULT_INDEX=None UV_PYTHON_INSTALL_MIRROR=https://registry.npmmirror.com/-/binary/python-build-standalone npm_config_registry=None ['npm', 'pypi']
2"
  c=$(awk '!/^#/ && NF { if ($4 !~ /^https:\/\//) print "not https: " $1 }' tools/mirrors.txt)
  # HyperFrames' Chrome: only through the mirror helper with cn, and not for an inherited OVH_MIRROR once the setting is off; a
  # folder without its own install uses the swatch when installed, or reports the missing install (the installer goes on)
  hp="$mt/hfp"; mkdir -p "$hp/node_modules/hyperframes/dist" "$hp/node_modules/.bin"; printf 'var CHROME_VERSION = "152.0.1.2";\n' > "$hp/node_modules/hyperframes/dist/a.js"
  printf '#!/bin/sh\necho "$*" >> "%s/browsers.log"\n' "$mt" > "$hp/node_modules/.bin/browsers"; chmod +x "$hp/node_modules/.bin/browsers"
  d=$(mv_ bin/vh settings chrome "$hp" 2>&1 >/dev/null; mv_ bin/vh settings mirror off >/dev/null; mv_ OVH_MIRROR=cn bin/vh settings chrome "$hp"
      mkdir -p "$mt/empty"; mv_ bin/vh settings mirror cn >/dev/null; mv_ bin/vh settings chrome "$mt/empty" 2>&1; echo "exit $?"; mv_ bin/vh settings mirror auto >/dev/null)
  chr=$(sed -n '/settings chrome || true/p' install.sh | sed 's/  *#.*$//'); mkdir -p "$mt/inst/bin"; printf '#!/bin/sh\necho "! no HyperFrames yet" >&2; exit 1\n' > "$mt/inst/bin/vh"; chmod +x "$mt/inst/bin/vh"
  e=$(cd "$mt/inst" && OVH_MIRROR=cn bash -euo pipefail -c "$chr; echo went on" 2>&1)
  if [ "$a" = "$want" ] && [ "$b" = "$wantb" ] && [ -z "$c" ] && [ "$(cat "$mt/browsers.log" 2>/dev/null)" = "install chrome-headless-shell@152.0.1.2 --path $mh/.cache/hyperframes/chrome --base-url https://cdn.npmmirror.com/binaries/chrome-for-testing" ] \
    && case "$d" in *"HyperFrames' Chrome 152.0.1.2 from the mirror"*"the mirrors are not on"*"$chrome_note"*"exit $chrome_rc") true ;; *) false ;; esac \
    && [ "$(printf '%s\n' "$e" | tail -1)" = "went on" ]
  then ok "mirrors: read on every run; cn exports tools/mirrors.txt's variables (one the person set stays, and npm's or uv's own registry is not exported over, and said); off takes out what an earlier bin/vh exported, not the person's own; HyperFrames' Chrome through the mirror only with cn, using the resolved install, and the installer goes on when it is missing"
  else bad "mirrors: $a | own: $b | $c | chrome: $(cat "$mt/browsers.log" 2>/dev/null) / $d | installer: $e"; fi
  # install.sh's probe: npmjs through npm (its own proxy counts), Hugging Face and Google's storage through curl, twice each;
  # cn when one fails twice and its mirror answers, the reason saying what happened; one failed try is not a failure; off is
  # kept and stops the trying; a choice that cannot be kept still uses the mirrors for this run
  mkdir -p "$mt/bin"
  printf '#!/bin/sh\n[ -n "$NPM_DOWN" ] && { echo "npm error code ENOTFOUND" >&2; exit 1; }; exit 0\n' > "$mt/bin/npm"
  printf '#!/bin/sh\nfor a; do u=$a; done\ncase "$u" in *huggingface.co*) [ -n "$HF_DOWN" ] && exit 28; if [ -n "$HF_FLAKY" ] && [ ! -e "$HF_FLAKY" ]; then : > "$HF_FLAKY"; exit 6; fi ;; *registry.npmjs.org*) [ -n "$CURL_NPM_DOWN" ] && exit 7 ;; esac\nexit 0\n' > "$mt/bin/curl"
  chmod +x "$mt/bin/npm" "$mt/bin/curl"
  sed -n '/^reach() {/,/^eval "\$(python3 tools\/settings.py env/p' install.sh > "$mt/probe.sh"
  probe() { (env -u npm_config_registry -u HF_ENDPOINT -u OVH_MIRROR PATH="$mt/bin:$PATH" HOME="$mh" XDG_CONFIG_HOME="$mt/$1" "${@:2}" bash -euo pipefail -c 'MIRROR=${MIRROR:-}; . "$1"; echo "now $(bin/vh settings mirror --get) ${HF_ENDPOINT:-official}"' _ "$mt/probe.sh" 2>&1 | tail -1); }
  f1=$(probe p1 HF_DOWN=1); f2=$(probe p2); f3=$(probe p3 MIRROR=off HF_DOWN=1); f4=$(probe p4 HF_FLAKY="$mt/flaky"); f5=$(probe p5 CURL_NPM_DOWN=1); f6=$(probe p6 NPM_DOWN=1)
  mkdir -p "$mt/ro"; chmod 555 "$mt/ro"; f7=$(probe ro HF_DOWN=1); chmod 755 "$mt/ro"
  why=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["mirror_why"])' "$mt/p1/ovh/settings.json" 2>&1)
  why6=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["mirror_why"])' "$mt/p6/ovh/settings.json" 2>&1)
  if [ -s "$mt/probe.sh" ] && [ "$f1" = "now cn https://hf-mirror.com" ] && [ "$f2" = "now auto official" ] && [ "$f3" = "now off official" ] \
    && [ "$f4" = "now auto official" ] && [ "$f5" = "now auto official" ] && [ "$f6" = "now cn https://hf-mirror.com" ] && [ "$f7" = "now auto https://hf-mirror.com" ] \
    && case "$why" in "install.sh, "*": huggingface.co: it did not answer in 5 s, twice, and hf-mirror.com answered") true ;; *) false ;; esac \
    && case "$why6" in *"registry.npmjs.org: its name did not resolve, twice, and registry.npmmirror.com answered") true ;; *) false ;; esac
  then ok "install.sh's probe: npmjs through npm, Hugging Face and Google's storage twice each; cn when one fails and its mirror answers, with what happened; one failed try is not a failure; off is kept; a choice it cannot keep still uses the mirrors for this run"
  else bad "install.sh's probe: $f1 / $f2 / $f3 / $f4 / $f5 / $f6 / $f7 | $why | $why6"; fi
  # this machine's settings file: two writers both land (deterministically: the second writes while the first holds the lock
  # between its read and its write); a key given as None goes, an unknown one stays; set_mirror writes what the command writes;
  # a file that is not a JSON object is kept as settings.json.bad; one of a newer version is not written over; an XDG_CONFIG_HOME
  # that is not absolute is ignored; a key nested in another is not the mirror; an unwritable folder is one line, no traceback
  a=$(cd "$ROOT" && XDG_CONFIG_HOME="$mt/w" HOME="$mh" python3 "$ROOT/tools/ci/py/smoke_checks/settings_writers.py" </dev/null 2>&1)
  if [ "$a" = "1 1 None dark 1 cn True True True auto 1 2 True auto True True True 1 False True" ]
  then ok "settings: two writers both land (the second waits for the first's lock); None takes a key out, an unknown one stays; set_mirror writes what the command writes; a broken file kept as .bad; a newer version not written over; one reader (a nested key is not the mirror); a relative XDG_CONFIG_HOME ignored; an unwritable folder one line"
  else bad "settings: $a"; fi
  # the writes a client makes through bin/vh settings: set and mirror --json print what settings --json prints next, which is
  # what tools/settings.py's functions give; exports, the variables a long-lived process sets after a change: each mirror
  # variable and OVH_MIRROR=cn under cn, null for each back to auto when they were inherited; --no-chrome fetches nothing
  if a=$(python3 "$ROOT/tools/ci/py/smoke_checks/settings_commands.py" "$VH_BASH" "$ROOT" </dev/null 2>&1)
  then ok "settings set and mirror --json print what settings --json prints next and the functions give (exports: the mirror variables and OVH_MIRROR=cn under cn, null for each back to auto when they were inherited, one of the person's own kept); the words on stderr; --no-chrome fetches nothing, a --why of those words is the why; a newer file refused, an unwritable folder failed: $a"
  else bad "settings set, mirror --json, exports: $(printf '%s' "$a" | tail -c 900)"; fi
  # the API keys, on a password store of the check's own (a keychain file on macOS, a stand-in secret-tool on Linux)
  if a=$(python3 "$ROOT/tools/ci/py/smoke_checks/keys_store.py" "$VH_BASH" "$ROOT" </dev/null 2>&1)
  then ok "settings keys, save and clear: what tools/keys.py says; no store: save refused, clear has nothing to do; saved: studio, and doctor --json says so; set in the environment too: env; taken out: gone; no key, nothing on stdin, an unknown name, a key on the command line refused; in a terminal not shown; keys.py saves, finds the environment first, clears; its words on Linux for no way without a key; the made-up keys never printed: $a"
  else bad "settings keys: $(printf '%s' "$a" | tail -c 900)"; fi
  # the help prints the whole header; a project made under cn records the mirror in its own lockfile, so no committed one may
  x=$(bash install.sh -h); lk=$(git ls-files '*package-lock.json' | xargs grep -l 'npmmirror\|tuna.tsinghua\|hf-mirror' 2>/dev/null)
  if case "$x" in *"--mirror cn|off"*"the first bin/vh tts with the default qwen provider on Apple Silicon (Linux/Windows default to edge"*"every bin/vh new short, promo, data or meme"*"Getting Started"*) true ;; *) false ;; esac && [ -z "$lk" ]
  then ok "install.sh -h prints its whole header; no committed lockfile names a mirror"
  else bad "install.sh -h or a lockfile with a mirror in it: $(printf '%s' "$x" | tail -2) | $lk"; fi
  rm -rf "$mt"
  # recipes sample: bad usage exits 2 before any render (an unknown id, a sequence, an unknown style); list --json names
  # the sheet a recipe carries (recipes check, above, holds every sketch to its sheet)
  vh recipes sample no-such-recipe >/dev/null 2>&1; rc=$?; vh recipes sample launch-15s >/dev/null 2>&1; rc2=$?
  vh recipes sample button-to-player --style no-such-style >/dev/null 2>&1; rc3=$?
  a=$(vh recipes list --family ui --json | python3 -c 'import json, os, sys; d = {r["id"]: r for r in json.load(sys.stdin)}; s = d["button-to-player"].get("sample", ""); print(s if os.path.isfile(s) else "missing")')
  case "$rc:$rc2:$rc3:$a" in "2:2:2:recipes/ui/media/button-to-player.jpg") ok "recipes sample: an unknown id, a sequence or an unknown style is bad usage; list --json names the sheet" ;;
    *) bad "recipes sample usage ($rc, $rc2, $rc3) / list --json sample: $a" ;; esac
  # a sheet shows the sketch as it is: unchanged, sample keeps it without rendering; check names a sketch changed since
  # its sheet, a sheet over its size, and a sketch that leans on a clock (tools/purity.py)
  a=$(vh recipes sample button-to-player 2>&1); rc=$?
  b=$(python3 "$ROOT/tools/ci/py/smoke_checks/recipes_sketches.py" </dev/null 2>&1)
  sed 's/^id: .*/id: ci-impure/; s/const { W, H } = lib/const { W, H } = lib, j = Math.random()/' recipes/ui/button-to-player.md > "$t/impure.md"
  c=$(vh recipes check "$t/impure.md" 2>&1); rc2=$?
  case "$rc:$a|$b|$rc2:$c" in "0:"*"is the sketch as it is"*"|stale big|1:"*"Math.random (hard rule 1"*) ok "recipes: an unchanged sketch is not rendered again; check names a sheet behind its sketch, a sheet too big and a sketch on a clock" ;;
    *) bad "recipes sample / check on sheets ($rc, $rc2): $a | $b | $c" ;; esac
  # packcheck counts X's way (a Chinese character 2, a link 23); "X" names X only standing alone, not inside "xhs"
  { printf '%s\n' '# PACKAGING' '## 发布文案' '### X / 推特'; python3 -c "print('简介：' + '字' * 127 + ' https://example.com/' + 'a' * 40 + '.')"
    printf '%s\n' '### B站 + X' '简介：两个平台'; python3 -c "print('字' * 139)"; printf '%s\n' '### 小红书 xhs' "简介：$(python3 -c "print('字' * 300)")"; } > "$t/PACKAGING.md"
  a=$(python3 "$ROOT/tools/packcheck.py" "$t/PACKAGING.md"); rc=$?
  case "$rc:$a" in 1:*"X / 推特: ✓ 简介 description 279 weighted"*"B站 + X: ✗ 简介 description 287 weighted"*"official, x)"*"小红书 xhs: · 简介 description 300 characters"*)
      ok "packcheck: X's limit in its weighted length (Chinese 2, a link 23), the tightest platform of a heading, a one-letter name standing alone" ;;
    *) bad "packcheck on X copy (rc $rc): $a" ;; esac
  # tags split at commas and 、 only (AI for Science is one), a # after a space starts a new one; a topic with a space is said
  # where a topic stops at it; B站's 10 has no source: said, not over; 视频号's title limit is second-hand and does count
  mkdir -p "$t/pk"
  { printf '%s\n' '# PACKAGING' '## 发布文案' '### B站' '标签：AI for Science, 科普、科研，a, b, c, d, e, f, g, h' '### 抖音' '标签：#AI for Science #科研' '### 小红书' '标签：#科研 #博士' '### YouTube' '标签：AI for Science, research'
    printf '%s\n' '### 视频号' "标题：$(python3 -c "print('字' * 51)")"; } > "$t/pk/PACKAGING.md"
  a=$(python3 "$ROOT/tools/packcheck.py" "$t/pk/PACKAGING.md" --json "$t/pk/pack.json"); rc=$?
  case "$rc:$a" in 1:*"B站: ! 标签 tags 11 tags (limit 10, unverified)"*"抖音: · 标签 tags 2 tags"*"抖音: a topic stops at a space there: AI for Science"*"小红书: · 标签 tags 2 tags"*"YouTube: · 标签 tags 2 tags"*"视频号: ✗ 标题 title 51 characters (limit 50, second-hand)"*)
      if printf '%s' "$a" | grep -Eq '(小红书|YouTube): a topic stops' || ! python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); sys.exit(0 if len(d["notes"])==1 and sum(f["over"] for f in d["fields"])==1 else 1)' "$t/pk/pack.json"
      then bad "packcheck's notes: $a"; else ok "packcheck: tags split at commas and 、 only, a spaced topic said where it stops at the space, a limit with no source said but not over"; fi ;;
    *) bad "packcheck on tags (rc $rc): $a" ;; esac
  # what X takes for a link (twitter-text's rules): a bare domain with a TLD it knows, with its path, Chinese straight
  # before it staying text; not after - _ . / @ $, not a file name with a TLD it does not know, not a host with no TLD
  if a=$(python3 "$ROOT/tools/ci/py/smoke_checks/packcheck_links.py" </dev/null); then ok "packcheck: X's links as twitter-text finds them, bare domains (example.com/path) included, not foo_bar.com, Node.js or tools/x.py"
  else bad "packcheck, X's links: $a"; fi
  rm -rf "$t"
  if ! command -v ffmpeg >/dev/null; then skip "mux / gif smoke" "ffmpeg not installed"; return; fi
  if python3 tools/audio/test_mixstate.py; then ok "mix/mux: failed and stale builds refused, previous audio preserved, deliberate duration changes"
  else bad "mix/mux build validity"; fi
  # subtitle languages come from the file name, never from folders (a home dir like /home/zhang used to tag everything chi)
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); mkdir -p "$t/zhang/en.v1.2"
  ffmpeg -nostdin -v error -f lavfi -i color=c=black:s=64x64:d=1 -pix_fmt yuv420p -f mp4 "$t/zhang/en.v1.2/final" \
    && ffmpeg -nostdin -v error -f lavfi -i sine=d=0.5 "$t/a.wav" \
    && printf '1\n00:00:00,000 --> 00:00:00,900\nhi\n' | tee "$t/zhang/captions.en.srt" "$t/zhang/captions.zh.srt" "$t/zhang/en.v1.2/subs.srt" >/dev/null
  if vh mux "$t/zhang/en.v1.2/final" "$t/a.wav" "$t/out.mp4" --allow-short "$t/zhang/captions.en.srt" "$t/zhang/captions.zh.srt" "$t/zhang/en.v1.2/subs.srt" >/dev/null; then
    langs=$(ffprobe -v error -select_streams s -show_entries stream_tags=language -of csv=p=0 "$t/out.mp4" | tr '\n' ' ')
    [ "$langs" = "eng chi und " ] && ok "mux tags subtitle languages by file name" || bad "mux subtitle languages: got '$langs', want 'eng chi und'"
    a=$(ffprobe -v error -select_streams a -show_entries stream=duration -of csv=p=0 "$t/out.mp4"); python3 -c "import sys; sys.exit(0 if abs(float('$a') - 1) < 0.05 else 1)" \
      && ok "mux pads short audio to the video length" || bad "mux audio duration $a, want 1.0"
  else bad "bin/vh mux"; fi
  # no subtitle files: an empty array under set -u, which bash before 4.4 (macOS /bin/bash) treats as unbound
  vh mux "$t/zhang/en.v1.2/final" "$t/a.wav" "$t/out-nosubs.mp4" --allow-short >/dev/null && [ -s "$t/out-nosubs.mp4" ] \
    && ok "mux without subtitle files" || bad "bin/vh mux without subtitle files"
  vh gif "$t/zhang/en.v1.2/final" 64 5 >/dev/null && [ -f "$t/zhang/en.v1.2/final.gif" ] && ok "gif names the output after the file, not a dotted folder" || bad "bin/vh gif output name"
  # bin/vh deliver: a 2 s master with sound and a subtitle track, cut to fit 0.5 MB (a ceiling worked out from the size),
  # a keyframe every 2 s, BT.709 tags, the tracks copied, the PSNR measured; a limit too small to hold a picture is refused
  ffmpeg -nostdin -v error -f lavfi -i "testsrc2=s=320x180:r=30:d=2" -f lavfi -i "sine=d=2" -c:v libx264 -crf 10 -pix_fmt yuv420p \
    -color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709 -c:a aac -shortest "$t/m0.mp4" \
    && vh mux "$t/m0.mp4" "$t/a.wav" "$t/master.mp4" --allow-short "$t/zhang/captions.zh.srt" >/dev/null
  a=$(vh deliver "$t/master.mp4" --max-gb 0.0005 --samples 2 2>&1); rc=$?
  if [ $rc = 0 ] && [ -s "$t/master.upload.mp4" ] && printf '%s' "$a" | grep -q 'PSNR against the master' && python3 "$ROOT/tools/ci/py/smoke_checks/deliver_upload.py" "$t/master.upload.mp4" </dev/null
  then ok "deliver: the upload copy fits the size asked for, keeps BT.709 and the sound and subtitle tracks, and says its PSNR; its record is version 1 and fits its schema"
  else bad "deliver (exit $rc): $(printf '%s' "$a" | tail -c 600)"; fi
  a=$(vh deliver "$t/master.mp4" --for bilibili,youtube --out "$t/master.platform.mp4" --psnr off 2>&1); rc=$?
  case "$rc:$a" in 0:*"fits 8 GB with room"*"✓ Bilibili web"*"✓ YouTube"*) ok "deliver --for: a short master far under the limits is encoded at CRF alone, no VBV numbers past x264's range" ;;
    *) bad "deliver --for on a short master: exit $rc: $(printf '%s' "$a" | tail -c 500)" ;; esac
  a=$(vh deliver "$t/master.mp4" --max-gb 0.00001 2>&1); rc=$?
  case "$rc:$a" in 2:*"too little"*) ok "deliver: a limit that leaves no room for the picture is refused (exit 2)" ;; *) bad "deliver with a tiny limit: exit $rc: $a" ;; esac
  # a master that tags no colour matrix, BT.601 as ffmpeg writes it from RGB unless told otherwise (Manim CE's are): refused
  # with no copy and the way out said; with --matrix bt601 its green is green in the copy (taken for BT.709, as deliver
  # did, it came out (0, 216, 0) under BT.709 tags); --matrix on a master that tags one is refused
  ffmpeg -nostdin -v error -f lavfi -i "color=c=0x00ff00:s=320x180:r=30:d=1,format=rgb24" -pix_fmt yuv420p -c:v libx264 -crf 10 "$t/u601.mp4"
  a=$(vh deliver "$t/u601.mp4" --psnr off 2>&1); rc=$?; [ -e "$t/u601.upload.mp4" ] && rc="$rc, a copy made"
  b=$(vh deliver "$t/u601.mp4" --matrix bt601 --psnr off 2>&1); rc2=$?
  c=$(vh deliver "$t/master.mp4" --matrix bt601 --out "$t/master.m.mp4" --psnr off 2>&1); rc3=$?
  g=$(ffmpeg -nostdin -v error -i "$t/u601.upload.mp4" -frames:v 1 -vf "scale=in_color_matrix=bt709:in_range=tv:out_range=pc:flags=accurate_rnd+full_chroma_int,format=rgb24" -f rawvideo - 2>/dev/null |
    python3 -c 'import sys; d = sys.stdin.buffer.read(); i = (90 * 320 + 160) * 3; p = d[i:i + 3]; print("ok" if len(p) == 3 and p[0] <= 3 and p[1] >= 252 and p[2] <= 3 else tuple(p))')
  if [ "$rc:$rc2:$rc3:$g" = 2:0:2:ok ] && grep -q 'tags no colour matrix' <<<"$a" && grep -q -- '--matrix bt601' <<<"$a" && grep -q 'tags bt709, which is what it goes by' <<<"$c"
  then ok "deliver: a master that tags no colour matrix is refused (exit 2, no copy, --matrix said); with --matrix bt601 its green stays green; --matrix on a tagged master is refused"
  else bad "deliver on an untagged BT.601 master (exit $rc:$rc2:$rc3, the copy's green $g): $(printf '%s | %s | %s' "$a" "$b" "$c" | tail -c 500)"; fi
  # deliver under Assets: strict, no browser: two renders of one page (sidecars as bin/vh render writes them) and another
  # page's scratch film. The older render loaded a picture with no record: it stops (its own check, not the newest film's);
  # the newer one goes, though the scratch film's picture has no record either. A ledger it cannot read stops it too;
  # under record that is said and the copy made
  s="$t/strict"; mkdir -p "$s/out" "$s/renders" "$s/assets"; printf -- '- Assets: strict\n' > "$s/BRIEF.md"
  printf 'a' > "$s/assets/a.png"; printf 'b' > "$s/assets/b.png"; printf '<p>' > "$s/index.html"; printf '<p>' > "$s/other.html"
  for f in out/old out/new renders/scratch; do cp "$t/master.mp4" "$s/$f.mp4"; done
  printf '{"page": "../index.html", "files": {"index.html": null, "assets/a.png": null}}' > "$s/out/old.mp4.render.json"
  printf '{"page": "../index.html", "files": {"index.html": null}}' > "$s/out/new.mp4.render.json"
  printf '{"page": "../other.html", "files": {"other.html": null, "assets/b.png": null}}' > "$s/renders/scratch.mp4.render.json"
  touch -t 202601010000 "$s/out/old.mp4"
  a=$(vh deliver "$s/out/old.mp4" --psnr off 2>&1); r1=$?
  b=$(vh deliver "$s/out/new.mp4" --psnr off 2>&1); r2=$?
  printf '{' > "$s/assets/ledger.json"
  c2=$(vh deliver "$s/out/new.mp4" --out "$s/out/new.2.mp4" --psnr off 2>&1); r3=$?
  sed 's/strict/record/' "$s/BRIEF.md" > "$s/BRIEF.tmp" && mv "$s/BRIEF.tmp" "$s/BRIEF.md"
  d=$(vh deliver "$s/out/new.mp4" --out "$s/out/new.3.mp4" --psnr off 2>&1); r4=$?
  if [ "$r1:$r2:$r3:$r4" = "2:0:2:0" ] && [ ! -e "$s/out/old.upload.mp4" ] && [ -s "$s/out/new.upload.mp4" ] && [ ! -e "$s/out/new.2.mp4" ] && [ -s "$s/out/new.3.mp4" ] \
     && case "$a" in *"✗ assets check: fail (1 fail"*"--film "*"out/old.mp4"*"assets/a.png"*"no copy made"*) true ;; *) false ;; esac \
     && case "$b" in *"assets check"*) false ;; *) true ;; esac \
     && case "$c2|$d" in *"could not run"*"no copy made"*"|"*"the asset ledger could not be read"*) true ;; *) false ;; esac
  then ok "deliver under Assets: strict checks the master's own render: an unrecorded picture stops it (exit 2, said), another film's does not; an unreadable ledger stops it; under record that is said and the copy made"
  else bad "deliver under Assets: strict (exit $r1 $r2 $r3 $r4): $(printf '%s' "$a|$b|$c2|$d" | tail -c 700)"; fi
  # bin/vh clean: a finished project's frames, render chunks, drafts and old takes go (to a stand-in Trash here, OVH_TRASH_DIR);
  # the film in out/final/, its covers, the review pages, the narration in use and its original, sources and docs stay
  c="$t/cl"; mkdir -p "$c/out/frames" "$c/out/.film.mp4.parts" "$c/out/final/covers" "$c/out/review" "$c/audio/takes" "$c/src" "$c/node_modules/x" "$t/home"
  for f in BRIEF.md film.html src/50-shots.js out/frames/a.png out/.film.mp4.parts/part000.mp4 out/draft1.mp4 out/film.mp4 out/film.mp4.render.json \
    out/final/film-4k.mp4 out/final/covers/a.png out/review/gate-1.html out/cues.json audio/voiceover.zh.wav audio/voiceover.zh.raw.wav \
    audio/voiceover.zh.v1.wav audio/music.wav audio/takes/b.wav audio/timeline.zh.json node_modules/x/i.js; do printf x > "$c/$f"; done
  a=$(vh clean "$c" 2>&1); rc=$?; [ -f "$c/out/draft1.mp4" ] && a="$a (draft still there)"
  b=$(OVH_TRASH_DIR="$t/home/trash" vh clean "$c" --yes --delete 2>&1); rc2=$?
  left=$(cd "$c" && find . -type f | sed 's|^\./||' | LC_ALL=C sort | tr '\n' ' ')   # byte order: the runner's locale sorts otherwise
  want=".ovh/activity.jsonl BRIEF.md audio/timeline.zh.json audio/voiceover.zh.raw.wav audio/voiceover.zh.wav film.html out/cues.json out/final/covers/a.png out/final/film-4k.mp4 out/review/gate-1.html src/50-shots.js "   # (the activity log stays)
  if [ $rc = 0 ] && printf '%s' "$a" | grep -q '9 item(s)' && printf '%s' "$a" | grep -q '(draft still there)' && [ $rc2 = 0 ] && [ "$left" = "$want" ] \
    && [ "$(find "$t/home" -name '*.wav' | wc -l | tr -d ' ')" = 3 ] && [ "$(find "$t/home" -name '*.mp4' | wc -l | tr -d ' ')" = 2 ]
  then ok "clean: lists first; then the film, covers, review pages, the narration in use and the sources stay, the rest goes (old takes and renders to the Trash)"
  else bad "clean: exit $rc / $rc2, left: $left | $(printf '%s' "$a$b" | tail -c 700)"; fi
  # what went to the Trash gives no space back until it is emptied, and Time Machine's local snapshots can hold it after that
  # (a stand-in tmutil lists two, so this runs where there is none); what was deleted outright says only the snapshots' part;
  # a run that does both says the two, the Trash's after it is emptied
  mkdir -p "$t/stub" && printf '#!/bin/sh\nprintf "com.apple.TimeMachine.2026-10-25-120000.local\\ncom.apple.TimeMachine.2026-10-25-130000.local\\n"\n' > "$t/stub/tmutil" && chmod +x "$t/stub/tmutil"
  c="$t/cl5"; mkdir -p "$c/out"; c2="$t/cl6"; mkdir -p "$c2/out/frames"; c3="$t/cl7"; mkdir -p "$c3/out/frames"
  for f in BRIEF.md out/final.mp4 out/draft.mp4; do printf x > "$c/$f"; done; for f in BRIEF.md out/final.mp4 out/frames/a.png; do printf x > "$c2/$f"; done
  for f in BRIEF.md out/final.mp4 out/draft.mp4 out/frames/a.png; do printf x > "$c3/$f"; done
  a=$(PATH="$t/stub:$PATH" OVH_TRASH_DIR="$t/home/trash5" vh clean "$c" --yes 2>&1); rc=$?
  b=$(PATH="$t/stub:$PATH" OVH_TRASH_DIR="$t/home/trash5" vh clean "$c2" --yes --delete 2>&1); rc2=$?
  d=$(PATH="$t/stub:$PATH" OVH_TRASH_DIR="$t/home/trash5" vh clean "$c3" --yes --delete 2>&1); rc3=$?
  if [ $rc = 0 ] && [ $rc2 = 0 ] && [ $rc3 = 0 ] && [ -f "$t/home/trash5/draft.mp4" ] \
    && printf '%s' "$d" | grep -q 'what went to the Trash frees its space when the Trash is emptied' \
    && printf '%s' "$d" | grep -q "Time Machine holds 2 local snapshot(s): data deleted since the last one stays on the disk until macOS drops them, the Trash's too once it is emptied" \
    && printf '%s' "$a" | grep -q 'what went to the Trash frees its space when the Trash is emptied' \
    && printf '%s' "$a" | grep -q "Time Machine's 2 local snapshot(s) can still hold it on the disk after that" && ! printf '%s' "$a" | grep -q 'data deleted since the last one' \
    && printf '%s' "$b" | grep -q 'Time Machine holds 2 local snapshot(s): data deleted since the last one stays' && ! printf '%s' "$b" | grep -q 'Trash is emptied'
  then ok "clean: what went to the Trash gives its space back when the Trash is emptied (snapshots can hold it after that); what was deleted says the snapshots' part; a run of both says both"
  else bad "clean's closing lines (exit $rc / $rc2 / $rc3): $(printf '%s' "$a" | tail -n 3 | tail -c 500) | $(printf '%s' "$b" | tail -n 2 | tail -c 300) | $(printf '%s' "$d" | tail -n 3 | tail -c 400)"; fi
  # a cover video inside out/final/ is not the film, so out/final.mp4 is; a path kept inside a folder that goes stays
  c="$t/cl2"; mkdir -p "$c/out/final/covers" "$c/out/frames"
  for f in BRIEF.md out/final/covers/loop.mp4 out/final.mp4 out/draft.mp4 out/frames/a.png out/frames/keep.png; do printf x > "$c/$f"; done
  a=$(vh clean "$c" --keep out/frames/keep.png 2>&1); rc=$?
  if [ $rc = 0 ] && printf '%s' "$a" | grep -q 'the film: out/final.mp4' && printf '%s' "$a" | grep -q 'out/draft.mp4' && printf '%s' "$a" | grep -q 'out/frames/a.png' \
    && ! printf '%s' "$a" | grep -Eq 'keep\.png|  out/final\.mp4|loop\.mp4'
  then ok "clean: a cover video does not make the film a render; a path kept inside a folder that goes stays"
  else bad "clean on covers and a kept path (exit $rc): $(printf '%s' "$a" | tail -c 600)"; fi
  # deliver's copy is the film to clean: its record (<copy>.deliver.json) keeps the copy, its master and itself, so a project
  # with no out/final/ clears its draft; out/check/ is check frames (rebuilt), but a video in it stays; a copy replaced
  # since its record is said and kept
  c="$t/cl3"; mkdir -p "$c/out/check/storyboard/frames"; cp "$t/master.mp4" "$c/out/film-4k.mp4"
  for f in BRIEF.md out/draft.mp4 out/check/sheet.png out/check/storyboard/frames/S01.png; do printf x > "$c/$f"; done
  vh deliver "$c/out/film-4k.mp4" --out "$c/out/film-4k.bili.mp4" --psnr off >/dev/null 2>&1; rc=$?
  a=$(vh clean "$c" 2>&1); rc2=$?
  printf x > "$c/out/check/clip.mp4"; printf x >> "$c/out/film-4k.bili.mp4"
  mkdir -p "$c/out/check/repro"; for f in BRIEF.md source.js cut.mp4; do printf x > "$c/out/check/repro/$f"; done   # a project of its own
  b=$(OVH_TRASH_DIR="$t/home/trash3" vh clean "$c" --yes --delete 2>&1); rc3=$?
  left=$(cd "$c" && find . -type f | sed 's|^\./||' | LC_ALL=C sort | tr '\n' ' ')
  want=".ovh/activity.jsonl BRIEF.md out/check/clip.mp4 out/check/repro/BRIEF.md out/check/repro/cut.mp4 out/check/repro/source.js out/film-4k.bili.mp4 out/film-4k.bili.mp4.deliver.json out/film-4k.mp4 "
  if [ $rc = 0 ] && [ $rc2 = 0 ] && [ $rc3 = 0 ] && [ "$left" = "$want" ] && [ -f "$t/home/trash3/draft.mp4" ] \
    && printf '%s' "$a" | grep -q "record out/film-4k.bili.mp4.deliver.json stays, and what it names): out/film-4k.bili.mp4, out/film-4k.mp4" \
    && printf '%s' "$a" | grep -Eq '^ +[0-9.]+ [KMG]?B  out/check/$' && printf '%s' "$a" | grep -Eq '^ +[0-9.]+ [KMG]?B  out/draft.mp4$' \
    && ! printf '%s' "$a" | grep -Eq '^ +[0-9.]+ [KMG]?B  out/film-4k' \
    && printf '%s' "$b" | grep -q 'the copy out/film-4k.bili.mp4 is not the file recorded' && printf '%s' "$b" | grep -q 'stays in out/check (a video, not a check frame): out/check/clip.mp4' \
    && printf '%s' "$b" | grep -q 'projects of their own inside, kept whole: out/check/repro'
  then ok "clean: deliver's record keeps the copy and its master as the film (a replaced copy is said); out/check goes as rebuilt, a video and a project of its own in it stay"
  else bad "clean after deliver: exit $rc / $rc2 / $rc3, left: $left | $(printf '%s' "$a$b" | tail -c 900)"; fi
  # a record cut short (unreadable): the copy its file name names still stays, never listed as a render to clear
  c="$t/cl4"; mkdir -p "$c/out"; printf x > "$c/BRIEF.md"; cp "$t/master.mp4" "$c/out/final.mp4"
  vh deliver "$c/out/final.mp4" --out "$c/out/upload.mp4" --psnr off >/dev/null 2>&1 && printf '{' > "$c/out/upload.mp4.deliver.json"
  a=$(vh clean "$c" 2>&1); rc=$?
  if [ $rc = 0 ] && printf '%s' "$a" | grep -q 'not a record bin/vh deliver can read; the copy its name names stays' \
    && printf '%s' "$a" | grep -q 'deliver.json stays, and what it names): out/upload.mp4' && ! printf '%s' "$a" | grep -Eq '^ +[0-9.]+ [KMG]?B  out/upload.mp4$'
  then ok "clean: an unreadable delivery record still keeps the copy its name names"
  else bad "clean with a broken delivery record (rc $rc): $(printf '%s' "$a" | tail -c 600)"; fi
  # a video the project names as a deliverable (PACKAGING.md, BRIEF's Deliverables) is the film, not a render; a comment names
  # nothing; a file on the asset ledger stays; a folder of the project's own in out/ is listed with what would go and stay
  c="$t/clnamed"; mkdir -p "$c/out/ch01" "$c/out/samples" "$c/out/review" "$c/assets"; printf -- '- Deliverables: film-4k.mp4, cover\n' > "$c/BRIEF.md"
  printf '%s\n' '<!-- not this: `out/draft.mp4` -->' '| 抖音 | `out/film-1080p.mp4`（2 GB） |' > "$c/PACKAGING.md"
  for f in out/film-1080p.mp4 out/film-4k.mp4 out/draft.mp4 out/ch01/ch01.mp4 out/ch01/sheet.png out/samples/keep.mp4; do printf x > "$c/$f"; done
  vh assets add "$c" out/samples/keep.mp4 --class own --origin self >"$t/clnamed.txt" 2>&1; b=$(cat "$t/clnamed.txt")
  a=$(vh clean "$c" 2>&1); rc=$?
  d=$(OVH_TRASH_DIR="$t/home/trash6" vh clean "$c" --yes 2>&1); rc2=$?
  left=$(cd "$c/out" && find . -type f | sed 's|^\./||' | LC_ALL=C sort | tr '\n' ' ')
  case "$b" in *"it is under out/"*) e=1 ;; *) e=0 ;; esac
  if [ $rc = 0 ] && [ $rc2 = 0 ] && [ "$e" = 1 ] && [ "$left" = "ch01/sheet.png film-1080p.mp4 film-4k.mp4 samples/keep.mp4 " ] \
    && printf '%s' "$a" | grep -q "named as deliverables (BRIEF.md's Deliverables, PACKAGING.md): out/film-4k.mp4, out/film-1080p.mp4" \
    && printf '%s' "$a" | grep -q 'on the asset ledger, stays (better under assets/): out/samples/keep.mp4' \
    && printf '%s' "$a" | grep -q "not known to clean" && printf '%s' "$a" | grep -Eq 'out/ch01/ .* would go, .* would stay' \
    && printf '%s' "$d" | grep -q 'then bin/vh assets check' && vh assets check "$c" >/dev/null 2>&1
  then ok "clean: a video the project names as a deliverable and a file on the ledger stay; a folder of its own is listed; it says to run assets check. assets add warns about out/"
  else bad "clean on named deliverables (rc $rc / $rc2, left: $left): $(printf '%s' "$a$b$d" | tail -c 900)"; fi
  # a source PACKAGING.md mentions is no film found, so nothing starts to go; a ledger record of "./" keeps nothing extra and does not crash it
  c="$t/clsrc"; mkdir -p "$c/out" "$c/footage" "$c/assets"; printf x > "$c/BRIEF.md"; printf '素材：`footage/raw.mp4`\n' > "$c/PACKAGING.md"
  for f in footage/raw.mp4 out/draft.mp4; do printf x > "$c/$f"; done
  printf '%s' '{"v": 1, "assets": [{"id": "z", "kind": "data", "path": "./"}]}' > "$c/assets/ledger.json"
  a=$(vh clean "$c" 2>&1); rc=$?
  if [ $rc = 0 ] && printf '%s' "$a" | grep -q 'no film found' && ! printf '%s' "$a" | grep -Eq 'draft.mp4|Traceback|named as deliverables'
  then ok "clean: a source PACKAGING.md mentions is no film found; a ledger record of the project itself keeps nothing extra"
  else bad "clean on a mentioned source (rc $rc): $(printf '%s' "$a" | tail -c 500)"; fi
  # spec: the file against the BRIEF's Output and Resolution lines (python3 only)
  mkdir -p "$t/sp/out"
  sp() { ffmpeg -nostdin -v error -f lavfi -i "color=c=0x202020:s=${1}:r=${2}:d=${5:-1},${3}" -pix_fmt yuv420p "$t/sp/out/$4.mp4"; }
  sp 320x180 30 "drawbox=x=40:y=40:w=80:h=40:c=white:t=fill,drawbox=x=200:y=100:w=60:h=40:c=orange:t=fill" ref
  sp 640x360 30 "drawbox=x=80:y=80:w=160:h=80:c=white:t=fill,drawbox=x=400:y=200:w=120:h=80:c=orange:t=fill" x2
  sp 640x360 30 "drawbox=x=80:y=80:w=160:h=80:c=white:t=fill,drawbox=x=400:y=200:w=120:h=80:c=orange:t=fill,noise=alls=30:allf=t+u" noisy
  sp 640x360 30 "drawbox=x=80:y=80:w=320:h=160:c=white:t=fill,drawbox=x=400:y=200:w=120:h=80:c=orange:t=fill" big
  sp 320x180 25 "drawbox=x=40:y=40:w=80:h=40:c=white:t=fill" fps25
  sp 160x90 15 "drawbox=x=20:y=20:w=40:h=20:c=white:t=fill" draft
  sp 320x180 30 "drawbox=x=40:y=40:w=80:h=40:c=white:t=fill" long 2
  brief() { printf '%s\n' '# BRIEF' '## Spec' "- Output: $1" "- Resolution: $2  <!-- 1080p | 4k -->" > "$t/sp/BRIEF.md"; }
  brief '320x180, 30 fps, exactly 1.0s (30 frames)' 1080p
  a=$(vh check "$t/sp/out/ref.mp4" 2>&1); rc=$?; b=$(vh check "$t/sp/out/x2.mp4" 2>&1); rb=$?; c=$(vh check "$t/sp/out/fps25.mp4" 2>&1); rcc=$?
  case "$rc:$a|$rb:$b|$rcc:$c" in 0:*"spec: 320x180, 30 fps, 30 frames"*"|1:"*"FAIL frame 640x360"*"Resolution: 1080p, 4k"*"|1:"*"FAIL 25.000 fps, the BRIEF says 30"*)
      ok "check compares the file with the BRIEF: size, a 4K the BRIEF doesn't list, frame rate" ;; *) bad "check against the BRIEF ($rc/$rb/$rcc): $a | $b | $c" ;; esac
  a=$(vh check "$t/sp/out/long.mp4" 2>&1); rc=$?; b=$(vh check "$t/sp/out/draft.mp4" 2>&1); rb=$?
  case "$rc:$a|$rb:$b" in 1:*"FAIL 2.000 s of picture, the BRIEF says exactly 1.0 s"*"|0:"*"WARN 160x90 is smaller than every delivery"*) ok "check: a wrong length fails; a smaller draft only warns" ;;
    *) bad "check length / draft ($rc/$rb): $a | $b" ;; esac
  brief '320x180, 30 fps, exactly 1.0s (30 frames)' '1080p、4k'; a=$(vh check "$t/sp/out/x2.mp4" 2>&1); rc=$?
  brief '320x180, 30 fps, {2–3}s' 1080p; b=$(vh check "$t/sp/out/ref.mp4" 2>&1); rb=$?
  brief '320x180, 30 fps, 约 5 s（150 帧）' 1080p; c=$(vh check "$t/sp/out/ref.mp4" 2>&1); rcc=$?
  case "$rc:$a|$rb:$b|$rcc:$c" in 0:*"spec: 640x360"*"|0:"*"WARN 1.0 s, outside the BRIEF's 2–3 s"*"|0:"*"spec: 320x180"*)
      case "$b$c" in *placeholders*|*FAIL*) bad "check: a range or an approximate length was misread: $b | $c" ;; *) ok "check reads 1080p、4k, warns outside a range, skips approximate lengths" ;; esac ;;
    *) bad "check: separators / range / approximate ($rc/$rb/$rcc): $a | $b | $c" ;; esac
  # a project instead of a video: its newest film, said; a copy for upload or an animatic is not the film; none yet, or a
  # folder that is no project: exit 2
  brief '320x180, 30 fps, exactly 1.0s (30 frames)' 1080p
  : > "$t/sp/out/ref.upload.mp4"; printf '{"output": "ref.upload.mp4", "master": "ref.mp4"}\n' > "$t/sp/out/ref.upload.mp4.deliver.json"; : > "$t/sp/out/animatic.mp4"
  python3 "$ROOT/tools/ci/py/smoke_checks/bump_mtimes.py" "$t/sp/out/ref.mp4" "$t/sp/out/ref.upload.mp4" "$t/sp/out/animatic.mp4" </dev/null
  a=$(vh check "$t/sp" 2>&1); rc=$?; b=$(vh check "$t/sp" --json 2>/dev/null); rb=$?; c=$(OVH_PROJECTS="$t" vh check sp 2>&1); rcc=$?
  rm -f "$t/sp/out/ref.upload.mp4" "$t/sp/out/ref.upload.mp4.deliver.json" "$t/sp/out/animatic.mp4"
  mkdir -p "$t/nf" "$t/nb"; printf '# BRIEF\n' > "$t/nf/BRIEF.md"
  o=$(vh check "$t/nf" 2>&1 >/dev/null); r2=$?; d=$(vh check "$t/nb" 2>&1 >/dev/null); r3=$?
  if [ "$rc:$rb:$rcc:$r2:$r3" = 0:0:0:2:2 ] && case "$a" in *"out/ref.mp4, the newest film in sp"*"spec: 320x180, 30 fps"*) true ;; *) false ;; esac && case "$c" in *"out/ref.mp4, the newest film"*) true ;; *) false ;; esac \
    && case "$o|$d" in *"no film yet"*"render one first"*"|"*"no BRIEF.md"*) true ;; *) false ;; esac && [ "$(printf '%s' "$b" | python3 -c 'import json, sys; print(json.load(sys.stdin)["video"])')" = out/ref.mp4 ]
  then ok "check on a project: its newest film, by folder or name, and it says which (not an upload copy or an animatic); no film yet says render first; a folder that is no project is said"
  else bad "check on a project ($rc/$rb/$rcc/$r2/$r3): $a | $c | $o | $d"; fi
  # a variable-rate file (a still stretch written as one long frame): its frames and its length as they are, and the
  # rate said, with a BRIEF and without (the length was frames ÷ the nominal rate: 45 frames over 3 s read as 1.5 s);
  # the same frames as Matroska, whose length is the track's DURATION tag, and through a pipe, which writes none (its
  # packets' times then); a DURATION tag with a language (DURATION-eng); and constant rate with the sound 1 s longer than
  # the picture, which is no variable rate (its length frames ÷ the rate, the sound's tail said apart)
  vf=(-nostdin -v error -f lavfi -i "color=c=0x202020:s=320x180:r=30:d=3,drawbox=x=40:y=40:w=80:h=40:c=white:t=fill" \
    -vf "select='not(between(n\,30\,74))'" -fps_mode vfr -pix_fmt yuv420p)
  ffmpeg "${vf[@]}" "$t/sp/out/vfr.mp4"; ffmpeg "${vf[@]}" "$t/sp/out/vfr.mkv"; ffmpeg "${vf[@]}" -f matroska - > "$t/sp/out/vfr-pipe.mkv"
  ffmpeg -nostdin -v error -f lavfi -i "color=c=0x202020:s=320x180:r=30:d=3" -f lavfi -i "sine=f=440:d=4" -pix_fmt yuv420p \
    -c:v libx264 -c:a aac "$t/sp/out/cfr-sound.mp4"
  brief '320x180, 30 fps, exactly 3.0s' 1080p; a=$(vh check "$t/sp/out/vfr.mp4" 2>&1); rc=$?
  mkdir -p "$t/vfr" && cp "$t/sp/out/vfr.mp4" "$t/vfr/"; b=$(python3 tools/speccheck.py "$t/vfr/vfr.mp4" 2>&1)
  c=$(for f in vfr.mkv vfr-pipe.mkv cfr-sound.mp4; do python3 tools/speccheck.py "$t/sp/out/$f" --brief "$t/sp/BRIEF.md" 2>&1; echo "exit $?"; done)
  d=$(python3 "$ROOT/tools/ci/py/smoke_checks/duration_tag.py" </dev/null 2>&1)
  case "$rc:$a|$b|$c|$d" in 0:*"spec: 320x180, 30 fps, 45 frames, 3.00 s"*"WARN frames and length disagree: 45 frames over 3.00 s"*"|"*"45 frames, 3.00 s; no BRIEF"*"WARN frames and length disagree"*"|"*"45 frames, 3.00 s against"*"WARN frames and length disagree: 45 frames over 3.00 s (15 a second; the nominal rate is 30)"*"exit 0"*"45 frames, 3.00 s against"*"WARN frames and length disagree: 45 frames over 3.00 s"*"exit 0"*"90 frames, 3.00 s against"*"s past the last frame (audio longer than the picture)"*"exit 0|3.0 0.0")
      case "$c" in *"90 frames"*"disagree"*) bad "check on constant rate with a longer sound: called a variable rate: $(printf '%s' "$c" | tail -c 400)" ;;
        *) ok "check on a variable-rate file: its frames and length as they are (45 frames, 3.00 s against exactly 3 s), with a BRIEF and without, as MP4, as Matroska (its DURATION tag, or its packets' times through a pipe); DURATION-eng read; constant rate with a longer sound is none" ;; esac ;;
    *) bad "check on a variable-rate file (rc $rc): $(printf '%s' "$a" | head -c 400) | $b | $(printf '%s' "$c" | tail -c 700) | $d" ;; esac
  brief '320x180, 30 fps, exactly 1.0s (30 frames)' '1080p, 4k'
  # check: one odd frame in a moving clip fails with its time; the same clip without it, or with a two-frame flash, passes
  if command -v uv >/dev/null || python3 -c "import numpy" 2>/dev/null; then
    for a in "clean:0" "odd:eq(n,30)" "flash2:between(n,30,31)"; do
      ffmpeg -nostdin -v error -f lavfi -i testsrc=s=320x180:r=30:d=2 -vf "drawbox=c=red:t=fill:enable='${a#*:}'" -pix_fmt yuv420p "$t/${a%%:*}.mp4"; done
    a=$(vh check "$t/clean.mp4" 2>&1) && o=$(vh check "$t/flash2.mp4" 2>&1) && case "$a$o" in *"no isolated frames in 60"*"no isolated frames in 60"*) true ;; *) false ;; esac \
      && ok "check passes a clip without an odd frame, and a two-frame flash" || bad "check on clean / two-frame flash clips: $a $o"
    a=$(vh check "$t/odd.mp4" 2>&1); rc=$?
    case "$rc:$a" in 1:*"1 isolated frame(s) in 60: 1.000 s"*"--no-browser-gpu"*) ok "check fails on one odd frame and names its time" ;; *) bad "check on one odd frame (rc $rc): $a" ;; esac
    a=$(vh check "$t/odd.mp4" --allow 0.4,1.0 2>&1); rc=$?
    case "$rc:$a" in 0:*"no isolated frames in 60"*"declared (--allow, this run only): 1.000 s"*) ok "check --allow: a declared flash is listed and passes" ;; *) bad "check --allow (rc $rc): $a" ;; esac
    a=$(vh check "$t/odd.mp4" --allow 0.9-1.1 2>&1); rc=$?
    case "$rc:$a" in 0:*"declared (--allow, this run only): 1.000 s"*) ok "check --allow takes a span a-b" ;; *) bad "check --allow span (rc $rc): $a" ;; esac
    # an odd frame every 15 frames (a bounce landing on its still point once a cycle) is periodic motion, not a glitch
    ffmpeg -nostdin -v error -f lavfi -i color=c=0x404040:s=320x180:r=30:d=3 -vf "drawbox=x=100:y=60:w=60:h=60:c=white:t=fill:enable='eq(mod(n\,15)\,7)'" -pix_fmt yuv420p "$t/periodic.mp4"
    a=$(vh check "$t/periodic.mp4" 2>&1); rc=$?
    case "$rc:$a" in 0:*"no isolated frames in 90"*"periodic: 6 small frames, one every 15 frames (0.50 s)"*) ok "check: evenly spaced odd frames are periodic motion, said and not failed" ;; *) bad "check on periodic odd frames (rc $rc): $a" ;; esac
    # motion: 2 s of a moving pattern, then a hard cut to a pale still picture for 4 s: a cut that flashes and a still stretch
    ffmpeg -nostdin -v error -f lavfi -i testsrc2=s=320x180:r=30:d=2 -f lavfi -i color=c=0xE0E0E0:s=320x180:r=30:d=4 \
      -filter_complex "[0:v]lutyuv=y=val*0.4,format=yuv420p[a];[1:v]format=yuv420p[b];[a][b]concat=n=2:v=1[v]" -map "[v]" -pix_fmt yuv420p "$t/still.mp4"
    a=$(vh check "$t/still.mp4" 2>&1); rc=$?
    case "$rc:$a" in 0:*"motion: "*"1 hard cut(s)"*"static: 1 stretch(es) of 3 s or more"*"2.00–6.00 s (frozen)"*"cuts: 1 hard cut(s) from dark to bright"*"2.00 s"*) ok "check --motion: a still stretch and a cut from dark to bright are warnings, the exit status untouched" ;;
      *) bad "check on a still stretch and a bright cut (rc $rc): $a" ;; esac
    # three still stretches, black, dark and grey, between moving ones: each is said by one detector. The black one is black,
    # not also frozen; the dark one (a still star field: 3 % of the pixels white, which blackdetect at full size does not call
    # black but the scan at 192x108 would) is frozen and still, and counts towards the still share like the grey one
    ffmpeg -nostdin -v error -f lavfi -i "color=c=black:s=1920x1080:r=30:d=3.2" -f lavfi -i "testsrc2=s=1920x1080:r=30:d=1" \
      -f lavfi -i "color=c=black:s=1920x1080:r=30:d=0.0334,geq=lum='if(lt(random(1),0.03),255,0)':cb=128:cr=128,loop=loop=95:size=1,setpts=N/30/TB" \
      -f lavfi -i "testsrc2=s=1920x1080:r=30:d=1" -f lavfi -i "color=c=0x808080:s=1920x1080:r=30:d=3.2" \
      -filter_complex "[0]format=yuv420p[a];[1]format=yuv420p[b];[2]format=yuv420p[c];[3]format=yuv420p[d];[4]format=yuv420p[e];[a][b][c][d][e]concat=n=5:v=1:a=0" \
      -c:v libx264 -preset ultrafast -crf 18 "$t/dark.mp4"
    da=$(vh check "$t/dark.mp4" 2>&1); vh check "$t/dark.mp4" --json >"$t/dark.json" 2>/dev/null; db=$(python3 "$ROOT/tools/ci/py/smoke_checks/dark_still.py" "$t/dark.json" </dev/null)
    if case "$db" in "0.0 | 4.3,8.4 | 4.2,8.4 | 5"[0-9]) true ;; *) false ;; esac && ! printf '%s' "$da" | grep -q "a frozen picture 0.00"
    then ok "check: a still black stretch is black only, a dark one that is not black is frozen and still, so the freeze lines and the still share agree"
    else bad "check on black, dark and grey still stretches (black | freeze | static | still %: $db): $(printf '%s' "$da" | grep -E 'black|frozen|still|static')"; fi
    # the opening: 4 s of a still picture before anything moves is a warning (a line and check.opening), the exit status
    # untouched; a film moving from its first frame says its events and is not warned
    ffmpeg -nostdin -v error -f lavfi -i "color=c=0x305070:s=320x180:r=30:d=4" -f lavfi -i "testsrc2=s=320x180:r=30:d=2" \
      -filter_complex "[0]format=yuv420p[a];[1]format=yuv420p[b];[a][b]concat=n=2:v=1:a=0" "$t/calm.mp4"
    ffmpeg -nostdin -v error -f lavfi -i "testsrc2=s=320x180:r=30:d=6" -pix_fmt yuv420p "$t/busy.mp4"
    oa=$(vh check "$t/calm.mp4" 2>&1); vh check "$t/calm.mp4" --json >"$t/calm.json" 2>/dev/null; ob=$(python3 "$ROOT/tools/ci/py/smoke_checks/opening_line.py" "$t/calm.json" </dev/null)
    oc=$(vh check "$t/busy.mp4" 2>&1); vh check "$t/busy.mp4" --json >"$t/busy.json" 2>/dev/null; od=$(python3 "$ROOT/tools/ci/py/smoke_checks/opening_line.py" "$t/busy.json" </dev/null)
    if [ "$ob|$od" = "0 0 True 1|0 1 False 0" ] && case "$oa" in *"opening: 0 picture events in the first 3 s, under 1"*"opening (1): "*"recipes list --intent hook"*) true ;; *) false ;; esac \
      && case "$oc" in *"opening: 1 picture event in the first 3 s"*) true ;; *) false ;; esac
    then ok "check: an opening where nothing happens for 3 s is a warning with a way out (a hook recipe); one moving from its first frame says its events and is not warned"
    else bad "check on a calm and a busy opening ($ob | $od): $(printf '%s' "$oa" | grep opening) | $(printf '%s' "$oc" | grep opening)"; fi
    # the ways out (tools/remedies.json) after the lines, for the kinds found: a still stretch → breath recipes, a bright cut → rising seams
    case "$a" in *"ways out (tools/remedies.json"*"static (1): "*"bin/vh recipes list --role breath"*"cut (1): "*"bin/vh recipes list --family seam --jump rise"*) ok "check names a way out for what it found (a breath recipe for a still stretch, a rising seam for a bright cut), from tools/remedies.json" ;;
      *) bad "check's ways out: $(printf '%s' "$a" | tail -c 600)" ;; esac
    b=$(vh check "$t/still.mp4" --json 2>/dev/null)
    python3 -c 'import json,sys; d=json.loads(sys.argv[1]); f=[x for x in d["findings"] if x["kind"]=="check.static"]; sys.exit(0 if f and f[0]["remedies"][0]["run"]=="bin/vh recipes list --role breath" else 1)' "$b" \
      && ok "check --json: each finding carries its remedies" || bad "check --json remedies: $(printf '%s' "$b" | tail -c 400)"
    # the ending: a fade still under way at the last frame is a warning with its way out; one that reaches black, and a film that simply stops, say nothing
    ffmpeg -nostdin -v error -f lavfi -i testsrc2=s=320x180:r=30:d=2 -vf "fade=t=out:st=1.4:d=0.8,format=yuv420p" "$t/short.mp4"
    ffmpeg -nostdin -v error -f lavfi -i testsrc2=s=320x180:r=30:d=2 -vf "fade=t=out:st=1.2:d=0.7,format=yuv420p" "$t/toblack.mp4"
    ffmpeg -nostdin -v error -f lavfi -i testsrc2=s=320x180:r=30:d=2 -pix_fmt yuv420p "$t/stops.mp4"
    a=$(vh check "$t/short.mp4" 2>&1); rc=$?
    b=$(vh check "$t/toblack.mp4" 2>&1); rc2=$?
    c=$(vh check "$t/stops.mp4" 2>&1); rc3=$?
    d=$(vh check "$t/short.mp4" --json 2>/dev/null)
    case "$rc:$rc2:$rc3:$a" in 0:0:0:*"ending: the picture is still fading when the film stops"*"fade (1): "*"bin/vh patch"*)
      if ! grep -q "ending:" <<<"$b$c" && python3 -c 'import json,sys; d=json.loads(sys.argv[1]); f=[x for x in d["findings"] if x["kind"]=="check.fade"]; sys.exit(0 if f and f[0]["severity"]=="warn" and f[0]["frame"]==59 else 1)' "$d"
      then ok "check --motion: a fade still under way at the last frame is a warning with a way out; one that reaches black, and a film that just stops, are not"
      else bad "check on the ending (a fade to black, or a film that stops, warned; or no finding in --json): $b $c $(printf '%s' "$d" | tail -c 300)"; fi ;;
      *) bad "check on a fade that stops short (exits $rc, $rc2, $rc3): $a" ;;
    esac
    # the publishing copy in PACKAGING.md: a Bilibili description of 2100 characters is over its 2000 (said, not a failure)
    { printf '%s\n' '# PACKAGING' '## 发布文案' '### B站' '标题：一个够短的标题' '标签：科普, 物理' '简介：'; python3 -c "print('字' * 2100)"; printf '%s\n' '### YouTube' 'Title: short'; } > "$t/sp/PACKAGING.md"
    a=$(vh check "$t/sp/out/ref.mp4" 2>&1); rc=$?
    case "$rc:$a" in 0:*"over a platform's limit"*"B站: ✓ 标题 title 7 characters"*"✗ 简介 description 2100 characters (limit 2000"*"YouTube: ✓ 标题 title 5 characters"*) ok "check measures the publishing copy against the platforms' limits and says what is over" ;;
      *) bad "check on the publishing copy (rc $rc): $(printf '%s' "$a" | tail -c 600)" ;; esac
    rm -f "$t/sp/PACKAGING.md"
    a=$(vh check "$t/odd.mp4" --allow 1s 2>&1); rc=$?
    [ $rc = 1 ] && ok "check --allow with a typo fails instead of skipping the scan" || bad "check --allow 1s exited $rc: $a"
    # confirmed.json: a designed flash confirmed in the project (why, evidence, the key the scan printed) passes while the
    # picture there is the same: a re-encode keeps it, another flash at that time lapses it, a moved flash leaves it unused
    mkdir -p "$t/cf/audio" && printf '%s\n' '# BRIEF' '- Effort: quick' > "$t/cf/BRIEF.md" && printf '%s\n' '# STORYBOARD' 'S01 a red flash' > "$t/cf/STORYBOARD.md"
    cp "$t/odd.mp4" "$t/cf/odd.mp4"
    ffmpeg -nostdin -v error -i "$t/odd.mp4" -c:v libx264 -crf 28 -pix_fmt yuv420p "$t/cf/odd-crf28.mp4"
    for a in "blue:blue:30" "late:red:45"; do IFS=: read -r f c n <<< "$a"
      ffmpeg -nostdin -v error -f lavfi -i testsrc=s=320x180:r=30:d=2 -vf "drawbox=c=$c:t=fill:enable='eq(n,$n)'" -pix_fmt yuv420p "$t/cf/odd-$f.mp4"; done
    fill() { python3 -c 'import json, sys; json.dump({"items": [dict(json.loads(l.split("confirm? ", 1)[1]), why="the red flash", evidence=sys.argv[1]) for l in sys.stdin if "confirm? {" in l]}, open(sys.argv[2], "w"))' "$@"; }
    a=$(vh check "$t/cf/odd.mp4" 2>&1); rc=$?
    case "$rc:$a" in 1:*"1 isolated frame(s) in 60: 1.000 s"*'confirm? {"tool": "check.iso", "at": "1.000", "key": "pic:'*) ok "check in a project offers a confirm? line for an isolated frame" ;; *) bad "check offers no confirm? line (rc $rc): $a" ;; esac
    printf '%s\n' "$a" | fill STORYBOARD.md#S01 "$t/cf/confirmed.json"
    a=$(vh check "$t/cf/odd.mp4" 2>&1); rc=$?; b=$(vh check "$t/cf/odd-crf28.mp4" 2>&1); rb=$?
    case "$rc:$a|$rb:$b" in 0:*"1 isolated frame(s) in 60: 1.000 s · all confirmed (confirmed.json)"*"confirmed (已确认, confirmed.json): isolated frame at 1 s · the red flash"*"|0:"*"all confirmed"*)
        ok "check: a confirmed flash keeps its raw line, says confirmed and passes; a CRF 28 copy keeps the confirmation" ;; *) bad "check with a confirmation ($rc/$rb): $a | $b" ;; esac
    a=$(vh check "$t/cf/odd-blue.mp4" 2>&1); rc=$?; b=$(vh check "$t/cf/odd-late.mp4" 2>&1); rb=$?
    case "$rc:$a|$rb:$b" in 1:*"LAPSED (已失效"*"isolated frame at 1 s: the picture there changed"*"|1:"*"1.500 s"*"unused (confirmed.json): isolated frame at 1 s"*'"at": "1.500"'*)
        ok "check: another flash at the confirmed time lapses it, a moved one leaves it unused and fails" ;; *) bad "check on a changed or moved flash ($rc/$rb): $a | $b" ;; esac
    printf '%s\n' "$a" | fill NOTES-missing.md "$t/cf/c2.json"; printf '%s\n' "$a" | fill STORYBOARD.md "$t/cf/c3.json"
    python3 "$ROOT/tools/ci/py/smoke_checks/check_evidence.py" "$t/cf" </dev/null
    echo outside > "$t/outside.md"; ln -s "$t/outside.md" "$t/cf/link.md"
    a=$(vh check "$t/cf/odd-blue.mp4" 2>&1); rc=$?
    case "$rc:$a" in 1:*"item 1"*"evidence: NOTES-missing.md is not in the project"*"item 2"*"no why"*"item 3"*"the motion lines are advice"*"item 4"*"evidence: audio/ is a folder, not a file"*"item 5"*"evidence: ../outside.md is outside the project"*"item 6"*"evidence: link.md is outside the project"*)
        ok "check refuses an entry without evidence on file, without why, for a motion warning, or with evidence that is a folder, outside the project or a link out of it" ;;
      *) bad "check took a bad entry (rc $rc): $a" ;; esac
    printf '{"items": [' > "$t/cf/confirmed.json"; a=$(vh check "$t/cf/odd.mp4" 2>&1); rc=$?
    case "$rc:$a" in 1:*"bad --allow or confirmed.json"*) ok "check fails on an unreadable confirmed.json instead of skipping the scan" ;; *) bad "check on a broken confirmed.json (rc $rc): $a" ;; esac
    rm -f "$t/cf/confirmed.json"
    a=$(vh check "$t/cf/odd.mp4" --allow 1.0 2>&1); rc=$?
    case "$rc:$a" in 0:*"declared (--allow, this run only): 1.000 s; to keep a declaration, confirm it in "*"/cf/confirmed.json"*) ok "check --allow says it is for this run only and where to confirm for good" ;; *) bad "check --allow in a project (rc $rc): $a" ;; esac
    # --json: the same checks as findings (kind, severity, time, frame, evidence, confirmed), on stdout and kept as
    # out/check/<name>.check.json; the exit status as without it; a confirmation from the record's own entry passes it
    a=$(vh check "$t/cf/odd.mp4" --json 2>/dev/null); rc=$?
    python3 "$ROOT/tools/ci/py/smoke_checks/check_json_iso.py" "$t/cf" "$a" </dev/null > "$t/cf/j1.txt" 2>&1; rc2=$?
    b=$(vh check "$t/cf/odd.mp4" --json 2>/dev/null); rc3=$?
    c=$(vh check "$t/sp/out/fps25.mp4" --json 2>/dev/null); rc4=$?
    d=$(vh check "$t/clean.mp4" --json 2>/dev/null); rc5=$?
    e=$(vh clean "$t/cf" 2>&1)
    if [ $rc = 1 ] && [ $rc2 = 0 ] && [ $rc3 = 0 ] && [ $rc4 = 1 ] && [ $rc5 = 0 ] && [ ! -e "$t/check" ] && python3 "$ROOT/tools/ci/py/smoke_checks/check_json_record.py" "$b" "$c" "$d" </dev/null
    then case "$e" in *"stays in out/check (bin/vh check's records): "*"out/check/odd.check.json"*) ok "check --json: findings with kind, severity, time, frame, evidence and confirmation, the same exit status, kept as out/check/<name>.check.json (clean keeps it); none kept outside a project" ;;
        *) bad "clean does not keep check records: $(printf '%s' "$e" | tail -c 300)" ;; esac
    else bad "check --json (rc $rc/$rc2/$rc3/$rc4/$rc5): $(tail -c 300 "$t/cf/j1.txt") | $(printf '%s' "$b$c" | head -c 600)"; fi
    rm -f "$t/cf/confirmed.json"
    # the record keeps the film as it was when the checks began (bin/vh check notes its size and mtime_ns first): a film touched
    # while they run (here, once that note is in the scratch folder, which a private TMPDIR holds alone) is not the one checked, and
    # status says so at once, where the end of the checks would have seen the new film; checkrec.py reads the note, and without it
    # takes the film as it is
    mkdir -p "$t/ck/out" "$t/ck-tmp" && printf -- '- Effort: quick\n' > "$t/ck/BRIEF.md" && cp "$t/clean.mp4" "$t/ck/out/film.mp4"
    TMPDIR="$t/ck-tmp" vh check "$t/ck/out/film.mp4" >/dev/null 2>&1 & pid=$!
    n=0; while [ -z "$(cat "$t"/ck-tmp/vh-check.*/film.txt 2>/dev/null)" ] && [ $n -lt 300 ]; do sleep 0.02; n=$((n + 1)); done
    touch "$t/ck/out/film.mp4"; wait $pid
    a=$(vh status "$t/ck" --json | python3 -c 'import json, sys; c = json.load(sys.stdin)["check"]; print(c["verdict"], c["stale"])')
    mkdir -p "$t/ckd"; printf '12 34\n' > "$t/ckd/film.txt"
    b=$(python3 tools/checkrec.py "$t/ck/out/film.mp4" --dir "$t/ckd" --exit 0 --print | python3 -c 'import json, sys; r = json.load(sys.stdin); print(r["size"], r["mtime_ns"])')
    rm "$t/ckd/film.txt"
    c=$(python3 tools/checkrec.py "$t/ck/out/film.mp4" --dir "$t/ckd" --exit 0 --print | python3 -c 'import json, os, sys; r = json.load(sys.stdin); s = os.stat(sys.argv[1]); print(r["size"] == s.st_size and r["mtime_ns"] == s.st_mtime_ns)' "$t/ck/out/film.mp4")
    [ "$a" = "pass True" ] && [ "$b" = "12 34" ] && [ "$c" = True ] \
      && ok "check: the record keeps the film as it was when the checks began (a film touched meanwhile is stale at once); read from the note, else from the film" \
      || bad "check's record of the film's size and mtime_ns: status said '$a', note read as '$b', no note '$c'"
    # no scratch folder (mktemp -d fails): the same checks, lines and exit, one warning, no record (so no ways out, which
    # come from the record's findings); and freezedetect's
    # duration line (before its end line) goes to its own span, not to the span before
    a=$(vh check "$t/cf/odd.mp4" 2>/dev/null); rc=$?; rm -f "$t/cf/out/check/odd.check.json"
    b=$(TMPDIR="$t/no-such-folder" vh check "$t/cf/odd.mp4" 2>"$t/cf/notmp.err"); rc2=$?
    c=$(TMPDIR="$t/no-such-folder" vh check "$t/cf/odd.mp4" --json 2>/dev/null); rc3=$?
    d=$(python3 "$ROOT/tools/ci/py/smoke_checks/freeze_durations.py" </dev/null)
    if [ $rc = 1 ] && [ $rc2 = 1 ] && [ "$(printf '%s\n' "$a" | sed '/^→ ways out/,$d')" = "$b" ] && [ "$(grep -c 'no scratch folder' "$t/cf/notmp.err")" = 1 ] && [ ! -e "$t/cf/out/check/odd.check.json" ] \
      && [ $rc3 = 1 ] && case "$c" in *'"verdict": "fail", "error": "no scratch folder'*) true ;; *) false ;; esac && [ "$d" = "[4.0, 3.5]" ]
    then ok "check with no scratch folder: the same lines and exit status, one warning, no record; each frozen span keeps its own duration"
    else bad "check without mktemp (rc $rc/$rc2/$rc3): $(tail -c 300 "$t/cf/notmp.err") | $c | freeze durations $d"; fi
    if command -v uv >/dev/null; then   # qa scan: a sparse passage (a dropout), a burst of clicks; the stems' own dip; confirmed.json
      qs() { uv run -q --no-project --with numpy --with scipy python "$ROOT/tools/audio/qa.py" scan "$@"; }
      gen() { ffmpeg -nostdin -v error -f lavfi -i "aevalsrc='0.5*sin(2*PI*220*t)*(1-$1*min(1,max(0,min((t-3)/0.02,(5-t)/0.02))))$2':s=48000:d=10" -ac 2 -c:a pcm_s16le "$3"; }
      k3='+0.4*(eq(n,288000)+eq(n,302400)+eq(n,316800))'
      gen 0.9 "$k3" "$t/cf/audio/mix.wav"; gen 0.97 "$k3" "$t/cf/audio/deeper.wav"; gen 0.9 "${k3%)}+eq(n,309600))" "$t/cf/audio/clicks4.wav"
      ffmpeg -nostdin -v error -i "$t/cf/audio/mix.wav" -af volume=-3dB -c:a aac -b:a 128k "$t/cf/audio/mix.m4a"
      mkdir -p "$t/cf/st1" "$t/cf/st2"; cp "$t/cf/audio/mix.wav" "$t/cf/st1/music.wav"; gen 0 '' "$t/cf/st2/music.wav"
      a=$(qs "$t/cf/audio/mix.wav" --stems "$t/cf/st1" 2>&1); rc=$?; b=$(qs "$t/cf/audio/mix.wav" --stems "$t/cf/st2" 2>&1); rb=$?
      case "$rc:$a|$rb:$b" in 0:*"dropouts (0.1 s RMS < section median − 12 dB): 0 (1 more that the music stem has too: the score's own dynamics)"*"|1:"*"dropouts (0.1 s RMS < section median − 12 dB): 1"*)
          ok "qa scan: a dropout the music stem has too is the score's own; one the music does not have still fails" ;; *) bad "qa dropouts against the music stem ($rc/$rb): $a | $b" ;; esac
      # the music's own dip excuses only the windows it covers: a 3 s dropout over a 0.3 s dip of the stem stays one from 3.35 s;
      # the same for pumping, frame by frame (a 0.25 s dip of the mix over a 60 ms dip of the stem)
      ff() { ffmpeg -nostdin -v error -f lavfi -i "aevalsrc='0.5*sin(2*PI*220*t)*(1-$1)':s=48000:d=10" -ac 2 -c:a pcm_s16le "$2"; }
      mkdir -p "$t/cf/st3" "$t/cf/st4"; ff '0.95*between(t,3,6)' "$t/cf/audio/drop.wav"; ff '0.95*between(t,3,3.3)' "$t/cf/st3/music.wav"
      ff '0.684*between(t,3,3.25)' "$t/cf/audio/pump.wav"; ff '0.684*between(t,3,3.06)' "$t/cf/st4/music.wav"
      a=$(qs "$t/cf/audio/drop.wav" --stems "$t/cf/st3" 2>&1); rc=$?; b=$(qs "$t/cf/audio/pump.wav" --stems "$t/cf/st4" 2>&1); rb=$?
      case "$rc:$a|$rb:$b" in 1:*"dropouts (0.1 s RMS < section median − 12 dB): 1 (1 more that the music stem has too"*"3.35-   5.95 s"*"|1:"*"pumping (dip > 4 dB for ≥ 60 ms, not at a transient music hit): 1"*"3.06-   3.23 s  depth 10.0 dB"*)
          ok "qa scan: a short dip of the music stem excuses only the windows it covers, for dropouts and pumping" ;; *) bad "qa: a short stem dip excused a longer one ($rc/$rb): $a | $b" ;; esac
      # a voice alone: a narration the way bin/vh tts makes one (line files of a stand-in voice, a comma pause inside each
      # line, digital zero between them, joined at the timeline's times), mixed by bin/vh mix from another folder with a
      # relative voice=. Its own pauses are not dropouts; a 300 ms hole punched into the voiceover afterwards (30 ms fades
      # to zero, or a hard-edged −30 dB drop) is a change since tts made it and fails there; a mix overwritten after its
      # record (a bed that drops out over a pause) is judged as any mix, and so are a record with edit=, stems with SFX, and a
      # voice with no timeline; the voice's "silent" is 40 dB under its own level, so a quiet file is judged alike
      voice_film() { uv run -q --no-project --with numpy python "$ROOT/tools/ci/py/smoke_checks/voice_film.py" "$@" </dev/null
      }
      mxr() { ( cd "$1" && shift && python3 "$ROOT/tools/audio/mix.py" "$@" >/dev/null 2>&1 ); }   # from the film's folder, voice= relative
      for k in clean fade hard quiet; do voice_film "$t/cf/v-$k" "$k" > "$t/cf/v-$k.at"; done
      for k in clean fade hard; do mxr "$t/cf/v-$k" mix.wav voice=../v-$k/audio/voiceover.zh.wav; done
      a=$(qs "$t/cf/v-clean/mix.wav" 2>&1); rc=$?; b=$(qs "$t/cf/v-fade/mix.wav" 2>&1); rb=$?; c=$(qs "$t/cf/v-hard/mix.wav" 2>&1); rcc=$?
      hole=$(cat "$t/cf/v-fade.at")
      if [ $rc = 0 ] && case "$a" in *"the mix is a voice alone (voiceover.zh.wav, from the mix record), as bin/vh tts joined it from its lines (timeline.zh.json)"*"dropouts (0.1 s RMS < section median − 12 dB): 0 ("[1-9]*" more where the voice itself pauses"*"✓ audio QA passed"*) true ;; *) false ;; esac \
        && [ $rb = 1 ] && case "$b" in *"changed since at ${hole%??}"*"judged there as any mix"*"dropouts (0.1 s RMS < section median − 12 dB): "[1-9]*) true ;; *) false ;; esac \
        && [ $rcc = 1 ] && case "$c" in *"changed since at ${hole%??}"*"judged there as any mix"*"dropouts (0.1 s RMS < section median − 12 dB): "[1-9]*) true ;; *) false ;; esac
      then ok "qa scan, a voice alone as bin/vh tts joined it: its own pauses are not dropouts; a hole punched into it afterwards (faded to zero, or a hard −30 dB) fails there"
      else bad "qa scan on a voice alone ($rc/$rb/$rcc, hole at $hole): $(printf '%s' "$a" | grep -E 'voice alone|^\[2\]|^✓|^✗') | $(printf '%s' "$b" | grep -E 'voice alone|^\[2\]|^✗') | $(printf '%s' "$c" | grep -E 'voice alone|^\[2\]|^✗')"; fi
      # the mix overwritten after its record by one whose bed drops out over the voice's pauses: not taken as a voice alone
      cp -R "$t/cf/v-clean" "$t/cf/v-stale"; mxr "$t/cf/v-stale" mix.wav voice=audio/voiceover.zh.wav
      ffmpeg -nostdin -v error -y -i "$t/cf/v-stale/mix.wav" -f lavfi -i "aevalsrc='0.05*sin(2*PI*330*t)*(1-between(t,2.0,6.5))':s=48000:d=12" \
        -filter_complex "[0:a][1:a]amix=inputs=2:duration=first:normalize=0" -c:a pcm_s16le "$t/cf/v-stale/over.wav" && mv "$t/cf/v-stale/over.wav" "$t/cf/v-stale/mix.wav"
      # edit= in a record that vouches for its mix: the footage's sounds are on the SFX bus, not a voice alone
      cp -R "$t/cf/v-clean" "$t/cf/v-edit"
      # shellcheck disable=SC2097,SC2098   # ROOT= hands the same value to the Python, which reads it from its environment
      ROOT="$ROOT" python3 "$ROOT/tools/ci/py/smoke_checks/mix_record_edit.py" "$t/cf/v-edit" </dev/null
      # stems: a profile mix of the voice alone, then the same with an SFX stem that is not silent
      ( cd "$t/cf/v-clean" && uv run -q --no-project --with numpy --with scipy python "$ROOT/tools/audio/mix.py" pmix.wav voice=audio/voiceover.zh.wav profile=explainer stems=st >/dev/null 2>&1 )
      cp -R "$t/cf/v-clean/st" "$t/cf/v-clean/st-mus"; ffmpeg -nostdin -v error -y -f lavfi -i "aevalsrc='0.1*sin(2*PI*330*t)':s=48000:d=12" -ac 2 -c:a pcm_s16le "$t/cf/v-clean/st-mus/music.wav"
      # no timeline: the same voice under another name
      mkdir -p "$t/cf/v-notl"; cp "$t/cf/v-clean/audio/voiceover.zh.wav" "$t/cf/v-notl/v.wav"; mxr "$t/cf/v-notl" mix.wav voice=v.wav
      a=$(qs "$t/cf/v-stale/mix.wav" 2>&1); rc=$?; b=$(qs "$t/cf/v-edit/mix.wav" 2>&1); rb=$?
      c=$(qs "$t/cf/v-clean/pmix.wav" --stems "$t/cf/v-clean/st" 2>&1); rcc=$?; d=$(qs "$t/cf/v-clean/pmix.wav" --stems "$t/cf/v-clean/st-mus" 2>&1); rd=$?
      e=$(qs "$t/cf/v-notl/mix.wav" 2>&1); re_=$?
      if [ $rc = 1 ] && case "$a" in *"a mix record is here, but it does not match this mix"*) true ;; *) false ;; esac \
        && [ $rb = 1 ] && case "$b" in *"the mix record has an edit list"*"judged as any mix"*) true ;; *) false ;; esac \
        && [ $rcc = 0 ] && case "$c" in *"the mix is a voice alone (voiceover.zh.wav, from the mix record and the stems)"*) true ;; *) false ;; esac \
        && [ $rd = 1 ] && case "$d" in *"the stems have music"*"judged as any mix"*) true ;; *) false ;; esac \
        && [ $re_ = 1 ] && case "$e" in *"the voice has no timeline here"*"judged as any mix"*) true ;; *) false ;; esac
      then ok "qa scan: a mix changed after its record, a record with edit=, stems with music and a voice with no timeline are judged as any mix, each saying why; a profile mix of the voice alone with its stems is a voice alone"
      else bad "qa scan, what counts as a voice alone ($rc/$rb/$rcc/$rd/$re_): $(printf '%s' "$a" | grep -E 'record|^✓|^✗') | $(printf '%s' "$b" | grep -E 'voice alone|^✓|^✗') | $(printf '%s' "$c" | grep -E 'voice alone|^✓|^✗') | $(printf '%s' "$d" | grep -E 'voice alone|^✓|^✗') | $(printf '%s' "$e" | grep -E 'timeline|^✓|^✗')"; fi
      # what bin/vh tts joined, every sample of it: speech put into a gap after the fact, and a take changed and joined again
      # (--resume), fail there; a voice with an effect bus and no music: its own pauses count where the effect is silent;
      # a paced voice, and a mix copied without its record, are judged as any mix with the line that says why
      for k in gap take paced fx fxgap; do voice_film "$t/cf/v-$k" "$k" > "$t/cf/v-$k.at"; done
      for k in gap take paced; do mxr "$t/cf/v-$k" mix.wav voice=audio/voiceover.zh.wav; done
      mxr "$t/cf/v-fx" mix.wav voice=audio/voiceover.zh.wav sfx=audio/fx.wav; mxr "$t/cf/v-fxgap" mix.wav voice=audio/voiceover.zh.wav sfx=audio/fx.wav
      mkdir -p "$t/cf/v-copy"; cp "$t/cf/v-clean/mix.wav" "$t/cf/v-copy/mix.wav"
      a=$(qs "$t/cf/v-gap/mix.wav" 2>&1); rc=$?; b=$(qs "$t/cf/v-take/mix.wav" 2>&1); rb=$?; c=$(qs "$t/cf/v-paced/mix.wav" 2>&1); rcc=$?
      d=$(qs "$t/cf/v-fx/mix.wav" 2>&1); rd=$?; e=$(qs "$t/cf/v-copy/mix.wav" 2>&1); re_=$?; f=$(qs "$t/cf/v-fxgap/mix.wav" 2>&1); rf=$?
      gp=$(cat "$t/cf/v-gap.at")
      if [ $rc = 1 ] && case "$a" in *"changed since at ${gp%?}"*"judged there as any mix"*"dropouts (0.1 s RMS < section median − 12 dB): "[1-9]*) true ;; *) false ;; esac \
        && [ $rb = 1 ] && case "$b" in *"changed since at "*"judged there as any mix"*"dropouts (0.1 s RMS < section median − 12 dB): "[1-9]*) true ;; *) false ;; esac \
        && [ $rcc = 1 ] && case "$c" in *"re-timed by bin/vh pace"*"judged as any mix"*) true ;; *) false ;; esac \
        && [ $rd = 0 ] && case "$d" in *"the mix is a voice with sound effects and no music"*"an effect sounds over"*"✓ audio QA passed"*) true ;; *) false ;; esac \
        && [ $re_ = 1 ] && case "$e" in *"no mix record beside it"*"judged as any mix"*) true ;; *) false ;; esac \
        && [ $rf = 1 ] && case "$f" in *"an effect sounds over"*"dropouts (0.1 s RMS < section median − 12 dB): "[1-9]*) true ;; *) false ;; esac
      then ok "qa scan: every sample of what bin/vh tts joined (speech put into a gap, a take changed and joined again fail there); a voice with an effect bus passes where the effect is silent, and an effect that drops out over a pause fails; a paced voice and a copied mix judged as any mix, saying why"
      else bad "qa scan, the joined voice ($rc/$rb/$rcc/$rd/$re_): $(printf '%s' "$a" | grep -E 'voice|^✓|^✗') | $(printf '%s' "$b" | grep -E 'voice|^✓|^✗') | $(printf '%s' "$c" | grep -E 'pace|^✓|^✗') | $(printf '%s' "$d" | grep -E 'voice|^✓|^✗') | $(printf '%s' "$e" | grep -E 'record|^✓|^✗') | $(printf '%s' "$f" | grep -E 'effect|^\[2\]|^✓|^✗')"; fi
      # tts --resume: a take kept from the run before that is not as tts made it is said, and recorded without its hash
      # shellcheck disable=SC2097,SC2098   # ROOT= hands the same value to the Python, which reads it from its environment
      a=$(cd "$t/cf/v-clean" && ROOT="$ROOT" python3 "$ROOT/tools/ci/py/smoke_checks/tts_resume_hash.py" </dev/null 2>&1)
      case "$a" in *"02.wav: kept from the run before (--resume), but not as tts made it (changed since)"*"True True None") ok "tts: the takes' sha256 recorded as made; one kept by --resume and changed since is said and recorded without it" ;;
        *) bad "tts's record of what it joined: $a" ;; esac
      # a quiet voice file (about −67 dBFS) heard alone: a cut the mix has and the voice does not still counts (its "silent"
      # is 40 dB under its own level, not under −60 dBFS, which all of it is)
      # shellcheck disable=SC2097,SC2098   # ROOT= hands the same value to the Python, which reads it from its environment
      a=$(cd "$t/cf/v-quiet" && ROOT="$ROOT" uv run -q --no-project --with numpy --with scipy python "$ROOT/tools/ci/py/smoke_checks/qa_quiet_voice.py" </dev/null 2>&1)
      case "$a" in *"dropouts (0.1 s RMS < section median − 12 dB): "[1-9]*) ok "qa scan, a quiet voice file alone: a cut the mix has and the voice does not still fails (silent is 40 dB under its own level)" ;;
        *) bad "qa scan, a quiet voice alone: $a" ;; esac
      # room tone: under a voice with no music, so the pauses between its lines (digital zero) are not digital silence and qa
      # passes (above); room=off gives the digital silence back; the bed's ends ramp to −66 dBFS, not to zero, so no
      # digital silence anywhere in the file; a mix with music is the same bytes with room= or room=off and says it is not
      # used; the same voice mixed twice is the same bytes; room= takes −66…−58 and nothing outside
      mkdir -p "$t/cf/rt"; v="$t/cf/v-clean/audio/voiceover.zh.wav"
      ffmpeg -nostdin -v error -f lavfi -i "aevalsrc='0.2*sin(2*PI*330*t)':s=48000:d=12" -ac 2 -c:a pcm_s16le "$t/cf/rt/m.wav"
      mx() { python3 "$ROOT/tools/audio/mix.py" "$@" >/dev/null 2>&1; }
      mx "$t/cf/rt/a.wav" voice="$v"; mx "$t/cf/rt/a2.wav" voice="$v"; mx "$t/cf/rt/off.wav" voice="$v" room=off
      mx "$t/cf/rt/vm.wav" voice="$v" music="$t/cf/rt/m.wav" room=-60; mx "$t/cf/rt/vm-off.wav" voice="$v" music="$t/cf/rt/m.wav" room=off
      b=$(qs "$t/cf/rt/off.wav" 2>&1); rb=$?
      said=$(python3 "$ROOT/tools/audio/mix.py" "$t/cf/rt/a3.wav" voice="$v" 2>&1 | tail -1)
      saidm=$(python3 "$ROOT/tools/audio/mix.py" "$t/cf/rt/vm2.wav" voice="$v" music="$t/cf/rt/m.wav" room=-62 2>&1)
      rng=""; for r in -66 -58 -66.5 -57.9 -80 loud; do python3 "$ROOT/tools/audio/mix.py" "$t/cf/rt/r.wav" voice="$v" room=$r >/dev/null 2>"$t/cf/rt/r.err"; rng="$rng $r:$?"; done
      why=$(cat "$t/cf/rt/r.err"; python3 "$ROOT/tools/audio/mix.py" "$t/cf/rt/r.wav" voice="$v" room=-80 2>&1)
      mkdir -p "$t/cf/rt/nouv"; printf '#!/bin/sh\necho "error: Failed to download numpy" >&2; exit 1\n' > "$t/cf/rt/nouv/uv"; chmod +x "$t/cf/rt/nouv/uv"
      off=$(PATH="$t/cf/rt/nouv:$PATH" python3 -S "$ROOT/tools/audio/mix.py" "$t/cf/rt/o.wav" voice="$v" 2>&1); roff=$?
      rec=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["room"]["rms_dbfs"], json.load(open(sys.argv[2])).get("room"))' "$t/cf/rt/a.wav.mix.json" "$t/cf/rt/vm.wav.mix.json")
      dead=$(uv run -q --no-project --with numpy python "$ROOT/tools/ci/py/smoke_checks/silences_count.py" "$t/cf/rt/a.wav" </dev/null)
      if [ $rb = 1 ] && case "$b" in *"digital silence (< −60 dBFS, ≥ 20 ms): "[1-9]*) true ;; *) false ;; esac && [ "$dead" = 0 ] \
        && cmp -s "$t/cf/rt/a.wav" "$t/cf/rt/a2.wav" && cmp -s "$t/cf/rt/vm.wav" "$t/cf/rt/vm-off.wav" && ! cmp -s "$t/cf/rt/a.wav" "$t/cf/rt/off.wav" \
        && [ "$rec" = "-60.0 None" ] && case "$said" in *"room tone under the voice at -60 dBFS RMS"*"room=off leaves it out"*) true ;; *) false ;; esac \
        && case "$saidm" in *"room=-62: not used: the music is the bed under the voice's pauses"*) true ;; *) false ;; esac \
        && [ $roff = 1 ] && case "$off" in *"uv could not get them"*"room=off mixes without it"*) true ;; *) false ;; esac \
        && [ "$rng" = " -66:0 -58:0 -66.5:1 -57.9:1 -80:1 loud:1" ] && case "$why" in *"room=loud: on (the default, -60 dBFS RMS), off, or a level from -66 to -58 dBFS RMS"*"room=-80: a level from -66 dBFS RMS"*"to -58"*) true ;; *) false ;; esac
      then ok "mix: room tone under a voice with no music (-60 dBFS RMS, said, in the record), no digital silence left anywhere in the film, its ends included; room=off gives it back; with music the same bytes, and room= says it is not used; the same bytes twice; room= only -66…-58"
      else bad "mix's room tone (qa off $rb, digital silence runs $dead, record $rec, range$rng, offline $roff): $(printf '%s' "$b" | grep -E '^\[1\]') | $said | $saidm | $why | $off"; fi
      a=$(qs "$t/cf/audio/mix.wav" 2>&1); rc=$?
      case "$rc:$a" in 1:*'confirm? {"tool": "qa.dropout", "at": "3.100-4.900"'*'confirm? {"tool": "qa.click", "at": "5.950-6.650", "n": 3'*) ok "qa scan in a project offers confirm? lines for a dropout and a click burst" ;; *) bad "qa scan offers (rc $rc): $a" ;; esac
      printf '%s\n' "$a" | fill STORYBOARD.md#S01 "$t/cf/confirmed.json"
      python3 "$ROOT/tools/ci/py/smoke_checks/qa_confirmed.py" "$t/cf/confirmed.json" </dev/null
      a=$(qs "$t/cf/audio/mix.wav" 2>&1); rc=$?; b=$(qs "$t/cf/audio/mix.m4a" 2>&1); rb=$?
      case "$rc:$a|$rb:$b" in 0:*"4.90 s  0s: -32.0 dBFS vs median -12.0  confirmed (已确认)"*"3 in confirmed spans"*"not taken (confirmed.json, item 3"*"digital silence is a floor"*"✓ audio QA passed · 4 confirmed"*"|0:"*"confirmed (已确认, confirmed.json): dropout at 3.1-4.9 s"*"✓ audio QA passed"*)
          ok "qa scan: a confirmed dropout and click burst pass and keep their lines; an AAC copy 3 dB down keeps them; silence is not taken" ;; *) bad "qa scan with confirmations ($rc/$rb): $a | $b" ;; esac
      a=$(qs "$t/cf/audio/deeper.wav" 2>&1); rc=$?; b=$(qs "$t/cf/audio/clicks4.wav" 2>&1); rb=$?
      case "$rc:$a|$rb:$b" in 1:*"LAPSED (已失效, confirmed.json"*"dropout at 3.1-4.9 s: the sound there changed"*"|0:"*"LAPSED (已失效, confirmed.json"*"click span at 5.95-6.65 s: 4 there now, 3 when confirmed"*)
          ok "qa scan: a deeper dip lapses its confirmation and fails; a fourth click lapses the span (a warning)" ;; *) bad "qa scan on changed sound ($rc/$rb): $a | $b" ;; esac
      rm -f "$t/cf/confirmed.json"
      # the score (a beat map's note map): a click on a note's onset is its attack, a rest of the whole score is not a dropout;
      # with a part left out of the map, or none, the dropout counts; every open finding carries its evidence; silence stays
      mkdir -p "$t/qs/st"; gen 0.9 "$k3" "$t/qs/mix.wav"; gen 0 '' "$t/qs/st/music.wav"
      ffmpeg -nostdin -v error -f lavfi -i "aevalsrc='0.5*sin(2*PI*220*t)*(1-between(t,7,7.1))':s=48000:d=10" -ac 2 -c:a pcm_s16le "$t/qs/sil.wav"
      python3 "$ROOT/tools/ci/py/smoke_checks/qa_note_map.py" "$t/qs" </dev/null
      a=$(qs "$t/qs/mix.wav" "$t/qs/score.json" 2>&1); rc=$?; b=$(qs "$t/qs/mix.wav" 2>&1); rb=$?
      case "$rc:$a" in 0:*"dropouts (0.1 s RMS < section median − 12 dB): 0 (1 more where the score itself is quiet"*"3.10-   4.90 s  a: -32.0 dBFS vs median -12.0 · the score rests here (no note held after 3.00 s; next 5.00 s guqin#0)"*"0 sharp discontinuities outside ±40 ms of designed onsets (0 more at designed onsets, 3 where the score starts a note"*"6.000 s"*"6.00 s guqin#0"*"✓ audio QA passed")
          case "$rb:$b" in *"the score"*) bad "qa scan without a score mentions one: $b" ;;
            1:*"dropouts (0.1 s RMS < section median − 12 dB): 1"*"3.10-   4.90 s"*"3 sharp discontinuities outside ±40 ms of designed onsets (0 more at designed onsets)."*)
              ok "qa scan with a note map: onset clicks are the notes' attacks, a scored rest is not a dropout; without a score both count as before" ;;
            *) bad "qa scan without a score changed (rc $rb): $b" ;; esac ;;
        *) bad "qa scan with a note map (rc $rc): $a" ;; esac
      a=$(qs "$t/qs/mix.wav" "$t/qs/partial.json" --stems "$t/qs/st" --clips "$t/qs/clips" 2>&1); rc=$?
      case "$rc:$a" in 1:*"dropouts (0.1 s RMS < section median − 12 dB): 1"*"8.0 dB under the threshold (-24.0 dBFS: the section median − 12 dB) · bar 1:4.10 · the score rests here"*"parts not in the note map: pad#0"*"stems, the span vs the 0.5 s before: music +0.0 dB"*"3 where the score starts a note"*"clips: 1 excerpt(s)"*)
          if [ -s "$t/qs/clips/0003.100s-dropout.wav" ]; then ok "qa scan: a rest of a partial note map still counts, with its evidence (threshold, bar, score, stems) and a clip named by time"
          else bad "qa scan --clips wrote no 0003.100s-dropout.wav: $(ls "$t/qs/clips" 2>&1)"; fi ;;
        *) bad "qa scan with a partial note map, stems and clips (rc $rc): $a" ;; esac
      a=$(qs "$t/qs/sil.wav" "$t/qs/score.json" 2>&1); rc=$?; b=$(qs "$t/qs/st/music.wav" "$t/qs/rhythm.json" 2>&1); rb=$?
      case "$rc:$a|$rb:$b" in 1:*"digital silence (< −60 dBFS, ≥ 20 ms): 1 inside the span"*"the score rests here (no note held after 6.90 s; next 7.20 s guqin#0) · a failure whatever the score does"*"|0:"*"advice  the score's rhythm (the note map's parts together) is the same 20 bars in a row: bars 1–20"*"✓ audio QA passed (advice above)"*)
          ok "qa scan: digital silence fails where the score rests; 20 identical bars of the note map are advice, not a failure" ;; *) bad "qa scan on silence in a rest, or a repeated rhythm ($rc/$rb): $a | $b" ;; esac
      printf '%s\n' '{"bpm": 120, "sections": [{"name": "a", "bars": 1, "chords": ["i"]}], "parts": [{"inst": "guqin", "note_map": true, "pattern": [[0, 1, "s0"]]},' \
        '{"inst": "piano", "pattern": [[0, 4, "c0"]]}, {"inst": "wind", "gain_db": -20, "quiet": true}]}' > "$t/qs/np.json"
      uv run -q --no-project --with numpy --with scipy python "$ROOT/tools/audio/music.py" "$t/qs/np.json" "$t/qs/np.wav" >/dev/null 2>&1
      a=$(python3 -c 'import json, sys; b = json.load(open(sys.argv[1])); print(b.get("unmapped"), len(b.get("notes", [])))' "$t/qs/np.beats.json" 2>&1)
      case "$a" in "['piano#0'] 1") ok "music: the note map says which parts it leaves out (unmapped; a texture plays no notes)" ;; *) bad "music: unmapped in the beat map: $a" ;; esac
      # SFX density: hero hits under 0.5 s apart or over 4 in 3 s are a warning with their times (a layered hit within 0.1 s
      # is one; clicks are details, not counted); the same list under looser numbers, and a sparse one, say nothing
      printf '%s' '[{"t": 1.0, "sfx": "impact"}, {"t": 1.3, "sfx": "boom"}, {"t": 1.35, "sfx": "impact"}, {"t": 2.0, "sfx": "impact"},' \
        '{"t": 2.6, "sfx": "boom"}, {"t": 3.2, "sfx": "impact"}, {"t": 4.0, "sfx": "click"}, {"t": 4.1, "sfx": "click"}, {"t": 4.2, "sfx": "click"}]' > "$t/qs/crowd.json"
      ffmpeg -nostdin -v error -y -f lavfi -i "sine=f=220:r=48000:d=6" -ac 2 "$t/qs/tone.wav"
      printf '%s' '[{"t": 1.0, "sfx": "impact"}, {"t": 2.5, "sfx": "boom"}, {"t": 4.0, "sfx": "click"}, {"t": 4.1, "sfx": "click"}, {"t": 4.2, "sfx": "click"}]' > "$t/qs/sparse.json"
      a=$(qs "$t/qs/tone.wav" --events "$t/qs/crowd.json" 2>&1); rc=$?
      b=$(qs "$t/qs/tone.wav" --events "$t/qs/crowd.json" --sfx-gap 0.2 --sfx-per 6 2>&1); rb=$?
      c=$(qs "$t/qs/tone.wav" --events "$t/qs/sparse.json" 2>&1); rc2=$?
      if [ "$rc:$rb:$rc2" = 0:0:0 ] && case "$a" in *"SFX density — WARNING, not a failure: the hero sounds crowd each other (2 finding(s)"*"1 pair(s) under 0.5 s apart: 1.00/1.30 s"*"5 in 3 s from 1.00 s (to 3.20 s), over 4"*"(2 crowded SFX above)"*) true ;; *) false ;; esac \
        && case "$b|$c" in *"SFX density: the hero sounds stand 0.2 s apart or more, 6 at most in 3 s (5 hit(s))"*"|"*"SFX density: the hero sounds stand 0.5 s apart or more, 4 at most in 3 s (2 hit(s))"*) true ;; *) false ;; esac
      then ok "qa: hero sounds crowding each other (under --sfx-gap apart, over --sfx-per in --sfx-window) are a warning with their times, not a failure; looser numbers or a sparse list say nothing"
      else bad "qa SFX density ($rc/$rb/$rc2): $(printf '%s' "$a" | grep -A2 density) | $(printf '%s' "$b$c" | grep density)"; fi
      # what qa and beats are given by mistake (a missing beat map, as --beats too, a missing mix, a list where the beat
      # map goes, a file that is not audio, a missing track, no track): one line that names it and exit 2, no traceback; the
      # event list where the beat map goes, beside --beats, gets the command with - in its place
      printf '[1]' > "$t/qs/list.json"; printf '{}' > "$t/qs/x.wav"; printf '[]' > "$t/qs/ev.json"; printf '{}' > "$t/qs/b.json"; a=""
      for c in "qa.py|nope.json (the beat map)|$t/qs/mix.wav|--beats|$t/qs/nope.json" "qa.py|nope.json (the beat map)|$t/qs/mix.wav|$t/qs/nope.json" \
               "qa.py|nope.wav (the mix)|$t/qs/nope.wav" "qa.py|list.json is not a beat map|$t/qs/mix.wav|$t/qs/list.json" \
               "qa.py|x.wav: no audio ffmpeg can read|$t/qs/x.wav" "beats.py|beats: no such file: $t/qs/nope.wav|$t/qs/nope.wav" "beats.py|beats: which track?|--no-drums" \
               "qa.py|write - in its place: qa $t/qs/mix.wav - $t/qs/ev.json --beats $t/qs/b.json|$t/qs/mix.wav|$t/qs/ev.json|--beats|$t/qs/b.json" \
               "qa.py|--out $t/qs/none/r.txt: no folder $t/qs/none to write it in|$t/qs/mix.wav|--out|$t/qs/none/r.txt" \
               "qa.py|--json $t/qs/none/r.json: no folder $t/qs/none to write it in|mix|$t/qs|--json|$t/qs/none/r.json"; do
        IFS='|' read -r -a cargs <<< "$c"
        b=$(uv run -q --no-project --with numpy --with scipy python "$ROOT/tools/audio/${cargs[0]}" "${cargs[@]:2}" 2>&1); rc=$?
        case "$rc:$b" in *Traceback*) a="$a | ${cargs[0]}: $b" ;; "2:"*"${cargs[1]}"*) [ "$(printf '%s\n' "$b" | wc -l | tr -d ' ')" = 1 ] || a="$a | ${cargs[0]}, more than a line: $b" ;;
          *) a="$a | ${cargs[0]} ${cargs[*]:2} (rc $rc): $b" ;; esac
      done
      [ -z "$a" ] && ok "qa and beats: a missing or wrong input (beat map, --beats, mix, track, a folder for --out / --json) is one line and exit 2, before the analysis, not a traceback" || bad "qa / beats on a wrong input:$a"
      # usage errors of music and qa exit 2 (they were 1): no arguments, one, an unknown option, a bad --length, an unknown example
      a=""
      for c in "music.py" "music.py|$t/qs/np.json" "music.py|$t/qs/np.json|$t/qs/o.wav|--bogus" "music.py|$t/qs/np.json|$t/qs/o.wav|--length|-3" \
               "music.py|--example|nope" "qa.py" "qa.py|mix"; do
        IFS='|' read -r -a cargs <<< "$c"
        uv run -q --no-project --with numpy --with scipy python "$ROOT/tools/audio/${cargs[0]}" "${cargs[@]:1}" >/dev/null 2>&1; rc=$?
        [ $rc = 2 ] || a="$a | ${cargs[*]} exited $rc"
      done
      [ -z "$a" ] && ok "music and qa: usage errors exit 2" || bad "music / qa usage errors:$a"
    fi
    a=$(vh check "$t/a.wav" 2>&1); rc=$?
    case "$rc:$a" in 0:*"isolated"*) bad "check on audio only mentions the frame scan: $a" ;; 0:*) ok "check on an audio file skips the frame scan quietly" ;; *) bad "check on audio only (rc $rc): $a" ;; esac
    # scale: a 2x render against its 1x reference (clips made by the spec tests below)
    a=$(vh check "$t/sp/out/x2.mp4" --against "$t/sp/out/ref.mp4" 2>&1); rc=$?; b=$(vh check "$t/sp/out/noisy.mp4" --against "$t/sp/out/ref.mp4" 2>&1); rb=$?
    case "$rc:$a|$rb:$b" in 0:*"the same picture throughout"*"|0:"*"the same picture throughout"*) ok "check --against: a correct 2x render and a noisy one pass" ;;
      *) bad "check --against on correct clips ($rc/$rb): $a | $b" ;; esac
    a=$(vh check "$t/sp/out/big.mp4" --against "$t/sp/out/ref.mp4" 2>&1); rc=$?
    case "$rc:$a" in 1:*"FAIL 0.00–1.00 s: the picture differs"*"scale-fail-0.000s.png"*"twice the"*) [ -s "$t/sp/out/check/scale-fail-0.000s.png" ] \
        && ok "check --against fails on an element drawn at twice the size, with a comparison image" || bad "check --against wrote no comparison image" ;;
      *) bad "check --against on a 2x element (rc $rc): $a" ;; esac
    a=$(vh check "$t/sp/out/x2.mp4" --against "$t/sp/out/fps25.mp4" 2>&1); rc=$?
    case "$rc:$a" in 1:*"FAIL different frame rate"*"twice the"*) bad "check --against on different cuts points at comparison images: $a" ;;
      1:*"FAIL different frame rate"*) ok "check --against refuses to compare different cuts" ;; *) bad "check --against on different cuts (rc $rc): $a" ;; esac
  else skip "check: isolated frames, --against" "needs uv or numpy"; fi
  rm -rf "$t"
}
