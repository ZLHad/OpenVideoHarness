# shellcheck shell=bash

series_checks() {   # bin/vh new --from: the next episode carries the earlier one's spec, style, outline skeleton, STYLE.md,
  # style refs, recipes and sound effects, and its frame, rate and engine unless given; its content is left behind, and so
  # are its length, its outline's times, its budget, effort and director (said instead); a --style given now keeps the
  # episode's own style
  local t p q r u a b rc rc2 rc3 rc4
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  hf_standin "$t/sb"; local PATH="$t/sb:$PATH"   # a scaffold, with no network
  OVH_PROJECTS="$t" vh new short ep1 --aspect 16:9 --style risograph >/dev/null 2>&1; p=$(ls -d "$t"/*-ep1)
  python3 - "$p" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
b = (p / "BRIEF.md").read_text(encoding="utf-8")
for old, new in (("- Output: 1920x1080, 30 fps, exactly {N}s ({frames} frames)", "- Output: 1920x1080, 30 fps, exactly 60s (1800 frames)"),   # bin/vh new fills the rate
                 ("- Platform / audience: {where it plays, who watches, sound-on or muted}", "- Platform / audience: 横屏，泛科普，有声"),
                 ("- Effort: standard ", "- Effort: quick "), ("- Budget: default ", "- Budget: 不限 "),
                 ("- Director: default ", "- Director: hook=own, rest=delegate "), ("- Assets: default ", "- Assets: record "),
                 ("- Concept (one line): {", "- Concept (one line): 第一集的立意 {"),
                 ("| 1 | {按内容起的段名} | {可不写：起 / 承 / 转 / 合} | {0–10 s} | {…} | {…} |", "| 1 | 冷开场设问 | 起 | 0–8 s | 一个问题 | 警笛 |\n| 2 | 回扣 | 合 | 8–60 s | 答案 | 街景 |")):
    assert old in b, old
    b = b.replace(old, new)
(p / "BRIEF.md").write_text(b, encoding="utf-8")
(p / "STYLE.md").write_text("# STYLE\n\n第一集定下的样子。\n", encoding="utf-8")
(p / "STORYBOARD.md").write_text((p / "STORYBOARD.md").read_text(encoding="utf-8") + "\n| # | 配方 | 转场出 |\n|---|---|---|\n| A | black-card | flash-cut |\n| B | 自创 | 硬切 |\n", encoding="utf-8")
(p / "audio" / "events.json").write_text(json.dumps([{"t": 1, "sfx": "whoosh"}, {"t": 2, "sfx": "click"}, {"t": 3, "sfx": "whoosh"}]), encoding="utf-8")
PY
  a=$(OVH_PROJECTS="$t" vh new short ep2 --from ep1 2>&1); rc=$?
  OVH_PROJECTS="$t" vh new short ep3 --from ep1 --aspect 9:16 --effort studio >/dev/null 2>&1; rc2=$?
  OVH_PROJECTS="$t" vh new short ep4 --from no-such-project >/dev/null 2>&1; rc3=$?
  b=$(OVH_PROJECTS="$t" vh new short ep5 --from ep1 --style ink-wash 2>&1); rc4=$?
  q=$(ls -d "$t"/*-ep2 2>/dev/null); r=$(ls -d "$t"/*-ep3 2>/dev/null); u=$(ls -d "$t"/*-ep5 2>/dev/null)
  if [ "$rc:$rc2:$rc3:$rc4" = 0:0:2:0 ] && [ -z "$(ls -d "$t"/*-ep4 2>/dev/null)" ] && python3 - "$p" "$q" "$r" "$u" <<'PY'
import json, sys
from pathlib import Path
p, q, r, u = (Path(x) for x in sys.argv[1:5])
s, s3, s5 = (json.loads((x / "series.json").read_text(encoding="utf-8")) for x in (q, r, u))
b2, b3, b5 = ((x / "BRIEF.md").read_text(encoding="utf-8") for x in (q, r, u))
ok = s["v"] == 1 and Path(s["from"]) == p.resolve() and s["recipes"] == ["black-card", "flash-cut"] and s["unknown"] == ["硬切", "自创"]
ok = ok and s["sfx"] == {"whoosh": 2, "click": 1} and s["style"] and s["style_refs"] == ["risograph"] and s["outline"] == 2
ok = ok and "- Output: 1920x1080, 30 fps, exactly {N}s ({frames} frames)" in b2 and "exactly 60s" not in b2 and "- Platform / audience: 横屏，泛科普，有声" in b2 and "- Watch on: desktop" in b2
ok = ok and "第一集的立意" not in b2 and "| 1 | {…} | 起 | {…} | {…} | {…} |" in b2 and "0–8 s" not in b2 and "Style refs (repo presets): `styles/risograph`" in b2
ok = ok and (q / "STYLE.md").read_text(encoding="utf-8") == "# STYLE\n\n第一集定下的样子。\n" and (q / "style-refs" / "risograph").is_dir()
ok = ok and "配方 black-card、flash-cut；音效 whoosh ×2、click ×1" in (q / "STORYBOARD.md").read_text(encoding="utf-8")
ok = ok and "沿用 `" + p.name + "`" in (q / "DECISIONS.md").read_text(encoding="utf-8") and not (q / "audio" / "events.json").exists()
# the person's calls stay the template's, the earlier ones said; the licence policy comes over
ok = ok and all(x in b2 for x in ("- Budget: default ", "- Effort: standard ", "- Director: default ", "- Assets: record "))
ok = ok and [h["key"] for h in s["held"]] == ["Budget", "Effort", "Director"] and s["held"][0] == {"key": "Budget", "was": "不限", "now": "default"}
ok = ok and "上一集的 Budget 不限、Effort quick、Director hook=own, rest=delegate 没有带过来" in (q / "DECISIONS.md").read_text(encoding="utf-8")
ok = ok and "片长（上一集 exactly 60s (1800 frames)）和大纲的时间每支片子自己定" in (q / "DECISIONS.md").read_text(encoding="utf-8")
ok = ok and "- Output: 1080x1920, 30 fps, exactly {N}s ({frames} frames)" in b3 and "- Watch on: phone" in b3   # --aspect given: its frame, the rest carried
ok = ok and "- Effort: studio " in b3 and [h["key"] for h in s3["held"]] == ["Budget", "Director"]   # --effort given: as given, nothing to say
# --style given: the episode's own Style section, STYLE.md and style refs
ok = ok and not s5["style"] and s5["style_refs"] == [] and "第一集定下的样子" not in (u / "STYLE.md").read_text(encoding="utf-8")
ok = ok and "Style refs (repo presets): `styles/ink-wash`" in b5 and "risograph" not in b5 and sorted(x.name for x in (u / "style-refs").iterdir()) == ["ink-wash"]
sys.exit(0 if ok else 1)
PY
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
