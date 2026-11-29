# shellcheck shell=bash

# scaffolding and the decision pictures (bin/vh storyboard, rhythm, style compare/apply, cover-preview, music --roll/--length)
decision_checks() {
  local t p a rc out
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  # new: --dir and $OVH_PROJECTS make the project outside the harness; quick does not promise a review stop
  a=$(vh new math ci-dir --dir "$t/elsewhere" --effort quick 2>&1); rc=$?
  p=$(ls -d "$t"/elsewhere/*-ci-dir 2>/dev/null)
  if [ $rc = 0 ] && [ -n "$p" ] && [ -z "$(ls -d "$ROOT"/projects/*-ci-dir 2>/dev/null)" ]; then ok "new --dir makes the project in that folder"; else bad "new --dir: rc $rc, made '$p'"; fi
  if [ -z "$p" ] || [ ! -d "$p" ]; then   # everything below writes into $p: never let it fall back to /
    bad "decision checks stopped: no project to work in"; rm -rf "$t"; return; fi
  case "$a" in *"stops for your review"*) bad "new --effort quick still says it stops for review" ;; *"renders straight through"*) ok "new --effort quick does not promise a review stop" ;;
    *) bad "new --effort quick: no next-step line in '$a'" ;; esac
  OVH_PROJECTS="$t/env" vh new math ci-env >/dev/null 2>&1 && [ -f "$(ls -d "$t"/env/*-ci-env 2>/dev/null)/BRIEF.md" ] && ok "OVH_PROJECTS sets where projects go" || bad "OVH_PROJECTS ignored"
  vh new math ci-x --aspect 16:9 >/dev/null 2>&1; rc=$?; [ $rc = 2 ] && ok "new --aspect is refused for a non-HyperFrames type" || bad "new math --aspect exited $rc"
  vh new short ci-x --aspect 4:3 >/dev/null 2>&1; rc=$?; [ $rc = 2 ] && ok "new --aspect rejects 4:3" || bad "new --aspect 4:3 exited $rc"
  a=$(vh new short ci-x --aspect 4:5 --res 4k 2>&1); rc=$?; [ $rc = 2 ] && case "$a" in *"no 4K preset for 4:5"*) true ;; *) false ;; esac \
    && ok "new refuses 4K for a 4:5 frame (HyperFrames has no preset)" || bad "new --aspect 4:5 --res 4k (rc $rc): $a"
  a=$(vh new math ci-x --aspect 9:16 2>&1); rc=$?; case "$rc:$a" in 2:*"manim.cfg"*) ok "new --aspect on a Manim type points to manim.cfg" ;; *) bad "new math --aspect (rc $rc): $a" ;; esac
  mkdir -p "$t/hfi"; a=$(vh hf-init "$t/hfi" landscape-4k 2>&1); rc=$?; b=$(vh hf-init "$t/hfi" 2:3 2>&1); rb=$?
  case "$rc:$a|$rb:$b" in 2:*"4K is a render flag"*"|2:"*"unknown frame 2:3"*) [ -z "$(ls -A "$t/hfi")" ] && ok "hf-init refuses a 4K preset and an unknown frame before scaffolding (exit 2)" || bad "hf-init wrote files after refusing" ;;
    *) bad "hf-init frame check ($rc/$rb): $a | $b" ;; esac
  # hf-init's font fix, offline (tools/hfinit.py): the scaffold's stack starts with a generic family (0.8.202) or names
  # Inter (0.8.82), which HyperFrames fills in from Google Fonts at render time; after the fix no family is fetched
  printf '%s\n' '<!doctype html><html><head><style>' '      :root {' '        --font-display: sans-serif;' '      }' \
    '      body { font-family: var(--font-display); }' '      .old { font-family: Inter, sans-serif; }' '</style></head><body></body></html>' > "$t/hfi/index.html"
  python3 tools/hfinit.py check "$t/hfi/index.html" > "$t/hfi/before.txt"; rc=$?
  python3 tools/hfinit.py fonts "$t/hfi/index.html"; rb=$?
  a=$(python3 tools/hfinit.py check "$t/hfi/index.html"); rc2=$?
  if [ "$rc:$rb:$rc2" = "1:0:0" ] && [ -z "$a" ] && grep -q "starts with the generic sans-serif" "$t/hfi/before.txt" && grep -q "names Inter with no @font-face" "$t/hfi/before.txt" \
     && ! grep -qE "fonts\.(googleapis|gstatic)" "$t/hfi/index.html" && grep -q 'src: local("HelveticaNeue")' "$t/hfi/index.html"
  then ok "hf-init's font fix: the scaffold's generic-first and Inter stacks get local @font-face fonts, so HyperFrames fetches none"
  else bad "hf-init font fix ($rc, $rb, $rc2): $(cat "$t/hfi/before.txt") | $a"; fi
  # 4:5: the BRIEF's lines (a pinned version that does not exist makes the scaffold fail fast, offline too; the project stays)
  a=$(HYPERFRAMES_VERSION=0.0.0-ci OVH_PROJECTS="$t/a45" vh new short ci-45 --aspect 4:5 2>&1); d=$(ls -d "$t"/a45/*-ci-45 2>/dev/null)
  if [ -n "$d" ] && grep -q '^- Output: 1080x1350,' "$d/BRIEF.md" && grep -q '^- Watch on: phone' "$d/BRIEF.md" && grep -q '画幅 4:5（1080x1350' "$d/BRIEF.md"; then
    case "$a" in *"retry later: bin/vh hf-init"*" 4:5"*) ok "new --aspect 4:5 writes the BRIEF's frame lines, and a failed scaffold's retry hint keeps 4:5" ;; *) bad "new --aspect 4:5 retry hint: $a" ;; esac
  else bad "new --aspect 4:5 BRIEF: $a"; fi
  a=$(vh new handdrawn ci-x --res 4k 2>&1); rc=$?; [ $rc = 2 ] && case "$a" in *"no 4K output"*) true ;; *) false ;; esac && ok "new --res 4k is refused for the hand-drawn engine" || bad "new handdrawn --res 4k exited $rc: $a"
  # the hand-drawn engine's window.film gives its frame rate (PROJECT.fps, else render.mjs's 24), as canvas-film's does
  a=$(node -e 'const vm = require("vm"), fs = require("fs"), out = [];
for (const extra of ["", "PROJECT.fps = 30;"]) {
  const g = vm.createContext({ console, setTimeout }); g.window = g.self = g; g.location = { search: "" };
  vm.runInContext(fs.readFileSync("engines/ClaudeAnimationBase/src/config.js", "utf8").replace("const PROJECT", "var PROJECT") + extra, g);
  vm.runInContext(fs.readFileSync("engines/ClaudeAnimationBase/src/core.js", "utf8"), g); out.push(vm.runInContext("window.film.fps", g)); }
console.log(out.join(" "))' 2>&1)
  [ "$a" = "24 30" ] && ok "ClaudeAnimationBase: window.film.fps is PROJECT.fps, 24 without it" || bad "ClaudeAnimationBase window.film.fps (want 24 30): $a"
  a=$(vh new short ci-x --watch tv 2>&1); rc=$?; [ $rc = 2 ] && case "$a" in *"unknown --watch"*) true ;; *) false ;; esac && ok "new --watch rejects an unknown target" || bad "new --watch tv exited $rc: $a"
  a=$(vh new short ci-x --watch feed 2>&1); rc=$?; [ $rc = 2 ] && case "$a" in *"already --watch phone"*) true ;; *) false ;; esac && ok "new refuses a feed target for a vertical frame" || bad "new short --watch feed exited $rc: $a"
  a=$(vh new promo ci-x --watch phone 2>&1); rc=$?; [ $rc = 2 ] && case "$a" in *"--watch feed"*) true ;; *) false ;; esac && ok "new refuses a phone target for a landscape frame" || bad "new promo --watch phone exited $rc: $a"
  vh new math ci-x --watch phone >/dev/null 2>&1; rc=$?; [ $rc = 2 ] && ok "new refuses a phone target for a Manim (landscape) type" || bad "new math --watch phone exited $rc"
  for bad_style in "dark-math,_swatch" "Dark-Math" "../styles/ink-wash" ","; do
    vh new math ci-x --style "$bad_style" >/dev/null 2>&1; rc=$?; [ $rc = 2 ] || bad "new --style '$bad_style' exited $rc"; done
  ok "new --style rejects a bad name anywhere in the list, paths and an empty list"
  [ -z "$(ls -d "$ROOT"/projects/*-ci-x 2>/dev/null)" ] || bad "a refused new left a project behind"
  # new: where it is watched and the output resolution land in the BRIEF (defaults from the frame, flags override)
  if grep -q '^- Watch on: desktop' "$p/BRIEF.md" && grep -q '^- Resolution: 1080p' "$p/BRIEF.md" \
    && OVH_PROJECTS="$t/w" vh new math ci-w --watch feed --res 4k >/dev/null 2>&1 \
    && grep -q '^- Watch on: feed' "$(ls -d "$t"/w/*-ci-w)/BRIEF.md" && grep -q '^- Resolution: 1080p, 4k' "$(ls -d "$t"/w/*-ci-w)/BRIEF.md" \
    && OVH_PROJECTS="$t/w2" vh new edit ci-e --res 4K >/dev/null 2>&1 && grep -q '^- Watch on: phone' "$(ls -d "$t"/w2/*-ci-e)/BRIEF.md" \
    && grep -q '^- Resolution: 1080p, 4k' "$(ls -d "$t"/w2/*-ci-e)/BRIEF.md"; then ok "new writes Watch on and Resolution into the BRIEF (defaults, flags, the 4K alias)"
  else bad "new: Watch on / Resolution missing or wrong in the BRIEF"; fi
  # style apply: presets are references; two attach side by side, re-attaching one adds nothing; by name under OVH_PROJECTS
  vh style apply blueprint "$p" >/dev/null && vh style apply ink-wash "$p" >/dev/null && OVH_PROJECTS="$t/elsewhere" vh style apply ink-wash ci-dir >/dev/null
  if grep -q '^- Style refs (repo presets): `styles/blueprint`, `styles/ink-wash`  <!--' "$p/BRIEF.md" && ! grep -q '^## Style preset' "$p/BRIEF.md" \
    && [ "$(grep -c '^> 参考的风格预设：`styles/blueprint`、`styles/ink-wash`' "$p/STYLE.md")" = 1 ] && [ "$(grep -c '风格参考 · ' "$p/DECISIONS.md")" = 2 ] \
    && [ -f "$p/style-refs/blueprint/tokens.json" ] && [ -f "$p/style-refs/ink-wash/STYLE.md" ]; then ok "style apply attaches presets as references, side by side, without repeats"
  else bad "style apply: references missing, repeated, or an instruction block pasted into the BRIEF"; fi
  # a comma list in one call, and a project made the old way (STYLE_PRESET.md + a pasted block + the 为底 pointer) keeps its base as a reference
  if OVH_PROJECTS="$t/m" vh new math ci-m >/dev/null 2>&1; then
    q=$(ls -d "$t"/m/*-ci-m)
    cp "$ROOT/styles/cutout-jazz/STYLE.md" "$q/STYLE_PRESET.md"; cp "$ROOT/styles/cutout-jazz/tokens.json" "$q/style.tokens.json"
    printf '\n\n## Style preset: cutout-jazz\n\n```text\nold block\n```\n' >> "$q/BRIEF.md"
    { printf '> 本项目以风格预设 `styles/cutout-jazz` 为底：先读 `STYLE_PRESET.md`。\n\n'; cat "$q/STYLE.md"; } > "$q/STYLE.md.new" && mv "$q/STYLE.md.new" "$q/STYLE.md"
    vh style apply blueprint,ink-wash "$q" >/dev/null 2>&1
    if [ -f "$q/style-refs/cutout-jazz/STYLE.md" ] && [ -f "$q/style-refs/cutout-jazz/tokens.json" ] && [ ! -e "$q/STYLE_PRESET.md" ] \
      && grep -q '^- Style refs (repo presets): `styles/cutout-jazz`, `styles/blueprint`, `styles/ink-wash`' "$q/BRIEF.md" \
      && ! grep -q '^## Style preset' "$q/BRIEF.md" && ! grep -q '为底' "$q/STYLE.md" && [ "$(grep -c '风格参考 · ' "$q/DECISIONS.md")" = 3 ]; then
      ok "style apply a,b: one call attaches both; an old base preset becomes a reference"
    else bad "style apply: comma list or migration of an old project's preset failed"; fi
  else bad "new math ci-m failed"; fi
  vh style apply no-such-style "$p" >/dev/null 2>&1; rc=$?; [ $rc = 2 ] && ok "style apply rejects an unknown preset" || bad "style apply unknown preset exited $rc"
  # readcheck: a budget, and the timed text of a composition without a browser
  a=$(vh readcheck --budget 3.2)
  case "$a" in *"normal pace"*"up to 14 CJK"*"one brisk read"*"up to 16 CJK"*"up to 28 CJK"*) ok "readcheck --budget: the pace's target, the floor, subtitles" ;; *) bad "readcheck --budget 3.2 said: $a" ;; esac
  # no fixed seconds: under one brisk read (CJK/7 + other/20 + 0.8 s, at least 1.5 s) FAILs; under the pace's target only WARNs
  tl=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  printf '%s' '[{"id":"a","text":"CLAUDE.md router","start":0,"end":1.6,"read":"label"},{"id":"b","text":"CLAUDE.md router","start":0,"end":1.6},' \
    '{"id":"c","text":"CLAUDE.md router","start":0,"end":1.6,"pace":"brisk"}]' > "$tl/label.json"
  a=$(vh readcheck "$tl/label.json"); rc=$?
  case "$rc:$a" in 0:*"OK   a"*"lab"*"WARN b"*"normal  1.63s"*"OK   c"*"pace normal, default"*"3/3 pass · 1 WARN"*)
      ok "readcheck: under the pace's target is a WARN (exit 0); a label and a brisk text need one read" ;; *) bad "readcheck WARN band (rc $rc): $a" ;; esac
  printf '%s' '[{"id":"f","text":"CLAUDE.md router","start":0,"end":1.2},{"id":"g","text":"短","start":2,"end":2.9}]' > "$tl/flash.json"
  a=$(vh readcheck "$tl/flash.json"); rc=$?
  case "$rc:$a" in 1:*"FAIL f"*"floor  1.55s"*"FAIL g"*"floor  1.50s"*"2 FAIL"*) ok "readcheck: under the floor FAILs, and nothing passes under 1.5 s" ;; *) bad "readcheck floor (rc $rc): $a" ;; esac
  printf '%s\n' '# BRIEF' '- Pace: relaxed  <!-- relaxed | normal | brisk -->' > "$tl/BRIEF.md"
  a=$(vh readcheck "$tl/label.json"); b=$(vh readcheck "$tl/label.json" --pace brisk); rc=$?
  case "$a" in *"WARN b"*"relaxed  2.00s"*"pace relaxed, Pace in"*)
      case "$rc:$b" in 0:*"OK   b"*"pace brisk, --pace"*) ok "readcheck takes the pace from the BRIEF, and --pace overrides it" ;; *) bad "readcheck --pace brisk (rc $rc): $b" ;; esac ;;
    *) bad "readcheck with a BRIEF Pace: $a" ;; esac
  printf '%s' '[{"id":"x","text":"t","start":0,"end":2,"pace":"fast"}]' > "$tl/badpace.json"
  vh readcheck "$tl/badpace.json" >/dev/null 2>&1; rc=$?
  [ $rc = 2 ] && ok "readcheck refuses a pace that is not relaxed, normal or brisk" || bad "readcheck with a pace of \"fast\" exited $rc"
  # a project's audio/captions.json (what bin/vh captions writes) is the narration: the subtitle rule, unless --mode says otherwise
  mkdir -p "$tl/cap/audio"
  printf '%s' '[{"id":"a","start":0,"end":2.4,"zh":["慢慢地说一句话"]},{"id":"b","start":2.4,"end":3.1,"zh":["这一句太短"]}]' > "$tl/cap/audio/captions.json"
  a=$(vh readcheck "$tl/cap"); rc=$?; b=$(vh readcheck "$tl/cap" --mode onscreen)
  case "$rc:$a" in 1:*"OK   a·zh"*"need   1.80s"*"FAIL b·zh"*"readcheck (subtitle)"*)
      case "$b" in *"readcheck (onscreen"*) ok "readcheck <project> judges its captions by the subtitle rule; --mode still decides" ;; *) bad "readcheck <project> --mode onscreen: $b" ;; esac ;;
    *) bad "readcheck on a project's captions (rc $rc): $a" ;; esac
  # an exported CDPATH must not move bin/vh's own cd (run as bin/vh, its folder is relative)
  mkdir -p "$tl/cdpath/bin"
  a=$(cd "$ROOT" && CDPATH="$tl/cdpath" "$VH_BASH" bin/vh effort standard 2>&1); rc=$?
  [ $rc = 0 ] && printf '%s' "$a" | grep -q '人工关卡' && ok "bin/vh ignores an exported CDPATH" || bad "bin/vh under a CDPATH (exit $rc): $(printf '%s' "$a" | head -3)"
  rm -rf "$tl"
  printf '%s\n' '<html><body><div id="root" data-composition-id="m" data-start="0" data-duration="10">' \
    '<section id="s" class="clip" data-start="0" data-duration="10"><h1 id="t">script-driven</h1></section>' \
    '<div id="c1" class="clip" data-start="1" data-duration="4"><span>四个汉字</span></div>' \
    '<div id="c2" class="clip" data-start="6" data-duration="1.2">太短了的字</div></div><script>var x="<div>";</script></body></html>' > "$p/index.html"
  a=$(vh readcheck "$p/index.html"); rc=$?
  case "$rc:$a" in 1:*"OK   c1"*"FAIL c2"*"pace relaxed, Pace in"*"NOT checked: 1 text block"*) ok "readcheck reads a composition's clips and the new project's Pace (a math project: relaxed; and says what it left out)" ;; *) bad "readcheck index.html (rc $rc): $a" ;; esac
  a=$(vh readcheck "$p"); rc=$?
  case "$rc:$a" in 1:*"OK   c1"*"FAIL c2"*) ok "readcheck on a folder with no captions reads its page: a silent film's text is there" ;;
    *) bad "readcheck on a folder with no captions (exit $rc): $(printf '%s' "$a" | tail -3)" ;; esac
  mkdir "$t/no-film"; a=$(vh readcheck "$t/no-film" 2>&1); rc=$?
  case "$rc:$a" in 2:*"NOT CHECKED"*"no audio/captions.json and no index.html"*) ok "readcheck on a folder with neither captions nor a page says so" ;;
    *) bad "readcheck on an empty folder (exit $rc): $a" ;; esac
  vh readcheck --export "$p" >/dev/null && grep -q '"id": "c2"' "$p/texts.json" && { vh readcheck "$p" --export >/dev/null 2>&1; [ $? = 2 ]; } \
    && ok "readcheck --export writes texts.json and will not overwrite it" || bad "readcheck --export"
  mkdir "$t/hf-exports"
  a=$(vh readcheck --out "$t/hf-exports" --export "$p/index.html" 2>&1); rc=$?
  if [ $rc = 0 ] && grep -q '"id": "c2"' "$t/hf-exports/texts.json" \
    && vh readcheck "$p/index.html" --export --out "$t/hf-exports" --force >/dev/null
  then ok "readcheck: HyperFrames --export keeps custom folders, argument order and --force"
  else bad "readcheck HyperFrames custom export (exit $rc): $a"; fi
  # HyperFrames timing the way HyperFrames resolves it: "id", "id+n", a sub-composition's <template>, a typo'd reference
  mkdir -p "$t/rel/sub"
  printf '%s\n' '<html><body><div id="root" data-composition-id="m" data-start="0" data-duration="12">' \
    '<div id="a" data-start="1" data-duration="3"><h1>第一句标题文字</h1></div>' \
    '<div id="b" data-start="a" data-duration="0.8"><p>第二句</p></div>' '<div id="c" data-start="b + 0.5" data-duration="1"><p>第三句</p></div>' \
    '<div id="x" data-start="typo" data-duration="1"><p>没有这个片段</p></div>' \
    '<div id="host" data-start="6" data-duration="4" data-composition-src="sub/child.html"></div></div></body></html>' > "$t/rel/index.html"
  printf '%s\n' '<template id="t"><div data-composition-id="child" data-duration="4">' \
    '<div id="k1" data-start="0.5" data-duration="1"><span>子合成里的字</span></div></div></template>' > "$t/rel/sub/child.html"
  a=$(vh readcheck "$t/rel/index.html")
  case "$a" in *"a "*"1.00–   4.00s"*"b "*"4.00–   4.80s"*"c "*"5.30–   6.30s"*"k1"*"6.50–   7.50s"*"NOT checked"*"typo"*)
      case "$a" in *"every timed text"*) bad "readcheck claims it checked everything: $a" ;; *) ok "readcheck resolves relative starts and sub-composition templates" ;; esac ;;
    *) bad "readcheck relative / template timing: $a" ;; esac
  # with the project's own hyperframes the spans are HyperFrames' (a stand-in prints its timeline), from a relative path too
  mkdir -p "$t/rel/node_modules/.bin"
  cat > "$t/rel/node_modules/.bin/hyperframes" <<'SH'
#!/bin/sh
echo '{"timeline": {"tracks": [{"rows": [{"id": "a", "absStart": 2, "absEnd": 5.5, "file": "index.html"}]}]}}'
SH
  chmod +x "$t/rel/node_modules/.bin/hyperframes"
  a=$(cd "$t" && vh readcheck rel/index.html)
  case "$a" in *"a "*"2.00–   5.50s"*"HyperFrames' own timeline"*) ok "readcheck takes the spans from the project's hyperframes timeline" ;;
    *) bad "readcheck with a project hyperframes: $a" ;; esac
  if ! command -v uv >/dev/null || ! command -v ffmpeg >/dev/null; then skip "storyboard · rhythm · style compare · cover-preview · music --roll" "needs uv and ffmpeg"; rm -rf "$t"; return; fi
  # a small project: 3 shots (one over the type's 5 s, one unsure), a video, narration, captions (one too short) and a score
  printf '%s\n' '# BRIEF' '<!-- from 02-knowledge-short.md -->' > "$p/BRIEF.md"; rm -f "$p/texts.json"
  printf '%s\n' '[{"id": "S1", "start": 0, "end": 2, "segment": "hook", "reads": "a title"},' \
    '{"id": "S2", "start": 2, "end": 8.5, "segment": "body", "reads": ["a long shot", "second read"], "unsure": "too slow?"},' \
    '{"id": "S3", "start": 8.5, "end": 10, "segment": "body", "reads": "the end"}]' > "$p/shots.json"
  ffmpeg -nostdin -v error -f lavfi -i testsrc=s=320x180:d=10:r=10 -pix_fmt yuv420p "$p/out/final.mp4"
  printf '%s\n' '{"segments": [{"id": "l1", "text": "first line of narration", "start": 0.2, "end": 3.9}, {"id": "l2", "text": "second", "start": 4.2, "end": 9.5}]}' > "$p/audio/timeline.json"
  printf '%s\n' '[{"id": "l1", "start": 0.2, "end": 3.9, "en": ["first line of narration"]}, {"id": "l2", "start": 4.2, "end": 5.0, "en": ["second"]}]' > "$p/audio/captions.json"
  printf '%s\n' '{"bpm": 120, "key": "C", "mode": "major", "seed": 1, "sections": [{"name": "a", "bars": 2, "chords": ["I", "V"], "layers": ["pad"]},' \
    '{"name": "b", "bars": 3, "chords": ["vi", "IV", "V"], "layers": ["pad"]}], "parts": [{"inst": "piano", "pattern": [[0, 1, "c0"], [1, 1, "c2"], [2, 2, "c1"]]}]}' > "$p/audio/score.json"
  if vh music "$p/audio/score.json" "$p/audio/music.wav" --length auto --roll >/dev/null; then
    a=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$p/audio/music.wav")
    python3 -c "import json, sys; b = json.load(open(sys.argv[1])); sys.exit(0 if abs(float(sys.argv[2]) - 10) < 0.01 and b['fade']['end'] == 10.0 and max(b['beats']) < 10 and b['bars'] == [[k + 1, k * 2, 4] for k in range(5)] else 1)" "$p/audio/music.beats.json" "$a" \
      && ok "music --length auto ends where the last bar ends, with a fade" || bad "music --length auto: $a s, beat map $(head -c 200 "$p/audio/music.beats.json")"
    [ -s "$p/audio/music.roll/overview.png" ] && [ -s "$p/audio/music.roll/01-piano-0.png" ] && ok "music --roll draws an overview and a page per part" || bad "music --roll pictures missing"
    vh music "$p/audio/score.json" "$t/m7.wav" --length 7 >/dev/null && a=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$t/m7.wav") \
      && python3 -c "import sys; sys.exit(0 if abs(float(sys.argv[1]) - 7) < 0.01 else 1)" "$a" && ok "music --length 7 trims the render to 7 s" || bad "music --length 7 gave '$a' s"
  else bad "bin/vh music --length auto --roll"; fi
  # at 60 bpm a bar is 4 s: the fade still starts on a beat, 1-3 s before the end
  printf '%s\n' '{"bpm": 60, "key": "C", "mode": "major", "seed": 1, "sections": [{"name": "a", "bars": 4, "chords": ["I", "V", "vi", "IV"], "layers": ["pad"]}]}' > "$t/s60.json"
  vh music "$t/s60.json" "$t/m60.wav" --length 9.5 >/dev/null \
    && python3 -c "import json, sys; f = json.load(open(sys.argv[1]))['fade']; s = f['start']; sys.exit(0 if s == round(s) and 6.5 <= s <= 8.5 and f['end'] == 9.5 else 1)" "$t/m60.beats.json" \
    && ok "music --length at 60 bpm fades from a beat" || bad "music --length 9.5 at 60 bpm: $(head -c 300 "$t/m60.beats.json" 2>/dev/null)"
  # a section stop, a cresc and a pickup (motif-era scores): --roll draws them, --length fades from a beat and keeps the stop: hit
  printf '%s\n' '{"bpm": 100, "key": "D", "mode": "major", "seed": 1, "sections": [{"name": "a", "bars": 2, "chords": ["I", "V"], "stop": {"at": "2:3", "keep": ["pad"]}},' \
    '{"name": "b", "bars": 2, "chords": ["IV", "I"]}], "parts": [{"inst": "strings", "id": "pad", "figure": "sustain", "octave": 3, "gain_db": -14},' \
    '{"inst": "brass", "sections": ["a"], "octave": 4, "by_section": {"a": {"cresc": [-8, 0]}}, "pattern": [[0, 1, "d1"], [1, 1, "d3"], [2, 1, "d5"], [3, 1, "d3"]]},' \
    '{"inst": "celesta", "sections": ["b"], "octave": 5, "loop": 2, "pattern": [[-1, 1, "d5"], [0, 2, "d1"], [2, 2, "d3"]]}]}' > "$t/stop.json"
  if vh music "$t/stop.json" "$t/stop.wav" --roll --length 8 >/dev/null && [ -s "$t/stop.roll/overview.png" ] && [ -s "$t/stop.roll/03-celesta-0.png" ] \
    && python3 -c "import json, sys; b = json.load(open(sys.argv[1])); f = b['fade']; sys.exit(0 if f['end'] == 8.0 and any(abs(f['start'] - x) < 1e-6 for x in b['beats']) and [h['t'] for h in b['hits'] if h['what'] == 'stop:a'] == [3.6] else 1)" "$t/stop.beats.json"
  then ok "music --roll and --length with a section stop, a cresc and a pickup"; else bad "music with a stop: $(head -c 300 "$t/stop.beats.json" 2>/dev/null)"; fi
  # a score written for another engine (showcase 04's own score_engine.py: bars as [first, last]) or a list: one line, exit 2
  printf '[]' > "$t/list.json"; a=""
  for f in showcase/04-intro-film/audio/score.json showcase/04-intro-film/audio/score.base.json "$t/list.json"; do
    b=$(vh music "$f" "$t/foreign.wav" 2>&1); rc=$?
    case "$rc:$b" in *Traceback*|*Error*) a="$a | $f: $b" ;; "2:music: $f: not a score bin/vh music reads"*'"sections": [{"name"'*)
        case "$f:$b" in *score*.json:*'"engine" is audio/score_engine.py'*|*list.json:*"(a JSON list)"*) ;; *) a="$a | $f does not say why: $b" ;; esac ;;
      *) a="$a | $f (rc $rc): $b" ;; esac
  done
  [ -z "$a" ] && [ ! -e "$t/foreign.wav" ] && ok "music: another engine's score (bars as [first, last]) or a list says it is not one it reads, and what it reads" \
    || bad "music on a foreign score:$a"
  # the part voices that used to stop on a non-zero sample (taiko, saw_pluck, edm_clap, edm_hat) end on zero, every voice does
  if a=$(uv run -q --no-project --with numpy --with scipy python - 2>&1 <<'PY'
import sys
import numpy as np
sys.path.insert(0, "tools/audio"); import music, instruments as ins
R = lambda *k: np.random.default_rng([7, *k]); bad = []
for name, sp in sorted(ins.INSTR.items()):
    for d in (0.12, 0.5):
        for art in ("", "o"):
            if sp.kind == "note": x = sp.fn(60, d, 0.8, R(1), dict(sp.defaults))
            elif sp.kind == "drum": x = sp.fn(0.8, art, d, R(1), dict(sp.defaults), None)
            else: continue
            x = np.asarray(x)
            if np.abs(x[..., -1]).max() > 1e-3 * np.abs(x).max(): bad.append(f"{name} ({d} s{', ' + art if art else ''})")
print(", ".join(sorted(set(bad)))); sys.exit(1 if bad else 0)
PY
  ); then ok "music: every note and drum voice ends on (near) zero, so a note-off is not a click"; else bad "music voices that end abruptly: $a"; fi
  # beats lifts: a breath (0.8 s, 22 dB down, no hits) and the hit after it is the one candidate, ±2 frames; a fade at the end is not one
  if a=$(uv run -q --no-project --with numpy --with scipy python - 2>&1 <<'PY'
import sys
import numpy as np
sys.path.insert(0, "tools/audio"); import beats
SR = 22050; rng = np.random.default_rng(1); n = int(12 * SR); t = np.arange(n) / SR
gain = np.ones(n); gain[(t >= 6.2) & (t < 7.0)] = 0.08; gain[t >= 11.0] = np.linspace(1, 0.05, int((t >= 11.0).sum()))
y = (0.1 * np.sin(2 * np.pi * 110 * t) + 0.03 * rng.standard_normal(n)) * gain; ev = []
for k in range(24):                                   # a hit every 0.5 s, none in the breath or the fade
    b = k * 0.5
    if 6.2 <= b < 7.0 or b >= 11.0: continue
    i, m = int(b * SR), int(0.08 * SR)
    y[i:i + m] += (0.9 if b == 7.0 else 0.4) * np.exp(-np.arange(m) / (0.015 * SR)) * rng.standard_normal(m)
    ev.append({"t": b, "strength": 1.0 if b == 7.0 else 0.6, "on": ["hits"]})
L = beats.lifts(y, SR, ev)
ok = len(L) == 1 and abs(L[0]["t"] - 7.0) <= 2 / 30 and 6.2 <= L[0]["dip"] < 7.0 and L[0]["strength"] > 0.5
merged = beats.accents({"downbeats": [7.01], "hits": [{"t": 7.0, "strength": 0.9}, {"t": 3.0, "strength": 0.2}]})
ok = ok and merged == [{"t": 7.0, "strength": 0.9, "on": ["downbeat", "hits"]}]
print(L, merged); sys.exit(0 if ok else 1)
PY
  ); then ok "beats lifts: the hit after a breath is the one candidate (±2 frames), a fade-out is not; a downbeat and a hit 10 ms apart are one accent"
  else bad "beats lifts: $a"; fi
  # storyboard: a page per segment + an overview; the unsure and the long shot are flagged; the same input, the same bytes
  # review.json is tools/review.py's shape: a gate JSON that includes it builds the page
  if vh storyboard "$p" >/dev/null && mkdir -p "$p/out/review" \
    && printf '%s\n' '{"summary": "ci", "decisions": [], "include": "out/check/storyboard/review.json"}' > "$p/out/review/gate-2.json" \
    && a=$(vh review "$p" 2 2>&1) && grep -q '"frame": "out/check/storyboard/frames/S2.png"' "$p/out/check/storyboard/review.json"; then
    case "$a" in *"2 segment(s)"*"3 shot(s)"*"S2"*) ok "storyboard review.json feeds bin/vh review through include" ;; *) bad "review with include said: $a" ;; esac
  else bad "storyboard review.json + bin/vh review: $a"; fi
  # a duplicate id stops it; a shot the video never reaches gets a grey tile, not the clamped last frame
  printf '%s\n' '[{"id": "D", "start": 0, "end": 1}, {"id": "D", "start": 1, "end": 2}]' > "$t/dup.json"
  vh storyboard "$p" --shots "$t/dup.json" >/dev/null 2>&1; rc=$?; [ $rc != 0 ] && ok "storyboard rejects a duplicate shot id" || bad "storyboard took a duplicate id"
  printf '%s\n' '[{"id": "P1", "start": 0, "end": 4}, {"id": "P2", "start": 4, "end": 9}, {"id": "P3", "start": 9, "end": 14}]' > "$t/past.json"
  a=$(vh storyboard "$p" --shots "$t/past.json" --out "$t/sbpast" 2>&1)
  case "$a" in *"past the end of out/final.mp4"*"P3"*) [ ! -f "$t/sbpast/frames/P3.png" ] && ok "storyboard leaves a shot past the end of the video grey" || bad "storyboard grabbed a frame past the end" ;;
    *) bad "storyboard past the end: $a" ;; esac
  # inside a uv project (bin/vh new math suggests uv init) the tools still run: uv must not sync that project
  mkdir -p "$t/uvp" && printf '%s\n' '[project]' 'name = "uvp"' 'version = "0"' 'dependencies = ["this-package-does-not-exist-xyz==1.0"]' > "$t/uvp/pyproject.toml"
  (cd "$t/uvp" && vh storyboard "$p" >/dev/null 2>&1) && [ ! -e "$t/uvp/uv.lock" ] && ok "bin/vh's uv runs ignore the project they are started in" || bad "uv run synced the surrounding project"
  # 26 shots at 6 a page split evenly (5 5 5 5 6), not 6 6 6 6 and a page of 2
  python3 -c "import json; print(json.dumps([{'id': 'E%02d' % i, 'start': i * 0.3, 'end': i * 0.3 + 0.3} for i in range(26)]))" > "$t/even.json"
  vh storyboard "$p" --shots "$t/even.json" --out "$t/sbeven" >/dev/null 2>&1 \
    && python3 -c "import json, sys; i = json.load(open(sys.argv[1])); sys.exit(0 if [len(x['shots']) for x in i['pages']] == [5, 5, 5, 5, 6] else 1)" "$t/sbeven/index.json" \
    && ok "storyboard splits 26 shots 5-5-5-5-6" || bad "storyboard page split: $(head -c 400 "$t/sbeven/index.json" 2>/dev/null)"
  if vh storyboard "$p" >/dev/null && cp "$p/out/check/storyboard/overview.png" "$t/ov1.png" && vh storyboard "$p" >/dev/null; then
    [ -s "$p/out/check/storyboard/01-hook.png" ] && [ -s "$p/out/check/storyboard/02-body.png" ] \
      && python3 -c "import json, sys; i = json.load(open(sys.argv[1])); p = i['pages'][1]; sys.exit(0 if p['unsure'] == ['S2'] and p['long'] == ['S2'] and i['limit_s'] == 5 else 1)" "$p/out/check/storyboard/index.json" \
      && ok "storyboard: a page per segment, the unsure and the too-long shot flagged" || bad "storyboard pages or flags: $(cat "$p/out/check/storyboard/index.json")"
    cmp -s "$t/ov1.png" "$p/out/check/storyboard/overview.png" && ok "storyboard is deterministic" || bad "storyboard gave different bytes on a second run"
  else bad "bin/vh storyboard"; fi
  # a shot's camera (recipes/shot/'s codes, or a card's id) under its id and in review.json, by the cards' names in Chinese
  # and their codes in English; a value that is no card's code is printed as written and said; edit init carries it over
  printf '%s\n' '[{"id": "C1", "start": 0, "end": 2, "segment": "开场", "reads": "一座塔", "camera": {"size": "EWS", "angle": "low", "move": "push-in"}},' \
    '{"id": "C2", "start": 2, "end": 4, "segment": "开场", "reads": "灯", "camera": {"size": "close-up", "axis": "hold"}},' \
    '{"id": "C3", "start": 4, "end": 6, "segment": "开场", "reads": "拉开", "camera": {"size": "XL", "move": "pull-out"}}]' > "$t/cam.json"
  a=$(vh storyboard "$p" --shots "$t/cam.json" --out "$t/sbcam" 2>&1); b=$(vh storyboard "$p" --shots "$t/cam.json" --lang en --out "$t/sbcam-en" 2>&1)
  mkdir -p "$t/camp" && printf '# BRIEF\n' > "$t/camp/BRIEF.md" && cp "$t/cam.json" "$t/camp/shots.json" && vh edit init "$t/camp" >/dev/null 2>&1 \
    && vh storyboard "$t/camp" --out "$t/sbcam-edit" >/dev/null 2>&1
  cams() { python3 -c 'import json, sys; print(" | ".join(s.get("camera", "-") for g in json.load(open(sys.argv[1]))["segments"] for s in g["shots"]))' "$1"; }
  codes() { python3 -c 'import json, sys; print(json.dumps([s.get("camera_codes") for g in json.load(open(sys.argv[1]))["segments"] for s in g["shots"]], sort_keys=True))' "$1"; }
  # edit check reads a camera as the storyboard does: another shape fails, a code no card has is said
  c=$(vh edit check "$t/camp" 2>&1)
  python3 -c 'import json, sys; f = sys.argv[1]; d = json.load(open(f)); d["tracks"][0]["entries"][0]["camera"] = 5; json.dump(d, open(f, "w"))' "$t/camp/edit.json"
  d=$(vh edit check "$t/camp" 2>&1); rc=$?
  if [ "$(cams "$t/sbcam/review.json")" = "大远景 · 仰拍 · 推 | 特写 · 守轴线 | XL · 拉" ] && [ "$(cams "$t/sbcam-en/review.json")" = "EWS · low · push-in | CU · hold | XL · pull-out" ] \
     && [ "$(cams "$t/sbcam-edit/review.json" 2>/dev/null)" = "大远景 · 仰拍 · 推 | 特写 · 守轴线 | XL · 拉" ] && grep -q "C3 size 'XL'" <<<"$a" && ! grep -q "C1" <<<"$a$b" \
     && [ "$(codes "$t/sbcam/review.json")" = "$(codes "$t/sbcam-en/review.json")" ] \
     && [ "$(codes "$t/sbcam/review.json")" = '[{"angle": "low", "move": "push-in", "size": "EWS"}, {"axis": "hold", "size": "CU"}, {"move": "pull-out", "size": "XL"}]' ] \
     && grep -q 'C3: camera.size "XL": no shot-grammar card' <<<"$c" && ! grep -q "C1: camera" <<<"$c" && [ "$rc" = 1 ] && grep -q "C1: camera 5: a sentence, or" <<<"$d"
  then ok "storyboard: a shot's camera under its id and in review.json (the cards' names, their codes in English, the codes alone in camera_codes); an unknown value is said and printed as written; edit init carries it, and edit check reads it as the storyboard does"
  else bad "storyboard's camera: [$(cams "$t/sbcam/review.json" 2>&1)] [$(cams "$t/sbcam-en/review.json" 2>&1)] [$(cams "$t/sbcam-edit/review.json" 2>&1)] [$(codes "$t/sbcam/review.json" 2>&1)] edit check $rc | $(printf '%s' "$a" | head -c 300) | $(printf '%s' "$c$d" | tail -c 300)"; fi
  a=$(vh rhythm "$p")
  case "$a" in *"S2 6.5 s > 5 s"*"l2"*"0.8 s < 1.8 s"*) [ -s "$p/out/check/rhythm.png" ] && ok "rhythm: long shot and short caption in red" || bad "rhythm.png missing" ;; *) bad "rhythm said: $a" ;; esac
  vh rhythm "$p" --segment body >/dev/null && [ -s "$p/out/check/rhythm-body.png" ] && ok "rhythm --segment zooms in" || bad "rhythm --segment"
  printf '%s\n' '{"segments": [{"id": "e1", "text": "an English line", "start": 0.5, "end": 2.0}]}' > "$p/audio/timeline.en.json"
  a=$(vh rhythm "$p" --lang en)
  case "$a" in *"from: "*"audio/timeline.en.json"*) ok "rhythm --lang en reads timeline.en.json" ;; *) bad "rhythm --lang en: $a" ;; esac
  vh style compare blueprint,ink-wash --out "$t/sc.png" >/dev/null && vh style compare blueprint,ink-wash --frame 2 --out "$t/sc2.png" >/dev/null && [ -s "$t/sc.png" ] && [ -s "$t/sc2.png" ] \
    && ok "style compare: posters and swatch frames" || bad "bin/vh style compare"
  vh style compare blueprint,no-such >/dev/null 2>&1; rc=$?; [ $rc = 2 ] && ok "style compare rejects an unknown preset (exit 2)" || bad "style compare on an unknown preset exited $rc"
  out=$(vh cover-preview "$ROOT/styles/blueprint/media/poster.jpg" --out "$t/cover.png")
  case "$out" in *"smallest text"*"title stroke "*" px at the smallest slot"*|*"no text line found"*) [ -s "$t/cover.png" ] && ok "cover-preview draws the feed sizes and a legibility line (with the title's stroke width at the smallest slot)" || bad "cover-preview wrote nothing" ;; *) bad "cover-preview said: $out" ;; esac
  rm -rf "$t"
}
