"""How much an agent reads for a film, by effort level and video type, following CLAUDE.md's routing.

usage (from the repo root): python3 tools/readpath.py [--json]

Counts characters (Python's len of the text), not tokens. It estimates what the routing asks an agent to read, not what
an agent actually opened. Every level counts the same base: CLAUDE.md, §4 of playbook/03 (the text-size floor, kept at
every level), templates/TASTE_CHECKLIST.md (hard rule 4) and the engine docs (below). On top of it:
  quick     playbook/quick.md and what its steps name: the type doc's 工作流, 禁止 and Prompt 增量块 sections,
            playbook/12 §3 and §7, playbook/02's 手机测试 section, and what bin/vh effort quick prints
  start     what a standard film reads to get started: the type doc's 引擎, 工作流 and 禁止 (13: all of it, it is short; a pack's: all of it), playbook/01's 总表 and
            规格 (its start up to 努力程度), what bin/vh effort standard prints (its column of 01's effort table, the review
            caps and the floors), and playbook/12. The rest, playbook/02 included, comes at the stop that needs it
            (bin/vh status, next:). Not playbook/04-audio.md: a film with sound reads that before it starts too (+sound counts it)
  standard  all of that, the rest of the type doc, and each section of playbook/01 and 02 a stop can name (tools/status.py's READS, each
            once): what is read by the first draft, as an upper bound, since some of those are read only by a long film or
            a studio one. Sections no stop names are not counted: 01's effort table as a whole (bin/vh effort prints the
            one column), its project layout, 人工关卡's lead, the unattended mode (read only when the user waives the stops)
            and 多轮迭代; 02's 确认告警 and 自评的写法
  +sound    standard + playbook/04-audio.md (narration or music)
  max       +sound + playbook/09, 10 and 11 (long or story-driven films, publishing, a themed score). A ceiling of the
            playbook reads, not of everything: playbook/08, recipes/ and styles/ are read on demand and not counted
engine    the engine docs counted at every level: the section of engines/README.md for the engine bin/vh new sets up,
          plus the guides the routing names in full (ANIMATION_GUIDE.md for 04 and 07, engines/editing.md for 09,
          engines/canvas-film/README.md for 10 and 11, and engines/EDIT.md for 11, whose film goes through an edit list).
          04 and 06 show one engine though their type docs allow two (04: HyperFrames for type-led videos; 06: Manim
          and HyperFrames mixed). A film that spans two types reads both type docs.
type doc  without its 来源 section (CLAUDE.md step 1: a list of sources, looked up when checking a fact), at every level.
page      13 and the last row: no engine (bin/vh new … --engine page, any type), the way CLAUDE.md routes it: the same base, then
          engines/page/README.md in place of the type doc, the engine docs, playbook/quick.md and playbook/12 (on demand
          there); quick adds what bin/vh effort quick prints and playbook/02's 手机测试 section, start what bin/vh effort
          standard prints and playbook/01 up to 努力程度 (CLAUDE.md step 2); standard, +sound and max add the same stops'
          sections, 04, and 09–11 as the other rows.
tools/ci.sh prints this table as a baseline. It never fails on the numbers; it fails when a file or a section it
counts is missing, so the table cannot quietly shrink.
"""
import json, re, sys
from pathlib import Path

import video_types

ROOT = Path(__file__).resolve().parent.parent
ENGINE = {"manim": "Manim", "hyperframes": "HyperFrames", "claude-animation": "ClaudeAnimationBase", "canvas-film": "canvas-film"}
GUIDE = {"claude-animation": "engines/ClaudeAnimationBase/ANIMATION_GUIDE.md", "canvas-film": "engines/canvas-film/README.md",
         "page": "engines/page/README.md"}

def text(rel):
    p = ROOT / rel
    if str(rel).startswith("@"):
        kind = video_types.resolve(str(rel))
        if kind:
            p = Path(kind["path"])
    if not p.is_file(): sys.exit(f"readpath: {rel} is missing")
    return p.read_text(encoding="utf-8")

def sections(rel, *prefixes, required=True):
    """The level-2 sections of a markdown file whose heading starts with each prefix, each up to the next ## heading.
    Every prefix must match: a renamed heading stops the script instead of dropping out of the count."""
    found, out, keep = set(), [], False
    for line in text(rel).splitlines(keepends=True):
        if line.startswith("## "):
            hit = [p for p in prefixes if line[3:].startswith(p)]
            keep = bool(hit); found.update(hit)
        if keep: out.append(line)
    missing = [p for p in prefixes if p not in found]
    if missing and required: sys.exit(f"readpath: {rel} has no '## ' section starting with {', '.join(missing)}")
    return "".join(out)

def upto(rel, heading):
    """A markdown file from its start up to the line that is this heading (or starts with it). A renamed heading stops
    the script, as in sections()."""
    out, fence = [], False
    for line in text(rel).splitlines(keepends=True):
        if line.lstrip().startswith("```"):
            fence = not fence
        if not fence and line.startswith(heading):
            return "".join(out)
        out.append(line)
    sys.exit(f"readpath: {rel} has no heading starting with {heading}")

def outline(rel, levels=(2, 3)):
    """The sections of a markdown file by its headings at these levels: [(level, heading, line, text)], each up to the
    next heading at any of them (a ## section's text stops where its first ### starts), its heading line included;
    the lines before the first one (title and lead) as level 1 under the # title. A heading inside a ``` fence is not
    one. bin/vh know (tools/know.py) indexes these."""
    out, fence, cur = [], False, None
    for n, line in enumerate(text(rel).splitlines(), 1):
        if line.lstrip().startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"(#{1,6}) +(.+?)\s*#*\s*$", line)
        lv = len(m.group(1)) if m else 0
        if m and (lv in levels or (lv == 1 and cur is None)):
            cur = [lv, m.group(2).strip(), n, []]
            out.append(cur)
        elif cur is None:
            cur = [1, "", n, []]
            out.append(cur)
        cur[3].append(line)
    return [(lv, h, n, "\n".join(body)) for lv, h, n, body in out]

def body(rel):
    """A type doc as an agent reads it: without its ## 来源 section (the list of sources, looked up when a fact is checked)."""
    out, keep = [], True
    for line in text(rel).splitlines(keepends=True):
        if line.startswith("## "):
            keep = not line[3:].startswith("来源")
        if keep: out.append(line)
    return "".join(out)

def effort(level=""):
    """What bin/vh effort [level] prints: that level's column of playbook/01's effort table, the review caps (not for quick)
    and the floors, from CLAUDE.md. CLAUDE.md step 2 has the agent run it once the project is made."""
    rules = sections("CLAUDE.md", "努力程度").rstrip("\n")
    tbl = sections("playbook/01-pipeline.md", "努力程度").rstrip("\n")
    if not level:
        return rules + "\n\n" + tbl + "\n"
    if level not in ("quick", "standard", "studio"):
        sys.exit(f"readpath: unknown effort level: {level}")
    col = {"quick": 2, "standard": 3, "studio": 4}[level]
    rows = [ln for ln in tbl.splitlines() if ln.startswith("| ") and not ln.startswith("|---") and not ln.startswith("| 旋钮")]
    if not rows:
        sys.exit("readpath: no table under ## 努力程度 in playbook/01-pipeline.md")
    lines = []
    for ln in rows:
        c = [x.strip() for x in ln.strip("|").split("|")]
        v = c[col - 1]
        if v.startswith("同左"):
            rest = v[2:].lstrip("，,；; ")
            v = c[2] + ((" " if rest.startswith("+") else "；") + rest if rest else "")
        lines.append(f"  {c[0]:<10} {v}")
    floors = False
    for ln in rules.splitlines():
        if ln.startswith("- **评审有上限") and level != "quick":
            lines.append("\n" + ln[2:])
        elif ln.startswith("**任何档位都不降"):
            lines.append("\n" + ln)
            floors = True
        elif floors and ln.startswith("- "):
            lines.append("  " + ln)
        elif floors and not ln.strip():
            floors = False
    out = "\n".join(lines) + "\n"
    if not out.strip():
        sys.exit(f"readpath: bin/vh effort {level} printed nothing")
    return out

def routed(rel):
    """The sections of a playbook file that a stop's next: names (tools/status.py's READS), each section's text once, by
    the same lookup bin/vh know --show uses. A name that finds nothing stops the script."""
    import know, status   # tools/ is on the path: this file's own folder
    out = []
    for r in dict.fromkeys(x for x in status.READS if x.startswith(rel + "#")):
        sec = know.show(r)[1]
        if sec is None: sys.exit(f"readpath: {r}, which bin/vh status names, is not a section")
        out.append(sec["text"])
    return "".join(out)

def table():
    base = len(text("CLAUDE.md")) + len(sections("playbook/03-motion-design.md", "4.")) + len(text("templates/TASTE_CHECKLIST.md"))
    types = [*video_types.core_types(), *(t for t in video_types.visible() if t["layer"] != "builtin")]
    std_effort = len(effort("standard"))
    later = len(routed("playbook/01-pipeline.md")) + len(routed("playbook/02-verification.md"))   # read at the stops, by the first draft
    rows = []
    for kind in types:
        rel, engine_id = kind["reference"], kind["default_engine"]
        core = kind["layer"] == "builtin"
        engine = len(sections("engines/README.md", ENGINE[engine_id])) if engine_id in ENGINE else 0
        if engine_id in GUIDE:
            engine += len(text(GUIDE[engine_id]))
        if kind["scaffold"] == "edit-list":
            engine += len(text("engines/EDIT.md" if video_types.canvas_edit(kind) else "engines/editing.md"))
        own_page = engine_id == "page"   # its doc and the page's card; the quick card and playbook/12 on demand, as the page row
        first = video_types.opening_sections(rel, True)
        quick = base + engine + len(effort("quick")) + sum(len(x) for x in (
            sections(rel, *first, "Prompt 增量块", required=core) if first else body(rel), sections("playbook/02-verification.md", "手机测试"),
            *(() if own_page else (text("playbook/quick.md"), sections("playbook/12-ideation.md", "3.", "7.")))))
        opening = video_types.opening_sections(rel, False)
        full = body(rel)
        first = sections(rel, *opening) if opening else full
        start = base + engine + len(first) + (0 if own_page else len(text("playbook/12-ideation.md"))) + len(upto("playbook/01-pipeline.md", "## 努力程度")) + std_effort
        standard = start + (len(full) - len(first)) + later
        sound = standard + len(text("playbook/04-audio.md"))
        top = sound + sum(len(text(f"playbook/{f}")) for f in ("09-narrative.md", "10-hooks-and-packaging.md", "11-composition.md"))
        rows.append({"type": Path(rel).stem if core else kind["full_name"], "quick": quick, "start": start, "standard": standard, "sound": sound, "max": top, "engine": engine})
    card = len(text("engines/page/README.md"))   # no engine: the card instead of the type doc and the engine docs
    start = base + card + std_effort + len(upto("playbook/01-pipeline.md", "## 努力程度"))
    sound = start + later + len(text("playbook/04-audio.md"))
    rows.append({"type": "page (--engine page)", "quick": base + card + len(effort("quick")) + len(sections("playbook/02-verification.md", "手机测试")),
                 "start": start, "standard": start + later, "sound": sound,
                 "max": sound + sum(len(text(f"playbook/{f}")) for f in ("09-narrative.md", "10-hooks-and-packaging.md", "11-composition.md")), "engine": card})
    return rows

def main():
    rows = table()
    if "--json" in sys.argv[1:]:
        print(json.dumps(rows, ensure_ascii=False, indent=1)); return
    w = max(len(r["type"]) for r in rows)
    print("read path · characters an agent reads, start = standard before it starts, without playbook/04-audio.md, which a film with sound reads too (+sound) (CLAUDE.md's routing; tools/readpath.py)")
    print(f"{'type':<{w}}  {'quick':>8}  {'start':>8}  {'standard':>9}  {'+sound':>8}  {'max':>8}    {'(engine)':>8}")
    for r in rows:
        print(f"{r['type']:<{w}}  {r['quick']:>8,}  {r['start']:>8,}  {r['standard']:>9,}  {r['sound']:>8,}  {r['max']:>8,}    {r['engine']:>8,}")

if __name__ == "__main__":
    main()
