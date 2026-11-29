# shellcheck shell=bash

know_checks() {   # bin/vh know: the index of recipes, styles and the sections read when needed, and what a few words find
  local t a b c d q k x rc rc2 rc3
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  vh know --index --json > "$t/index.json" 2>/dev/null; rc=$?   # a file: the index is over Linux's 128 KB for one argument
  if [ "$rc" = 0 ] && python3 - "$t/index.json" <<'PY'
import json, re, sys
from pathlib import Path
sys.path.insert(0, "tools")
import know
d = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
units, by = d["units"], d["by_kind"]
ok = all(by.get(k, 0) > 0 for k in ("recipe", "style", "doc", "case")) and len(units) == sum(by.values())
ok = ok and all(set(u) >= {"kind", "id", "title", "file", "line", "summary", "tags", "chars"} and u["title"] for u in units)
for u in units:   # a section's line is its heading's (or line 1, a file's lead)
    if u["kind"] in ("doc", "case") and u["line"] > 1:
        line = Path(u["file"]).read_text(encoding="utf-8").splitlines()[u["line"] - 1]
        ok = ok and bool(re.match(r"#{2,3} ", line))
ok = ok and len({u["id"] for u in units}) == len(units)
ok = ok and know.own_tags("text <!-- know: 翻页, 纸面、转场 --> more") == ["翻页", "纸面", "转场"]
ok = ok and know.terms("章节进度条 black-card") == ["章节", "节进", "进度", "度条", "black-card", "black", "card"]
sys.exit(0 if ok else 1)
PY
  then ok "know --index: every recipe, style, doc section and case section with a title, its file and its heading's line, unique ids; own tags from a section's comment; words as the index counts them"
  else bad "know --index (exit $rc): $(tail -c 300 "$t/index.json")"; fi
  # a component from its slots.json (lib/ and LICENSES/ are not components) and a section by its own tags, in a small tree
  # of their own (main has no components/ yet); then the sections tagged in the playbook, found by their tags
  mkdir -p "$t/tree/tools" "$t/tree/styles" "$t/tree/playbook" "$t/tree/components/page-turn" "$t/tree/components/lib" "$t/tree/components/LICENSES"
  cp tools/know.py tools/readpath.py "$t/tree/tools/"
  printf '{"version": 1, "name": "page-turn", "summary": "A book page turns over in perspective.", "painters": ["canvas"], "slots": [{"name": "ease", "type": "string", "default": "inOutCubic", "text": "how the turn runs"}]}' > "$t/tree/components/page-turn/slots.json"
  : > "$t/tree/components/lib/core.js"; : > "$t/tree/components/LICENSES/MIT.txt"
  printf '# 03 运动\n\n## 6. 转场\n<!-- know: 翻页, 纸面转场 -->\n\n方向连续。\n\n## 7. 别的\n\n别的。\n' > "$t/tree/playbook/03-x.md"
  a=$(python3 "$t/tree/tools/know.py" --index --json 2>/dev/null); b=$(python3 "$t/tree/tools/know.py" page turn --json 2>/dev/null)
  c=$(python3 "$t/tree/tools/know.py" 翻页 --json 2>/dev/null); d=$(vh know transition seam --kind doc --json 2>/dev/null)
  if python3 - "$a" "$b" "$c" "$d" <<'PY'
import json, sys
a, b, c, d = (json.loads(x) for x in sys.argv[1:5])
comp = [u for u in a["units"] if u["kind"] == "component"]
ok = a["by_kind"].get("component") == 1 and comp[0]["file"] == "components/page-turn/slots.json" and set(comp[0]["tags"]) >= {"page-turn", "canvas", "ease"}
ok = ok and b["hits"][0]["kind"] == "component" and b["hits"][0]["id"] == "page-turn" and b["hits"][0]["summary"].startswith("A book page")
ok = ok and c["hits"][0]["file"] == "playbook/03-x.md" and c["hits"][0]["title"].endswith("› 6. 转场") and "翻页" in c["hits"][0]["tags"]
ok = ok and d["hits"][0]["file"] in ("playbook/03-motion-design.md", "playbook/09-narrative.md") and {"transition", "seam"} <= set(d["hits"][0]["tags"])
sys.exit(0 if ok else 1)
PY
  then ok "know: a component from its slots.json (name, summary, painters, slots; lib/ and LICENSES/ are not components), a section by the tags in its own comment, the playbook's tagged sections"
  else bad "know, components and own tags: $(printf '%s' "$b$c$d" | tail -c 400)"; fi
  a=$(vh know 黑场 字卡 --json 2>/dev/null; vh know 孔版 叠印 --kind style --json 2>/dev/null; vh know 抖音 分享页 --kind doc --json 2>/dev/null); rc=$?
  b=$(vh know 黑场 字卡 --json 2>/dev/null)
  if [ "$rc" = 0 ] && [ "$b" = "$(vh know 黑场 字卡 --json 2>/dev/null)" ] && python3 - "$a" <<'PY'
import json, sys
docs, dec, i = [], json.JSONDecoder(), 0
s = sys.argv[1]
while i < len(s):
    while i < len(s) and s[i].isspace():
        i += 1
    if i < len(s):
        o, i = dec.raw_decode(s, i)
        docs.append(o)
a, b, c = docs
ok = a["hits"][0]["kind"] == "recipe" and a["hits"][0]["id"] == "black-card" and not a["hits"][0]["partial"]
ok = ok and {h["kind"] for h in a["hits"]} >= {"recipe", "style", "doc", "case"}
ok = ok and [h["kind"] for h in b["hits"]] and all(h["kind"] == "style" for h in b["hits"]) and b["hits"][0]["id"] == "risograph"
ok = ok and c["hits"][0]["file"] == "playbook/07-reverse-engineer.md" and c["hits"][0]["title"].endswith("› 1. 拿到帧")
sys.exit(0 if ok else 1)
PY
  then ok "know: a recipe by its name (black-card), a style by its craft (risograph), a playbook section by a platform's habit (07 §1), each kind in the answer, the same answer twice"
  else bad "know's answers (exit $rc): $(printf '%s' "$a" | tail -c 400)"; fi
  # the shot-grammar cards by the other names their own comment gives them (<!-- know: 荷兰角, … -->): the first recipe found
  a=""; for q in 荷兰角:dutch 鸟瞰:top-down 推镜头:push-in 摇镜头:pan 跟镜头:track 升降:crane 远景:long 近景:medium-close; do
    b=$(vh know "${q%%:*}" --kind recipe -n 1 --json 2>/dev/null | python3 -c 'import json, sys; h = json.load(sys.stdin)["hits"]; print(h[0]["id"] if h else "-")' 2>/dev/null)
    [ "$b" = "${q#*:}" ] || a="$a ${q%%:*} → ${b:-nothing} (not ${q#*:});"
  done
  if [ -z "$a" ]; then ok "know: a shot-grammar card by the names a seeker uses (荷兰角, 鸟瞰, 推镜头, 摇镜头, 跟镜头, 升降, 远景, 近景)"; else bad "know, the shot-grammar cards' other names:$a"; fi
  rc=0; for x in "know" "know --kind bogus 黑场" "know --index 黑场" "know -n -1 黑场"; do
    # shellcheck disable=SC2086
    a=$(vh $x 2>/dev/null); b=$?; [ "$b" = 2 ] && [ -z "$a" ] || { rc=1; bad "bin/vh $x: exit $b, stdout ${a:0:80}"; }
  done
  vh know zzqqxxkk >/dev/null 2>&1; [ $? = 1 ] || { rc=1; bad "know with nothing matched: not exit 1"; }
  for x in "know --show $t/x.md extra" "know --show playbook/01-pipeline.md --index" "know --show playbook/01-pipeline.md -n 2"; do
    # shellcheck disable=SC2086
    a=$(vh $x 2>/dev/null); b=$?; [ "$b" = 2 ] && [ -z "$a" ] || { rc=1; bad "bin/vh $x: exit $b, stdout ${a:0:80}"; }
  done
  [ "$rc" = 1 ] || ok "know: usage errors exit 2, nothing on stdout; nothing matched is 1"
  # weak matches are said to be weak; the words the repo has a card for are not
  a=$(python3 "$t/tree/tools/know.py" 方向 天气 海洋 2>/dev/null); b=$(python3 "$t/tree/tools/know.py" 方向 天气 海洋 --json 2>/dev/null); c=$(vh know 翻页 纸面 转场 2>/dev/null); q=$(vh know 翻页 纸面 转场 --json 2>/dev/null)
  if case "$a" in "know · "*$'\n'"nothing matched strongly"*) true ;; *) false ;; esac && case "$c" in *"nothing matched strongly"*) false ;; *) true ;; esac && python3 - "$b" "$q" <<'PY'
import json, sys
weak, good = (json.loads(x) for x in sys.argv[1:3])
sys.exit(0 if weak["strong"] is False and weak["hits"] and not any(h["strong"] for h in weak["hits"]) and good["strong"] is True and good["hits"]
         and all(isinstance(h["strong"], bool) for h in good["hits"]) else 1)
PY
  then ok "know: when every hit is weak it says so first, and --json says strong: false; words with a card are strong"
  else bad "know, weak and strong: $(printf '%s' "$a" | head -3)"; fi
  # Chinese without spaces: the pair across two words does not count against a hit, so a compound the repo has is strong and one
  # it lacks stays weak; one word it has no section on is told so, not that the repo may have nothing
  a=""
  for x in 婚礼回顾 口播剪辑 手绘转场 章节进度条; do vh know "$x" --json 2>/dev/null | python3 -c 'import json, sys; sys.exit(0 if json.load(sys.stdin)["strong"] else 1)' || a="$a $x is not strong;"; done
  for x in 天气预报 足球比赛 红烧肉做法 股票分析; do vh know "$x" --json 2>/dev/null | python3 -c 'import json, sys; sys.exit(1 if json.load(sys.stdin)["strong"] else 0)' || a="$a $x is strong;"; done
  for x in 粒子 gemini; do case "$(vh know "$x" 2>/dev/null)" in *"no section of its own on this; where it comes up:"*) ;; *"may have nothing"*) a="$a $x: told the repo may have nothing;" ;; *) ;; esac; done
  case "$(vh know 天气预报 2>/dev/null)" in *"may have nothing on this"*) ;; *) a="$a 天气预报 is not told it is weak;" ;; esac
  [ -z "$a" ] && ok "know: Chinese compounds without spaces count their words, not the pairs across them (and no false strong match on what the repo lacks); one word with no section of its own is told so" || bad "know, compounds and single words:$a"
  # --show: one section by its heading, the start of it or a part of it, with the ### under a ##; a file's sections; what
  # is not there, or is more than one, is said on stderr with exit 1
  a=$(vh know --show "playbook/01-pipeline.md#审阅页" 2>/dev/null); rc=$?
  b=$(vh know --show "playbook/01-pipeline.md#人工关卡" 2>/dev/null); rc2=$?
  c=$(vh know --show "playbook/03-motion-design.md#4." --json 2>/dev/null); q=$(vh know --show playbook/01-pipeline.md --json 2>/dev/null)
  case "$(vh know --show "playbook/09-narrative.md#5." 2>/dev/null)" in "## 5. 长片的节奏"*"### 5.3"*) ;; *) rc=9 ;; esac
  if [ "$rc:$rc2" = 0:0 ] && case "$a" in "### 审阅页"*"out/review/gate-<n>.json"*) true ;; *) false ;; esac && case "$a" in *"### 审阅台"*) false ;; *) true ;; esac \
    && case "$b" in "## 人工关卡"*"### 每处交什么"*"### 审阅页"*"### 授权的无人值守模式"*) true ;; *) false ;; esac && case "$b" in *"## 长片"*) false ;; *) true ;; esac \
    && python3 - "$c" "$q" <<'PY'
import json, sys
c, q = (json.loads(x) for x in sys.argv[1:3])
sys.exit(0 if c["version"] == 1 and c["file"] == "playbook/03-motion-design.md" and c["section"].startswith("4.") and c["level"] == 2 and c["text"].startswith("## 4.")
         and c["chars"] == len(c["text"]) and [x for x in q["sections"] if x["section"] == "审阅页"][0]["level"] == 3 else 1)
PY
  then ok "know --show: a ### section alone, a ## with the ### under it and no further, by the start of its heading; --json; a file's sections"
  else bad "know --show (exit $rc/$rc2): ${a:0:200} | ${b:0:200} | ${c:0:200}"; fi
  a=$(python3 - <<'PY'
import sys
sys.path.insert(0, "tools")
import know, readpath
sec = know.show("playbook/01-pipeline.md#..规格")[1]
head = readpath.upto("playbook/01-pipeline.md", "## 努力程度")
print("" if sec and sec["text"].rstrip() == head.rstrip() and sec["line"] == 1 and "## 规格" in sec["text"] else f"not what readpath counts: {sec and sec['chars']} against {len(head)}")
PY
)
  [ -z "$a" ] && ok "know --show #..规格: from the file's start through that section, what tools/readpath.py counts as read before starting" || bad "know --show #..规格: $a"
  a=$(vh know --show "playbook/01-pipeline.md#没有这节" 2>&1 >/dev/null); rc=$?
  b=$(vh know --show "playbook/no-such.md#x" 2>&1 >/dev/null); rc2=$?
  c=$(vh know --show "../CLAUDE.md#x" 2>&1 >/dev/null); rc3=$?
  q=$(vh know --show "playbook/01-pipeline.md#模式" 2>&1 >/dev/null); k=$?
  if [ "$rc:$rc2:$rc3:$k" = 1:1:1:1 ] && case "$a|$b|$c|$q" in *"no section"*"审阅页"*"|"*"no such markdown file"*"|"*"no such markdown file"*"|"*"2 sections"*"导演模式"*"授权的无人值守模式"*) true ;; *) false ;; esac
  then ok "know --show: no such section lists the file's; no such file, or one outside the repo, is said; a part that fits two is listed, not guessed"
  else bad "know --show on what is not there ($rc/$rc2/$rc3/$k): $a | $b | $c | $q"; fi
  # the film-craft sections are found by the words an agent would use: a shot card for an image prompt (playbook/05),
  # the finishing pass (playbook/08 and the component), and image gen's help names the card
  a=$(vh know 镜头卡 生图 --kind doc --json 2>/dev/null); b=$(vh know 光晕 色散 收尾 --json 2>/dev/null); c=$(vh image -h 2>&1)
  if python3 - "$a" "$b" <<'PY' && grep -q "shot card" <<<"$c"
import json, sys
a, b = json.loads(sys.argv[1]), json.loads(sys.argv[2])
h = a["hits"][0]
ok = h["file"] == "playbook/05-hybrid-genvideo.md" and h["title"].endswith("给生图写镜头卡")
docs = [x for x in b["hits"] if x["kind"] == "doc"]; comps = [x for x in b["hits"] if x["kind"] == "component"]
ok = ok and docs and docs[0]["file"] == "playbook/08-vfx-and-motion-sources.md" and "成片的收尾" in docs[0]["title"] and comps and comps[0]["id"] == "film-finish"
sys.exit(0 if ok else 1)
PY
  then ok "know: 镜头卡 finds playbook/05's shot card, 光晕 色散 收尾 finds playbook/08's finishing pass and film-finish; image gen -h names the shot card"
  else bad "know, the film-craft sections: $(printf '%s' "$a" | head -c 300) | $(printf '%s' "$b" | head -c 300)"; fi
  rm -rf "$t"
}
