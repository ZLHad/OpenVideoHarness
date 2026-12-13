"""Is gate ① on record? A standard or studio film is not rendered whole, nor checked, before the person has decided its
concept (CLAUDE.md, 关卡; playbook/01-pipeline.md). A guard rail for the agent, not a lock: a part of a film renders
without it (bin/vh render --range), and so does any page that is not the project's own film page.

usage: python3 tools/gatecheck.py <project | a file or folder inside it> [--for render|check] [--film v] [--spec f] [--json f]
       (bin/vh render runs it with --for render before a whole film, bin/vh check before the rest of its checks;
       --film v: the film bin/vh check is checking, --spec f: tools/speccheck.py's record of it, for its length;
       --json f: the result in a file, {state, message, effort, missing, waived, stops}, for bin/vh check's record)

The project is the nearest folder, from the one given upwards, that holds BRIEF.md. With --for render, only the
project's own page is checked: the project folder itself, or a page directly in it (film.html, index.html); a page in a
folder under it (a concept sketch in out/review/, a look-dev variant) is not. The effort is the BRIEF's "- Effort:"
line, else a 默认努力程度 / Effort line in the harness's LOCAL.md, else standard. A quick project, and one without
REVIEW.md (made before the templates had one), is not checked. Published versions require explicit confirmation against the current receipt. Without one, a legacy project is on record when
REVIEW.md has, in a gate ① section ("## 关卡 ① …", "## Gate 1 …", the desk's "## 审阅台反馈 · 关卡 1 · …"; not
    "## 关卡 ① 之前…"), the person's words (a "原话：" / "Verbatim:" line with them, the desk's quoted block under it, or
    quoted words in the section) and a decision: a "定了：…" / "决定：" / "Decided: …" line (bold, numbered or nested too)
    that says something settled (not the template's {…}, an empty "定了：　改了：", "待…", "等…", "未…" or "?"), or one
    left empty with a list right under it, or the older template's ticked "- [x] 通过 / 按意见修改 / 推翻重来";
or when REVIEW.md records the user's own words waiving the gates: "用户授权跳过（YYYY-MM-DD）。原话："…"" ("Waived by the
user (YYYY-MM-DD). Verbatim: "…"") with the words in it, outside code blocks, the reference sections and the 关卡 ② or ③
sections, and without a "范围：" / "Scope:" line right under it that names only gate ② or ③.
For legacy projects the record is REVIEW.md alone: DECISIONS.md's concept row is not asked for (bin/vh status reads the concept from REVIEW.md;
concept_decided() still reads an older project's row, for status). Until 2026-11 the row was asked for too.
Where a film stops is its own (CLAUDE.md, 停在哪): plan_of() reads it for bin/vh status, gate, artifacts and this check.
  - A BRIEF with no "- Stops:" line (a project from before the templates had one): gates ① ② ③, and only gate ① is checked.
  - With the line: gates ① and ③ always; gate ② when the step after the storyboard is expensive for this film (longer than
    90 s by the BRIEF's Output line, however the length is written, or by the film checked; a long explainer, type 10; an Engine line that names Blender,
    Three.js or 3D; a Budget line with money in it, or spend on record), when the line names it ("1, 2, 3"), or when the
    Director line keeps the storyboard or the rhythm for the person. A line that leaves gate ② out of an expensive film does
    not take it out: only the user's own words do (the waiver above, under 关卡 ②, or with a 范围 / Scope line that names it).
    Then, --for check on a film that comes after the storyboard (any whole film, a draft too; not out/animatic*, a sample under
    out/review/ or out/check/, one Manim scene at draft quality, or a part: under half the BRIEF's length), gate ② needs what
    gate ① needs, the person's words and a decision in a gate ② section, or that waiver; a waiver of gate ① alone does not
    reach it. bin/vh gate asks the same before it sends gate ③'s page (tools/gate.py), and gate ① too (not_on_record), and bin/vh status reads it the same way.
Exit: 0 on record, or not checked (the line printed says which) · 1 a record is missing: each missing line is named,
with what to write · 2 not inside a project.
"""
import json, os, re, sys
from pathlib import Path

import video_types

ROOT = Path(__file__).resolve().parent.parent
PLACEHOLDER = re.compile(r"\{[^}]*\}")
GATE1 = re.compile(r"(?:^|·\s*)(?:关卡|Gate)\s*(?:①|1)(?![\d])", re.I)
BEFORE = re.compile(r"(?:关卡|Gate)\s*(?:①|1)\s*(?:之前|以前|前[：:\s])|^before\b|before gate", re.I)
LATER = re.compile(r"(?:^|·\s*)(?:关卡|Gate)\s*(?:[②③]|[23])(?![\d])", re.I)
REFERENCE = re.compile(r"^(授权跳过怎么记|给人看的提示|How to record a waived gate|Notes for the reviewer)", re.I)
LIST = r"(?:[-*]|\d+[.)])"
DECIDED = re.compile(rf"^\s*(?:{LIST}\s+)?(?:\*\*)?(?:定了|决定|Decided)(?:\*\*)?\s*(?:[（(][^）)]*[）)])?\s*(?:\*\*)?\s*[：:]\s*(?:\*\*)?(.*)$", re.I)
BOXES = re.compile(r"^\s*[-*]\s+\[[xX]\]\s*(通过|按意见修改|推翻重来|approved|changes requested|start over)", re.I)
SAID = re.compile(rf"^\s*(?:{LIST}\s+)?(?:\*\*)?(?:原话|Verbatim)[^：:\n]*[：:]\s*(.*)$", re.I)
QUOTE = re.compile(r"[\"“「『]([^\"”」』]{2,})[\"”」』]")
WAIVER = re.compile(r"(?:用户授权跳过|Waived by the user)\s*[（(]\s*(\d{4}-\d{2}-\d{2})\s*[）)][^\n]*?(?:原话|Verbatim)\s*[：:]\s*[\"“「『](.+?)[\"”」』]", re.I)
SCOPE = re.compile(r"^\s*(?:[-*]\s+)?(?:范围|Scope)\s*[：:](.*)$", re.I)
NOT_YET = re.compile(r"^\s*(待|等|未|pending|tbd|undecided|not\b|to be decided|[?？])", re.I)
YES = re.compile(r"^\s*(?:(?:own|review|delegate|agent)\S*\s*[：:，,]?\s*)?(?:已定|定了|选定|改了|通过|decided|chosen|settled|approved)", re.I)
PENDING_LINE = re.compile(r"待定|待确认|待人|等人|等用户|未定|未拍板|(?<![按照纳])推荐|propos|pending|tbd|not decided|[?？]\s*$", re.I)
LABEL = re.compile(rf"^\s*(?:{LIST}\s+)?(?:\*\*)?(?:页面|Page|我的理解|理解|agent|下一步|Next|改了|Changed|"
                   r"(?:策略复核|策略\s*Critic|Strategy\s+(?:review|critic))(?:\*\*)?(?:\s*[（(][^）)]*[）)])?(?:\*\*)?\s*[：:·])", re.I)   # other fields in a review record


def strip_comments(text):
    return re.sub(r"<!--.*?-->", "", text, flags=re.S)


def read(f):
    return f.read_text(encoding="utf-8", errors="replace")


def sections(text):
    """[(title, [(line, inside a code block)])] of the '## ' sections."""
    out, title, buf, fence = [], "", [], None
    for line in text.split("\n"):
        s = line.strip()
        m = re.match(r"(`{3,}|~{3,})", s)
        if fence:
            if s.startswith(fence) and not s[len(fence):].strip():
                fence = None
            buf.append((line, True)); continue
        if m:
            fence = m.group(1); buf.append((line, True)); continue
        if line.startswith("## "):
            out.append((title, buf)); title, buf = line[3:].strip(), []
        else:
            buf.append((line, False))
    out.append((title, buf))
    return out


def says(s):
    """Something settled: besides placeholders, field labels, spaces and punctuation, and not 待… / 等… / 未… / ?."""
    s = PLACEHOLDER.sub("", s)
    s = re.sub(r"(改了|Changed)\s*[：:]", "", s, flags=re.I)
    if NOT_YET.match(s.strip(" \t　*`")):
        return False
    return bool(re.sub(r"[\s　*`…。，、；：:;,.\-—?？!！]+", "", s))


def local_md():
    """The harness's LOCAL.md (this machine's defaults), or the file OVH_LOCAL_MD names (tests use one of their own)."""
    return Path(os.environ.get("OVH_LOCAL_MD") or ROOT / "LOCAL.md")


def effort_of(project):
    for f, pat in ((project / "BRIEF.md", r"^\s*[-*]\s*(?:\*\*)?Effort(?:\*\*)?\s*[:：]\s*\**\s*(quick|standard|studio)\b"),
                   (local_md(), r"^\s*[-*]?\s*(?:\*\*)?(?:default\s+effort|effort|默认努力程度|努力程度|默认档位|档位)(?:\*\*)?\s*[:：]\s*\**\s*(quick|standard|studio)\b")):
        try:
            m = re.search(pat, strip_comments(read(f)), re.I | re.M)
        except OSError:
            continue
        if m:
            return m.group(1).lower(), ("BRIEF" if f.name == "BRIEF.md" else "LOCAL.md")
    return "standard", "the default"


def record(lines):
    """(decided, the person's words there) in one REVIEW.md section's [(line, inside a code block)]."""
    decided = said = False
    label_indent = None
    for i, (line, code) in enumerate(lines):
        if code:
            continue
        expanded = line.expandtabs(4)
        indent = len(expanded) - len(expanded.lstrip(" "))
        if line.strip() and label_indent is not None and indent <= label_indent:
            label_indent = None
        m = SAID.match(line)
        if m:
            label_indent = None
            if says(m.group(1).strip("\"“”「」『』")):
                said = True
            else:   # the words under it: a code block (the desk writes one) or a > quote
                for nxt, ncode in lines[i + 1:]:
                    if not nxt.strip() or re.match(r"^\s*(`{3,}|~{3,})", nxt):
                        continue
                    if ncode or nxt.lstrip().startswith(">"):
                        said = said or says(nxt.lstrip(" >"))
                    break
        elif DECIDED.match(line):
            label_indent = None
        elif LABEL.match(line):
            label_indent = indent
        elif label_indent is None and any(says(q) for q in QUOTE.findall(line)):
            said = True   # the person's words quoted in the section ("- 10-08（看完第一版）：“…”"), not in a decision line
        if BOXES.match(line):
            decided = True; continue
        m = DECIDED.match(line)
        if not m:
            continue
        if says(m.group(1)):
            decided = True; continue
        if PLACEHOLDER.search(m.group(1)):
            continue   # the template's "定了：{…}" left as it is: nothing listed under it counts either
        for nxt, ncode in lines[i + 1:]:   # "定了：" with the decisions listed under it
            if not nxt.strip():
                continue
            lm = re.match(rf"^\s*{LIST}\s+(.*)$", nxt)
            if ncode or not lm or LABEL.match(nxt) or SAID.match(nxt) or DECIDED.match(nxt):
                break   # another field of the record ("- 改了：…", "- 原话：…"), not a decision under 定了
            if says(lm.group(1)):
                decided = True
                break
    return decided, said


def gate1(review):
    """(decided, the person's words there) over REVIEW.md's gate ① sections."""
    decided = said = False
    for title, lines in sections(review)[1:]:
        if not GATE1.search(title) or BEFORE.search(title):
            continue
        d, s = record(lines)
        decided, said = decided or d, said or s
    return decided, said


# ---- every stop and every page, for bin/vh status (tools/status.py); gate ① above is the same rule ----
CIRCLED = dict(zip("123456789", "①②③④⑤⑥⑦⑧⑨"))


def stop_of(page_id):
    """The stop a review page belongs to, from its name: 1, 2, 3, E0–E5 (2b → 2, e3 → E3); None for another name."""
    m = re.fullmatch(r"(E\d|\d)([A-Za-z]*)", page_id or "", re.I)
    return m.group(1).upper() if m else None


def stop_titles(stop):
    """(the title of a stop's REVIEW.md sections, the title of one that only comes before the stop), as regexes."""
    if stop == "1":
        return GATE1, BEFORE
    if stop.isdigit():
        c = CIRCLED.get(stop, stop)
        return (re.compile(rf"(?:^|·\s*)(?:关卡|Gate)\s*(?:{c}|{stop})(?![\d])", re.I),
                re.compile(rf"(?:关卡|Gate)\s*(?:{c}|{stop})\s*(?:之前|以前|前[：:\s])|before gate\s*{stop}", re.I))
    return re.compile(rf"(?:^|·\s*)(?:(?:关卡|Gate|检查点|Checkpoint)\s*)?{stop}(?![\d])", re.I), re.compile(r"(?!)")


def stop_sections(review, stop):
    """REVIEW.md's sections about a stop: [(title, lines)]."""
    it, before = stop_titles(stop)
    return [(t, ls) for t, ls in sections(review)[1:] if it.search(t) and not before.search(t) and not REFERENCE.match(t)]


def page_sections(review, page_id):
    """REVIEW.md's sections about one review page: the desk's (its title names the page) and those whose lines name
    out/review/gate-<id>.html or .json."""
    t_re = re.compile(rf"(?:^|·\s*)(?:关卡|Gate)\s*{re.escape(page_id)}\s*(?:·|$)", re.I)
    f_re = re.compile(rf"gate-{re.escape(page_id)}\.(?:html|json)\b", re.I)
    return [(t, ls) for t, ls in sections(review)[1:] if not REFERENCE.match(t)
            and (t_re.search(t) or any(f_re.search(x) for x, c in ls if not c))]


def waived_stop(review, stop):
    """The date of the user's own words waiving this stop, else None. Gate ①: waiver() above. Another stop: a waiver in its
    own section, one whose 范围 / Scope line names it or all of them, or one with no scope outside every stop's section."""
    if stop == "1":
        return waiver(review)
    it, _ = stop_titles(stop)
    c = CIRCLED.get(stop, stop)
    named = re.compile(rf"{c}|(?:关卡|gate|检查点|checkpoint)\s*{stop}(?![\d])", re.I) if stop.isdigit() else re.compile(rf"{stop}(?![\d])", re.I)
    any_stop = re.compile(r"(?:^|·\s*)(?:关卡|Gate|检查点|Checkpoint)\s*(?:[①②③]|\d|E\d)", re.I)
    for title, lines in sections(review)[1:]:
        if REFERENCE.match(title):
            continue
        own = bool(it.search(title))
        plain = [line for line, code in lines if not code]
        for i, line in enumerate(plain):
            m = WAIVER.search(line)
            if not m or not says(m.group(2)):
                continue
            scope = next((SCOPE.match(x).group(1) for x in plain[i + 1:i + 5] if SCOPE.match(x)), "")
            if scope and (named.search(scope) or re.search(r"全部|所有|\ball\b", scope, re.I)):
                return m.group(1)
            if not scope and (own or not any_stop.search(title)):
                return m.group(1)
    return None


def waiver(review):
    for title, lines in sections(review)[1:]:
        if LATER.search(title) or REFERENCE.match(title):
            continue
        plain = [line for line, code in lines if not code]
        for i, line in enumerate(plain):
            m = WAIVER.search(line)
            if not m or not says(m.group(2)):
                continue
            scope = next((SCOPE.match(x).group(1) for x in plain[i + 1:i + 5] if SCOPE.match(x)), "")
            if scope and re.search(r"[②③]|关卡\s*[23]|gate\s*[23]", scope, re.I) and not re.search(r"①|关卡\s*1|gate\s*1|全部|所有|\ball\b", scope, re.I):
                continue   # a waiver of the later gates only
            return m.group(1)
    return None


def row_decided(dec, word):
    """Does DECISIONS.md's table have a row for this decision (its first cell matches the regex word) whose 状态 / status
    column says it is decided?"""
    text = strip_comments(dec)
    cells = lambda x: [c.strip() for c in x.strip().strip("|").split("|")]   # noqa: E731
    for _title, lines in sections(text):
        k = 0
        while k < len(lines):   # tables: a header, a separator, rows; the status column found by its header
            line, code = lines[k]
            if code or not line.strip().startswith("|") or k + 1 >= len(lines) or not re.match(r"^\s*\|?\s*:?-{2,}", lines[k + 1][0]):
                k += 1; continue
            head = cells(line)
            st = next((j for j, h in enumerate(head) if re.match(r"(状态|status)", h, re.I)), None)
            k += 2
            while k < len(lines) and lines[k][0].strip().startswith("|") and not lines[k][1]:
                c = cells(lines[k][0])
                k += 1
                if st is None or st >= len(c) or "~~" in c[0] or not re.search(word, c[0], re.I):
                    continue
                status = PLACEHOLDER.sub("", re.sub(r"~~.*?~~", "", c[st])).strip()
                status = re.sub(r"^(?:[（(][^）)]*[）)]\s*)+", "", status.replace("**", "").strip("`* "))   # a leading note, "（作废）已定：B"
                if YES.match(status) and not NOT_YET.match(status):
                    return True
    return False


def gate1_words(review):
    """What gate ① settled, in REVIEW.md's words: the last 定了 / Decided line of its gate ① sections that says something (what
    comes before 改了 on it), or the list under an empty one, or an older template's ticked box; None when there is none.
    bin/vh status gives it as record.concept: the line as written ("通过" when that is all it says), not a reading of it."""
    last = None
    for title, lines in sections(review)[1:]:
        if not GATE1.search(title) or BEFORE.search(title):
            continue
        for i, (line, code) in enumerate(lines):
            if code:
                continue
            b = BOXES.match(line)
            if b:
                last = b.group(1); continue
            m = DECIDED.match(line)
            if not m or PLACEHOLDER.search(m.group(1)):
                continue   # the template's "定了：{…}": nothing under it counts either (as record() reads it)
            v = re.split(r"[\s　]+(?:改了|Changed)\s*[：:]", m.group(1))[0].strip(" \t　*`")
            if says(v):
                last = v; continue
            items = []
            for nxt, ncode in lines[i + 1:]:
                if not nxt.strip():
                    continue
                lm = re.match(rf"^\s*{LIST}\s+(.*)$", nxt)
                if ncode or not lm or LABEL.match(nxt) or SAID.match(nxt) or DECIDED.match(nxt):
                    break
                items.append(lm.group(1).strip())
            if any(says(x) for x in items):
                last = "；".join(x for x in items if says(x))
    return last


def concept_decided(dec):
    if row_decided(dec, r"concept|立意"):
        return True
    for _title, lines in sections(strip_comments(dec)):
        for line, code in lines:   # agent 定的事: - 2026-10-06 concept · …, not struck, not pending
            m = re.match(r"^\s*-\s+(\d{4}-\d{2}-\d{2})\s+(?:concept|立意)\b[^·\n]*·(.*)$", line, re.I)
            if m and not code and not PENDING_LINE.search(m.group(2).split(" — ")[0]):
                return True
    return False


# ---- where a film stops (CLAUDE.md, 停在哪; playbook/01-pipeline.md, 人工关卡): its plan, for status, gate, artifacts and main() ----
SHORT = 90   # seconds: up to this long, with nothing expensive after the storyboard, the storyboard is shown on the draft's page
# what a Director line can keep for the person (x=own), and the stop where playbook/01's 导演模式 table first has each
OWN_STOP = {"concept": "1", "spec": "1", "outline": "1", "style": "1", "hook": "1", "character": "E0", "theme": "E0", "voice": "E1", "script": "E1",
            "storyboard": "2", "rhythm": "2", "packaging": "3"}
HEAVY_3D = re.compile(r"blender|three\.?js|\bthree\b|\b3d\b|webgl|path[- ]?trac", re.I)
MANIM_FINAL = re.compile(r"(1080|1440|1920|2160|3840)p")   # media/videos/<scene>/1080p30: the folder is named by the height, so 1920p30 is a vertical 1080p
FAILED_FILM = re.compile(r"\.failed(-\d+)?$", re.I)        # a film bin/vh patch kept because a check failed (tools/proxy.py's is_failed)
WHY = {"long": ("片子长（约 {n} 秒）", "it is long (about {n} s)"), "3d": ("3D 渲染重", "its 3D render is heavy"),
       "video_type": ("这类片子单独审分镜", "this video type calls for a storyboard review"),
       "budget": ("有付费调用", "it has paid calls"), "spent": ("有付费调用", "it has paid calls")}


def brief_line(project, key):
    """A Spec line of the BRIEF ("- Stops: 1, 3") without its comment; None when the BRIEF has no such line."""
    try:
        text = strip_comments(read(Path(project) / "BRIEF.md"))
    except OSError:
        return None
    m = re.search(rf"(?mi)^[ \t]*[-*][ \t]*(?:\*\*)?{key}(?:\*\*)?[ \t]*[:：][ \t]*(.*)$", text)   # (- stops: 1, 3 is the line too)
    return m.group(1).strip().strip("*`").strip() if m else None


def director_stops(director_line):
    """The checkpoints a Director line asks for: stop=E3, stop=E1,E3, and every stop= on the line (stop=E1, stop=E3)."""
    return {s.upper() for grp in re.findall(r"\bstop\s*=\s*(E[0-9](?![0-9])(?:\s*[,，]?\s*E[0-9](?![0-9]))*)", director_line or "", re.I)
            for s in re.findall(r"E[0-9]", grp, re.I)}


def director_own(director_line):
    """What a Director line keeps for the person, {thing: its stop} (None for a word playbook/01 does not name): voice=own, and
    rest=own for everything the line does not name."""
    said = {k.lower(): v.lower() for k, v in re.findall(r"(\w+)\s*=\s*(\w+)", director_line or "")}
    own = [k for k, v in said.items() if v == "own" and k != "rest"]
    if said.get("rest") == "own":
        own += [k for k in OWN_STOP if k not in said]
    return {k: OWN_STOP.get(k) for k in own}


def named_stops(line):
    """The stops a Stops line names: {"1", "2", "3", "E3"} ("1, 3", "①③", "1, E3, 3"; "1-3", "all", "每步都看": the three gates;
    a checkpoint is one of E0–E5); None for default, an empty line, the template's {…} or words that name no stop."""
    v = PLACEHOLDER.sub("", line or "").strip()
    if not v or re.match(r"(default|默认)", v, re.I):
        return None
    points = {m.upper() for m in re.findall(r"(?<![A-Za-z\d])E[0-5](?!\d)", v, re.I)}   # E0–E5: the checkpoints there are
    if re.search(r"\ball\b|every|每步|每一步|全部", v, re.I):
        return {"1", "2", "3"} | points
    rest = re.sub(r"E\d+", " ", v, flags=re.I)
    out = points | {str("①②③".index(c) + 1) for c in rest if c in "①②③"} | set(re.findall(r"(?<!\d)[123](?!\d)", rest))
    for a, b in re.findall(r"(?<!\d)([123①②③])\s*(?:[-–—~～]|到|至|to)\s*([123①②③])(?!\d)", rest):   # 1-3, ①–③: every gate between
        lo, hi = sorted(int(x) if x in "123" else "①②③".index(x) + 1 for x in (a, b))
        out |= {str(n) for n in range(lo, hi + 1)}
    return out or None


ZH_NUM = "零一二两三四五六七八九十半"
LENGTH = re.compile(r"(?<![\d.])(\d+(?:\.\d+)?|[" + ZH_NUM + r"]+)\s*"
                    r"(hours?|hrs?|h|小时|minutes?|mins?|m|分钟|分(?=\s*[\d" + ZH_NUM + r"])|seconds?|secs?|s|秒)(?![A-Za-z])", re.I)
CLOCK = re.compile(r"(?<![\d:.x×])(\d{1,3}):([0-5]\d)(?::([0-5]\d))?(?![\d:])")
ASPECTS = {"9:16", "16:10"}   # a frame's shape, not a length


def _number(word):
    """'90', '1.5', '两', '十五', '半' as a number; None for what is none."""
    if word[0].isdigit():
        return float(word)
    if word == "半":
        return 0.5
    d = {c: i for i, c in enumerate("零一二三四五六七八九")}
    d["两"] = 2
    if "半" in word:
        return None
    if "十" in word:   # 十, 十五, 二十, 三十七
        a, _, b = word.partition("十")
        if (a and a not in d) or (b and b not in d):
            return None
        return float((d[a] if a else 1) * 10 + (d[b] if b else 0))
    return float(d[word]) if word in d else None


def _scan_seconds(output_line):
    o = (output_line or "").replace("{", " ").replace("}", " ")
    found, run, last_end, last_rank = [], 0.0, None, None
    for m in LENGTH.finditer(o):
        n, u = _number(m.group(1)), m.group(2).lower()
        if n is None or (m.start() and o[m.start() - 1].isascii() and o[m.start() - 1].isalpha() and m.start() != last_end):
            continue   # (a number that is the tail of a word, "mp4 s", is no length; one right after a unit, "2m30s", is)
        rank = 3 if u[0] == "h" or u == "小时" else 2 if u[0] == "m" or u[0] == "分" else 1
        secs = n * (3600, 60, 1)[3 - rank]
        if last_end is not None and not o[last_end:m.start()].strip() and rank < last_rank:   # 2m30s, 1 min 40 s: one length
            run += secs
        else:
            found.append(run)
            run = secs
        last_end, last_rank = m.end(), rank
    found.append(run)
    for m in CLOCK.finditer(o):
        if m.group(0) in ASPECTS:
            continue
        a, b, c = int(m.group(1)), int(m.group(2)), m.group(3)
        found.append(a * 3600 + b * 60 + int(c) if c else a * 60 + b)
    return max(found) if max(found) > 0 else None


def film_seconds(output_line):
    """The length an Output line gives, in seconds, however it is written: "exactly 45s", "{60–90}s" (its longer end), "12 min",
    "3 minutes", "100 sec", "2m30s" and "1 min 40 s" (added up), "1:30", "两分钟"; None when it gives none yet.
    Parenthetical notes (e.g. a wall-clock edit time like "23:42 改稿") are ignored when the main text already states a length."""
    o = output_line or ""
    main = re.sub(r"\([^)]*\)|（[^）]*）", " ", o)
    return _scan_seconds(main) or _scan_seconds(o)


def _type_cost(kind):
    if not kind or not kind["requires_gate2"]:
        return None
    reason = kind["gate2_reason"]
    if reason:
        return {"code": f"type{kind['num']}", "say": reason["say"]}
    return {"code": "video_type", "say": f"{kind['full_name']} calls for a storyboard review"}


def costly(project, seconds=None):
    """Why the step after the storyboard is expensive for this film, as its files say it: [{"code", "say"}], [] for a short film
    with nothing paid. seconds: the length of the film being checked, when that is known (the BRIEF may not say one yet)."""
    project, why = Path(project), []
    secs = max(film_seconds(brief_line(project, "Output")) or 0, seconds or 0)
    if secs > SHORT:
        why.append({"code": "long", "say": f"{secs:g} s long (over {SHORT} s)", "n": round(secs)})
    type_cost = _type_cost(video_types.from_brief(project))
    if type_cost:
        why.append(type_cost)
    engine = PLACEHOLDER.sub("", brief_line(project, "Engine") or "")
    if HEAVY_3D.search(engine):
        why.append({"code": "3d", "say": f"a 3D render (Engine: {engine[:40]})"})
    # money: the film's own Budget line (a default in LOCAL.md is this machine's, not a plan to pay for this film), or spend on
    # record (tools/assets/budget.py). A line that module cannot read as an amount, or the module not loading, is read here by
    # its digits: a budget that cannot be read is not "nothing paid"
    line = PLACEHOLDER.sub("", brief_line(project, "Budget") or "").strip()
    try:
        from assets import budget
        b = budget.parse(line)
        paid = bool(b) and (b["unlimited"] or any(v > 0 for v in b["amounts"].values()) or bool(b["error"]))
        spent = any(v > 0 for v in budget.spent(project).values())
    except Exception:
        paid = bool(re.search(r"[1-9]|不限|unlimited|no limit", line, re.I)) and not re.match(r"(default|默认)", line, re.I)
        spent = (project / "assets" / "spend.jsonl").is_file() and (project / "assets" / "spend.jsonl").stat().st_size > 0
    if paid:
        why.append({"code": "budget", "say": "paid calls are budgeted (the BRIEF's Budget line)"})
    elif spent:
        why.append({"code": "spent", "say": "paid calls on record (assets/spend.jsonl)"})
    return why


def plan_of(project, seconds=None):
    """Where this film stops for the person: {"gates": the gates in order, "checkpoints": the E-stops asked for, "line": the
    BRIEF's Stops line (None: the BRIEF has none, a project from before it did), "named": what the line names (None: default),
    "costly": costly(), "kept": the gates the line leaves out and the film keeps, "quick"}. Quick waives human review."""
    project = Path(project)
    line, director = brief_line(project, "Stops"), brief_line(project, "Director")
    named = named_stops(line)
    own = {v for v in director_own(director).values() if v}   # (what it keeps at a checkpoint is bin/vh status's to follow: settled or not)
    points = sorted(director_stops(director) | {s for s in (named or ()) if s.startswith("E")})
    out = {"gates": [], "checkpoints": points, "line": line, "named": sorted(named) if named else None, "costly": [], "kept": [],
           "quick": effort_of(project)[0] == "quick"}
    if out["quick"]:
        kind = video_types.from_brief(project)
        # A pack can list its storyboard stop while quick still waives it in all Core checks.
        if kind and kind["layer"] != "builtin" and (reason := _type_cost(kind)):
            out["gates"] = ["2"]
            out["costly"] = [reason]
        return out
    if line is None:
        out["gates"] = ["1", "2", "3"]
        return out
    out["costly"] = costly(project, seconds)
    gates = {"1", "3"}
    if out["costly"] or "2" in own or (named and "2" in named):
        gates.add("2")
    if named:
        out["kept"] = sorted(g for g in gates if g not in named and (g != "2" or out["costly"]))
    out["gates"] = sorted(gates)
    return out


def plan_note(plan):
    """One line about a plan, for bin/vh status and the tools' messages."""
    if plan["quick"]:
        note = "Effort quick: the type's gate ② is skipped" if "2" in plan["gates"] else "Effort quick: no gates"
        return note + (f"; {', '.join(plan['checkpoints'])} asked for" if plan["checkpoints"] else "")
    marks = " ".join(CIRCLED[g] for g in plan["gates"]) + "".join(f" {c}" for c in plan["checkpoints"])
    if plan["line"] is None:
        return f"{marks} (the BRIEF has no Stops line: the three gates)"
    why = "; ".join(c["say"] for c in plan["costly"])
    if "2" in plan["gates"]:
        tail = why or ("the Stops line names it" if plan["named"] and "2" in plan["named"] else "the Director line keeps the storyboard for the person")
        if "2" in plan["kept"]:
            tail += "; the Stops line leaves gate ② out, and only the user's own words take a stop away (REVIEW.md)"
        return f"{marks} (gate ②: {tail})"
    return f"{marks} (a short film with nothing expensive after the storyboard: the storyboard is shown on gate ③'s page)"


def plan_words(plan, lang, title=lambda g: g):
    """What the person is told at the first stop: where this film stops, and that one sentence adds or takes away a stop.
    title: a checkpoint's name in the page's language, as a person reads it (tools/review.py's gate_name)."""
    zh = lang != "en"
    words = dict(WHY)
    for kind in video_types.core_types():
        reason = kind["gate2_reason"]
        if reason:
            words[f"type{kind['num']}"] = reason["zh"], reason["en"]
    why = list(dict.fromkeys(words[c["code"]][0 if zh else 1].format(n=c.get("n", "")) for c in plan["costly"] if c["code"] in words))
    extra = [title(c) for c in plan["checkpoints"]]
    if not plan["quick"] and "2" in plan["gates"]:
        s = ("这支片子我打算停三次：这一次（立意）、分镜、初版" + (f"；分镜单独停，因为{'、'.join(why)}" if why else "") + "。") if zh else \
            ("I plan to stop three times on this film: now (the concept), at the storyboard, and at the first draft"
             + (f"; the storyboard is a stop of its own because {' and '.join(why)}" if why else "") + ".")
    else:
        s = "这支片子我打算停两次：这一次（立意）和初版；分镜不单独停，跟初版放在同一页给你看。" if zh else \
            "I plan to stop twice on this film: now (the concept) and at the first draft; the storyboard comes on the draft's page, not as a stop of its own."
    if extra:
        s += (f"另外在{'、'.join(extra)}也停。" if zh else f" Also at {', '.join(extra)}.")
    return s + ("想多看一步或少看一步，回我一句就行。" if zh else " Tell me in a sentence if you want to see more, or less.")


def stop_record(review, stop):
    """(decided, the person's words there) over a stop's sections of REVIEW.md, as gate1() reads gate ①'s."""
    if stop == "1":
        return gate1(review)
    decided = said = False
    for _, ls in stop_sections(review, stop):
        d, w = record(ls)
        decided, said = decided or d, said or w
    return decided, said


def stop_on_record(review, stop):
    """Is a stop behind the film: the person's words and a decision for it on record (a "原话：" line or quoted words, and
    "定了：…", in its sections: what gate ① is asked for), or the user's own words waiving it. → "decided", "waived" or None.
    A decision with no words of the person's is not a record: an agent can write that line alone."""
    if waived_stop(review, stop):
        return "waived"
    return "decided" if all(stop_record(review, stop)) else None


def asks_gate2(path, seconds=None, planned=None):
    """Is a checked film (its path from the project) one that comes after the storyboard, so that gate ② should be behind it: a
    whole film, a draft too. Not an animatic (out/animatic*: what gate ② shows), a sketch or sample under out/review/ or
    out/check/, a proxy, a kept version or cache, a film a failed patch left, one scene of Manim's at draft quality, or a part:
    under half the length the BRIEF gives (seconds: the film's measured length, planned: the BRIEF's)."""
    parts = Path(path).parts
    if not parts or parts[0] == ".." or FAILED_FILM.search(Path(parts[-1]).stem) or parts[-1].lower().startswith("animatic"):
        return False
    if parts[0] == "out" and len(parts) > 2 and parts[1] in ("review", "check", "proxy", "versions", "frames", "cache"):
        return False
    if parts[:2] == ("media", "videos"):
        return len(parts) > 2 and bool(MANIM_FINAL.match(parts[-2]))
    return not (seconds and planned and seconds < planned / 2)


def current_plan(project, review, records=None):
    """A published version supersedes legacy free-form decisions, except for an explicit waiver."""
    if waiver(review):
        return None
    import plan_review
    return plan_review.state(Path(project), records, review)


def not_on_record(project, before):
    """The gates of this film's plan before a stop ("3": gate ①, and gate ② when the plan has it) that are not behind it yet:
    [gate]. [] for a quick film and a project with no REVIEW.md. Gate ① by main()'s own rule (the person's words and a decision,
    or the user's waiver), with or without a Stops line; gate ② only with one (a BRIEF from before the line is held to gate ① alone)."""
    project = Path(project)
    plan = plan_of(project)
    if plan["quick"]:
        return []
    exists = (project / "REVIEW.md").is_file()
    review = strip_comments(read(project / "REVIEW.md")) if exists else ""
    active = current_plan(project, review)
    if not exists and not active:
        return []
    settled = (exists and active["state"] == "approved") if active else stop_on_record(review, "1")
    out = [] if before <= "1" or settled else ["1"]
    if plan["line"] is not None:
        out += [g for g in plan["gates"] if "1" < g < before and not stop_on_record(review, g)]
    return out


def is_final(path):
    """A film (its path from the project) that counts as the delivery: out/final*, out/final/…, a file directly in media/, or
    Manim's render at 1080p or more; not its drafts (480p15, 720p30), and not a film a failed patch left."""
    parts = Path(path).parts
    if not parts or FAILED_FILM.search(Path(parts[-1]).stem):
        return False
    if parts[:2] == ("media", "videos"):   # Manim's tree: the folder says the quality, whatever the scene is called
        return len(parts) > 1 and bool(MANIM_FINAL.match(parts[-2]))
    return parts[-1].lower().startswith("final") or "final" in parts[:-1] or (len(parts) > 1 and parts[-2] == "media")


def project_of(p):
    p = p.resolve()
    for d in [p] + list(p.parents):
        if d.is_dir() and (d / "BRIEF.md").is_file():
            return d
    return None


def main():
    args, it, mode, jpath, film, spec = [], iter(sys.argv[1:]), "check", None, None, None
    for a in it:
        if a == "--for": mode = next(it, "check")
        elif a.startswith("--for="): mode = a.split("=", 1)[1]
        elif a == "--json": jpath = next(it, None)   # the result as JSON in a file, for bin/vh check's record
        elif a == "--film": film = next(it, None)    # the film bin/vh check is checking
        elif a == "--spec": spec = next(it, None)    # tools/speccheck.py's record of it: its measured length
        else: args.append(a)
    if len(args) != 1:
        print("usage: python3 tools/gatecheck.py <project | a file inside it> [--for render|check] [--film v] [--spec f] [--json f]", file=sys.stderr); sys.exit(2)

    def done(code, state, line, **extra):
        if jpath:
            try:
                Path(jpath).write_text(json.dumps(dict(state=state, message=line.split("\n")[0], **extra), ensure_ascii=False), encoding="utf-8")
            except OSError as e:
                print(f"gatecheck: could not write {jpath} ({e.strerror or e})", file=sys.stderr)
        print(line)
        sys.exit(code)
    given = Path(args[0])
    proj = project_of(given)
    if not proj:
        done(2, "not checked", f"gate record: {args[0]} is not inside a project (no BRIEF.md above it): not checked")
    if mode == "render":   # only the project's own film page: a sketch or a look-dev page in a folder under it renders freely
        where = given.resolve() if given.is_dir() else given.resolve().parent
        if where != proj:
            done(0, "not checked", f"gate record: {args[0]} is not the project's own page (a sketch or look-dev page): not checked")
    effort, src = effort_of(proj)
    review_f = proj / "REVIEW.md"
    if effort == "quick":
        done(0, "no gates", f"gate record: Effort quick ({src}): no gates to record", effort=effort)
    review = strip_comments(read(review_f)) if review_f.is_file() else ""
    active = current_plan(proj, review)
    if active and (active["state"] != "approved" or not review_f.is_file()):
        message = f"gate record: the current plan (round {active['round']}) needs explicit confirmation in Studio or with bin/vh gate --confirm before making the whole film"
        done(1, "missing", message, effort=effort, missing=[message])
    if not review_f.is_file():
        done(0, "not checked", "gate record: no REVIEW.md (a project from before the templates had one): not checked", effort=effort)
    w = waiver(review)
    missing = []
    if not w and not active:
        decided, said = gate1(review)
        if not said:
            missing.append('REVIEW.md: under "## 关卡 ① 立意和大纲", the person\'s words: "- 原话：“…”" (verbatim, as they wrote them)')
        if not decided:
            missing.append('REVIEW.md: under "## 关卡 ① 立意和大纲", the decision: "- 定了：…" (which concept card, and what else was settled)')
    if not missing:
        # gate ②, for a film whose plan has it (a BRIEF with a Stops line): asked of every film that comes after the storyboard,
        # whatever became of gate ① (a waiver of gate ① is gate ①'s: waived_stop says whether it reaches gate ②, as bin/vh gate
        # and status read it)
        seconds = None
        try:
            seconds = float(json.loads(Path(spec).read_text(encoding="utf-8"))["measured"]["duration"]) if spec else None
        except (OSError, ValueError, KeyError, TypeError):
            pass
        plan = plan_of(proj, seconds)
        stops = {"gates": plan["gates"], "checkpoints": plan["checkpoints"]}
        after_board = False
        if film:
            try:
                after_board = asks_gate2(Path(os.path.relpath(Path(film).resolve(), proj)), seconds, film_seconds(brief_line(proj, "Output")))
            except ValueError:
                pass
        if mode == "check" and after_board and plan["line"] is not None and "2" in plan["gates"] and not stop_on_record(review, "2"):
            why = "; ".join(c["say"] for c in plan["costly"]) or "the BRIEF's Stops or Director line asks for it"
            d2, s2 = stop_record(review, "2")
            miss = ([] if s2 else ['REVIEW.md: under "## 关卡 ② 分镜", the person\'s words: "- 原话：“…”" (verbatim, once they have seen the storyboard: bin/vh gate <project> 2)']) \
                + ([] if d2 else ['REVIEW.md: under "## 关卡 ② 分镜", the decision: "- 定了：…"'])
            done(1, "missing", "\n".join([f"gate record: a {effort} project ({src}) with no record of gate ② — this film's storyboard is the person's to see before the film is made ({why}):"]
                                          + [f"    {m}" for m in miss]
                                          + ['    or, if the user said in chat to skip it, their words there: "- 用户授权跳过（YYYY-MM-DD）。原话：“…”" (templates/REVIEW.md)',
                                             "    (an animatic is not held to this: out/animatic.mp4; nor a sample under out/review/, nor a part of the film)"]),
                 effort=effort, missing=miss, stops=stops)
        if w:
            done(0, "waived", f"gate record: {effort} ({src}), the gates waived in the user's own words ({w}, REVIEW.md)", effort=effort, waived=w, stops=stops)
        if active:
            done(0, "on record", f"gate record: plan {active['round']} confirmed in Studio", effort=effort, stops=stops)
        done(0, "on record", f"gate record: {effort} ({src}), gate ① decided in the person's words (REVIEW.md)", effort=effort, stops=stops)
    done(1, "missing", "\n".join([f"gate record: a {effort} project ({src}) with no record of gate ① — the person decides the concept before the film is made whole:"]
                                  + [f"    {m}" for m in missing]
                                  + ['    or, if the user said in chat to skip the reviews, their words: "- 用户授权跳过（YYYY-MM-DD）。原话：“…”" (templates/REVIEW.md)']),
         effort=effort, missing=missing)


if __name__ == "__main__":
    main()
