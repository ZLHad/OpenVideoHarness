# shellcheck shell=bash

words_checks() {   # bin/vh words (tools/words.py): a report on a script's sentence shapes, never an edit. A made-up project
  # whose SCRIPT.md narration column hits each check on a known line; what is not one (是不是, 要不是, a colon before speech
  # or a quotation, two items with one 顿号, a possessive 的) stays quiet; the project's STYLE.md allows a check by its name
  # and one sentence by quoting it; audio/script.txt is read as spoken (@id, [direction], || English out); English text
  # gets no counts; exit 0 with hits, and nothing in the project is written
  local t
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  if python3 - "$t" "$VH_BASH" <<'PY'
import json, os, re, subprocess, sys
t, sh = sys.argv[1], sys.argv[2]
def w(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w", encoding="utf-8").write(text)
def vh(*args):
    return subprocess.run([sh, "bin/vh", "words", *args], capture_output=True, text=True, encoding="utf-8")
p = os.path.join(t, "p")
w(f"{p}/BRIEF.md", "# BRIEF\n")
w(f"{p}/SCRIPT.md", """# SCRIPT：旁白稿

<!-- 不是注释，而是要跳过的：这一行不算 -->

| # | 段 | 旁白（定稿） | 实测 s |
|---|---|---|---|
| {h1} | {钩子} | {不是模板，而是占位} | {2.9} |
| a1 | 开 | 低轨卫星的真正挑战，不是速度，而是时间。 | 3 |
| a2 | 开 | 答案很简单：频率在变。 | 2 |
| a3 | 承 | 它需要克服延迟、抖动、丢包和功耗。 | 2 |
| a4 | 承 | 它要更快，它要更稳，它要更省。 | 2 |
| a5 | 转 | 一个在过去十年里被无数工程师反复验证过却始终没能真正落地的想法，终于有了回音。 | 4 |
| a6 | 转 | 回音藏在轨道里。 | 2 |
| a7 | 合 | 是不是这样？要不是轨道已知，他说：“算不出来。”工程师说：先算再拨。 | 3 |
| a8 | 合 | 这是我的电脑和他的手机，还有卫星、地面站。 | 3 |
| 03 收尾：一句话 | | | |
""")
before = {f: os.stat(os.path.join(dp, f)).st_mtime_ns for dp, _, fs in os.walk(p) for f in fs}
bad = []
r = vh(p, "--json")
j = None
if r.returncode:
    bad.append(f"exit {r.returncode} with hits: {r.stderr[-300:]}")
else:
    j = json.loads(r.stdout)
if j:
    got = {c["id"]: [h["line"] for h in c["hits"]] for c in j["checks"]}
    want = {"not_but": [8], "colon_verdict": [9], "dun_triple": [10], "triple_parallel": [11], "long_attributive": [12], "chain_link": [13]}
    if got != want:
        bad.append(f"hits by line: {got}, wanted {want}")
    if j["input"] != {"kind": "table", "column": "旁白（定稿）", "units": 8} or j["lang"] != "zh":
        bad.append(f"what it read: {j['input']} {j['lang']}")
    c = next(c for c in j["checks"] if c["id"] == "not_but")
    if c["ratio"] != 3.4 or c["per_1000"] <= 0 or "不是速度，而是" not in c["hits"][0]["text"] or "3.4 times" not in c["reading"]:
        bad.append(f"not_but's record: {c}")
    if not any("metaphor" in x for x in j["not_checked"]):
        bad.append(f"not_checked: {j['not_checked']}")
after = {f: os.stat(os.path.join(dp, f)).st_mtime_ns for dp, _, fs in os.walk(p) for f in fs}
if after != before:
    bad.append("the project changed")
w(f"{p}/STYLE.md", "# STYLE\n\n## 允许的句式\n\n- 不是……而是：立意就是这组反差\n- “它要更快，它要更稳，它要更省”：片尾故意的\n\n## Palette\n\n- 排比\n")
j = json.loads(vh(p, "--json").stdout)
c = {c["id"]: c for c in j["checks"]}
if (c["not_but"]["count"], c["not_but"]["allowed"], c["not_but"]["hits"]) != (0, 1, []) or (c["triple_parallel"]["count"], c["triple_parallel"]["allowed"]) != (0, 1) \
        or c["dun_triple"]["count"] != 1 or len(j["allowed_rules"]) != 2:
    bad.append(f"STYLE.md's 允许的句式 (a name, a quoted sentence; a list under another heading is not one): {[(k, v['count'], v['allowed']) for k, v in c.items()]} {j['allowed_rules']}")
j = json.loads(vh(p, "--json", "--all").stdout)
if [h.get("allowed_by", "").endswith("STYLE.md") for h in next(c for c in j["checks"] if c["id"] == "not_but")["hits"]] != [True]:
    bad.append("--all does not list the allowed hit with where it was allowed")
txt = vh(p).stdout
if "L9  答案很简单：频率在变" not in txt or re.search(r"^\s*L8\s", txt, re.M) or "allowed by the style guide" not in txt or "not checked:" not in txt:   # L8: the line-number column (a temp path may hold "L8")
    bad.append(f"the text report: {txt[:400]!r}")
q = os.path.join(t, "q")   # no SCRIPT.md: what the voice reads
w(f"{q}/audio/script.txt", "# a comment: 不是这个，而是那个\n@speakers A=Kore B=Puck\n@a [轻快，不是指示，而是语气] A: 先看这里。 || not this, but that\n@b 卫星飞过去了。 || 不是英文，而是中文\n@c 与其说是速度，不如说是时间。\n")
j = json.loads(vh(q, "--json").stdout)
got = {c["id"]: [h["line"] for h in c["hits"]] for c in j["checks"] if c["hits"]}
if j["input"]["kind"] != "script" or j["input"]["units"] != 3 or got != {"not_but": [5]}:
    bad.append(f"audio/script.txt as spoken: {j['input']} {got}")
w(f"{t}/en.md", "# Notes\n\nIt is not speed, but time. The answer is simple: the frequency moves.\n")
j = json.loads(vh(f"{t}/en.md", "--json").stdout)
if j["lang"] != "en" or j["checks"] != []:
    bad.append(f"English text: {j['lang']} {j['checks']}")
# the review of the first version, a check each: the narration column first when both are there; every table of a script
# kept a table a chapter; --col with spaces in the header; speakers and @pronounce as tts reads them; colons that are no
# verdict; a quoted sentence allows only what lies inside it; an item with its note after a comma; one it cannot read is said
r2 = os.path.join(t, "r2")
w(f"{r2}/BRIEF.md", "# BRIEF\n")
w(f"{r2}/SCRIPT.md", """# SCRIPT

## 第一章

| # | 旁白（定稿） | 字幕 |
|---|---|---|
| 1 | 时间：晚上八点。地点：老城区。 | 字幕不是这个，而是那个。 |
| 2 | 他回忆：那年冬天很冷。先说结论：快：慢。 | 字幕 |

## 第二章

| # | 旁白 · 中文 | 画面 |
|---|---|---|
| 3 | 它让沟通更高效，让协作更顺畅，让创新更自由。 | x |
| 4 | 他不是医生，他是一个画家。问题不在于速度，在于时间。 | x |
| 5 | 中国科学院上海天文台射电天文研究团队的成员都来了，还有那只盒子。 | x |
| 6 | 盒子里装着延迟、抖动、丢包和功耗。 | x |
""")
j = json.loads(vh(r2, "--json").stdout)
got = {c["id"]: [(h["line"], h["text"]) for h in c["hits"]] for c in j["checks"] if c["hits"]}
want = {"colon_verdict": [(8, "先说结论：快：慢")], "triple_parallel": [(14, "它让沟通更高效，让协作更顺畅，让创新更自由")],
        "not_but": [(15, "不是医生，他是"), (15, "不在于速度，在于")], "dun_triple": [(17, "…装着延迟、抖动、丢包和功耗")], "chain_link": [(17, "盒子")]}
if j["input"] != {"kind": "table", "column": "旁白（定稿） / 旁白 · 中文", "units": 6} or got != want:
    bad.append(f"two tables, the narration column first: {j['input']} {got}")
r = vh(f"{r2}/SCRIPT.md", "--col", "旁白 · 中文", "--json")
if r.returncode or json.loads(r.stdout)["input"]["units"] != 4:
    bad.append(f"--col with spaces in the header: exit {r.returncode} {r.stdout[:200]}")
w(f"{r2}/STYLE.md", "## 允许的句式\n\n- “盒子里”：只放过这一处\n- 排比，片尾故意的\n- 这一条读不懂\n")
j = json.loads(vh(r2, "--json").stdout)
c = {c["id"]: c for c in j["checks"]}
if (c["chain_link"]["allowed"], c["triple_parallel"]["count"], c["triple_parallel"]["allowed"], c["not_but"]["count"]) != (1, 0, 1, 2) \
        or [u["item"] for u in j["allowed_unread"]] != ["这一条读不懂"]:
    bad.append(f"allowances: {[(k, v['count'], v['allowed']) for k, v in c.items()]} unread {j['allowed_unread']}")
w(f"{t}/r3/SCRIPT.md", "| # | 旁白 |\n|---|---|\n| 1 | 我们去了那只盒子。 |\n| 2 | 盒子里没有书。 |\n| 3 | 后来又找到一个盒子。 |\n| 4 | 盒子底下压着信。 |\n")
w(f"{t}/r3/STYLE.md", "## 允许的句式\n\n- “盒子里没有书”\n")
j = json.loads(vh(f"{t}/r3", "--json").stdout)
c = next(c for c in j["checks"] if c["id"] == "chain_link")
if (c["count"], c["allowed"], [h["line"] for h in c["hits"]]) != (1, 1, [6]):
    bad.append(f"a quoted sentence allows only the hit inside it: {c['count']} {c['allowed']} {c['hits']}")
s2 = os.path.join(t, "s2")
w(f"{s2}/audio/script.txt", "@speakers 主持=Kore 嘉宾=Puck\n@pronounce 硖合/(xia2)(he2)\n@a [轻快] 主持：今天聊聊卫星。 || Host: satellites\n@b 嘉宾：[笑] 好啊，聊聊硖合。\n注意：这一句没有说话人，后面很长很长。\n")
j = json.loads(vh(s2, "--json").stdout)
got = {c["id"]: [h["line"] for h in c["hits"]] for c in j["checks"] if c["hits"]}
if j["input"]["units"] != 3 or got:
    bad.append(f"speakers declared in @speakers and @pronounce, as tts reads them: {j['input']} {got}")
j = json.loads(vh(p, "--json").stdout)   # the first project: the long modifier shown to its 的, not into the noun
la = next(c for c in j["checks"] if c["id"] == "long_attributive")["hits"]
if [h["text"] for h in la] != ["在过去十年里被无数工程师反复验证过却始终没能真正落地的…"]:
    bad.append(f"the long modifier's words: {la}")
os.makedirs(os.path.join(t, "empty"))
for args, rc in (([], 2), ([os.path.join(t, "nope.md")], 1), ([f"{p}/BRIEF.md", "--col", "旁白"], 1), ([os.path.join(t, "empty")], 1)):
    r = vh(*args)
    if r.returncode != rc or r.stdout:
        bad.append(f"bin/vh words {' '.join(args)}: exit {r.returncode} (wanted {rc}), stdout {r.stdout[:80]!r}")
print("\n".join(bad))
sys.exit(1 if bad else 0)
PY
  then ok "words: each check on its line of a SCRIPT.md narration column (template rows, comments and a chapter's title row left out), what only looks like one quiet (labels, speech and quotation colons, names before 的); the narration column before the caption one, every table of a script, --col with spaces; STYLE.md's 允许的句式 allows by name (a note after a comma too) and by quoted sentence (only what lies inside it), an item it cannot read is said; audio/script.txt read as tts reads it (@speakers labels, @pronounce); English gets no counts; exit 0 with hits, nothing written; no text exits 1, a usage error 2"
  else bad "bin/vh words"; fi
  rm -rf "$t"
}
