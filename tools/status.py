"""bin/vh status: where a project stands, from the files it already has. Read-only; no browser, no ffprobe.

usage: bin/vh status <project> [--json] [--light]
       bin/vh status --words [--json]
<project> is a folder (or a file inside it), or a name under $OVH_PROJECTS / projects/ (the date prefix optional).
--light: the quick read bin/vh projects takes of each film (collect's light): the asset ledger, the cast and the research are
left out (null), the rest is the same. --words: no project; the words the now line is made of (tools/standing.py's WORDS: a
key → [zh, en], a command's cmd.* key → [zh, en, en as a thing]); --json: {"version": 1, "tool", "words"}.

The stops, in the pipeline's order: the gates of the film's plan (tools/gatecheck.py's plan_of: ① and ③, and ② when the film is
long, a heavy 3D render or paid, or the BRIEF's Stops or Director line asks for it; ① ② ③ for a BRIEF with no Stops line and for
a quick film, whose gates are skipped), gate ② also when it has a page or a record of its own; a checkpoint E0–E5 when it has a
page, a REVIEW.md section or the BRIEF's Stops or Director line asks for it (1, E3, 3; stop=E3, or voice=own: what a person
keeps goes with the stop where playbook/01's 导演模式 table first has it, voice and script at E1, character and theme at E0,
packaging at gate ③); a review page with another name ("final") as a stop of its own; then delivery. The line "stops:" says the
plan and why (--json: stops). Each has a state:
  done            a decision for it is on record in REVIEW.md: "定了：…" (the template's {…} does not count), in the last
                  section about its latest page (the desk's section for a submission, or one that names
                  out/review/gate-<n>.html, as the template's sections do: REVIEW.md grows downwards, so a second
                  review of the page comes after the first); with no such section, in the stop's section when REVIEW.md
                  was written after that page (said in the stop's note). Gate ① goes by gatecheck.py's own rule, as
                  bin/vh render and check do: a decision and the person's words in a gate ① section (record.concept is
                  what its 定了 line says; DECISIONS.md's concept row is not asked for, an older project's is read)
  skipped         Effort quick (no page of its own, and the Director line does not ask for this stop, by stop= or x=own), or
                  waived in the user's own words in REVIEW.md; or its page was still unanswered when the
                  film went out or gate ③, after it, was passed (outlived)
  waiting_person  its page is out (bin/vh gate made it: a gate JSON not sent yet is not, nor a page whose last run bin/vh gate
                  refused, exit 1, for it sent nothing), it is this round (out/review/.current), and nothing has come back for it yet
  waiting_agent   the person submitted on the desk and no agent has it yet, or an agent has it and REVIEW.md has no
                  decision for it yet; or the project moved on past its page with no decision on record; gate ①
                  decided, but its record lacks the person's words (render and check refuse);
                  gate ② of a film whose plan has it (a BRIEF with a Stops line) decided without the person's words
  in_progress     the first stop with nothing yet after the last one that has something, when all before it are done or
                  skipped: what the agent works towards
  not_started     later stops; a stop passed over without a record stays not_started
  no_record       every stop of a standard or studio project with no REVIEW.md (made before the templates had one):
                  nothing to read its review from (gatecheck.py does not check those either)
Delivery is done once bin/vh deliver has written a record, or the final film (out/final*, out/final/, a file directly in
media/, Manim's render at 1080p or more; not its 480p15 and 720p30 drafts, and not a film a failed patch left) has a passing
bin/vh check record of that very film (the size and mtime_ns it kept are the film's now; a record from before those: newer
than the film), or REVIEW.md records the final film with its date ("- 成片（2026-10-23）：out/final.mp4", for a film moved
off this machine since), and gate ③ is done or skipped (a delivery before it is said in the note); in progress once every
stop is done or skipped. A film made before the activity log and the delivery record (no render in .ovh/activity.jsonl), whose
gate ③ is passed or skipped (or that keeps no REVIEW.md), went out when its LESSONS.md was written past the template (the
playbook's last step), on the latest date a line of NOTES.md or REVIEW.md gives it (定稿, 最终版 …). The delivery station says the day it went out and the film (delivered.date, .films).
A stop decided in the person's own words is done, also when a later waiver covers the stops after it.
waiting_on: person (a stop waits for them, or REVIEW.md says the project is paused), agent (one waits for the agent,
the agent works towards one, or a command is running), nobody (delivered), or unknown (no REVIEW.md). Except when
paused, a submission still awaiting a recorded decision takes priority even after hand-over or delivery.
Also: the versions of the project's films (out/versions/versions.json, bin/vh versions; out/versions and out/proxy are not
listed as renders), the latest renders with what their sidecars say (.render.json, .deliver.json, the check record), the review items
still open (a desk submission's change and ask items whose REVIEW.md section has no 定了 / 改了 yet), the facts NOTES.md
still lists to verify, the last check, the material on record (bin/vh assets: how many, the licences not cleared, what
the films loaded that the ledger lacks, the spend against the budget), the cast in cast/ (bin/vh cast: the entries by
kind, the settled ones, what its check would fail), the research in research/ (bin/vh scout's
records, the days with a hot-list snapshot, bin/vh ref's references), the commands running now and the last ones
(the activity log), and in --json media: the current film, its proxy, thumbs and peaks as paths from the project.
The next step, from the stop the project is at: who has it (the person, the agent), what to do, which commands, which sections
to read (a file to read whole, or a "<file.md>#<section>" that bin/vh know --show prints), and how many {…} are still unfilled in
BRIEF.md, STYLE.md and STORYBOARD.md (outside code; the template's kind of braces, not a stylesheet's; none once nobody has
a next step, the film delivered). What the Director line keeps for the person (x=own) comes first in what to do, until it is on record: its stop
done or skipped, or its row in DECISIONS.md decided. The line starts "next:"; --json has it as next_step (the older "next" is
one sentence, and stays).
--json: every field (tools/schemas/output/status.schema.json; "version": 1); hyperframes reports the resolved install and any
repair command for HyperFrames projects. stops is the film's plan: {gates, checkpoints,
line: the BRIEF's Stops line or null, costly: why gate ② is in it, kept: gates the line leaves out and the film keeps, note}. Exit 0, 2 when there is no project
(with --json, the error's shape: tools/jsonerr.py).
"""
import glob, json, os, platform, re, shlex, sys, time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
import activity, checkrec as C, engine_cache, gatecheck as G, hf_browser, identity, jsonerr, proxy as P, review as R, versions as V   # noqa: E402,E401
import project_reader as reader, review_feedback as F, standing, video_types   # noqa: E402,E401
from lessons import any_from_others   # noqa: E402
from speccheck import output_blanks, spec_line   # noqa: E402

ORDER = ["1", "E0", "E1", "2", "E2", "E3", "E4", "3", "E5"]
OUT_SKIP = {"versions", "proxy"}   # out/versions (listed from its record) and out/proxy: not renders; only directly in out/
STATE_MARK = {"done": "✓", "skipped": "–", "waiting_person": "●", "waiting_agent": "◆", "in_progress": "…", "not_started": "·",
              "no_record": "○"}
STATE_WORDS = {"done": "done", "skipped": "skipped", "waiting_person": "waiting for you", "waiting_agent": "waiting for the agent",
               "in_progress": "in progress", "not_started": "not started", "no_record": "no record"}
LISTENING = ("desk", "gate")   # a running desk or gate --wait is someone waiting, not work being done
PLACEHOLDER = re.compile(r"(?<!\$)\{[^{}\n]*\}")
NOT_BLANK = re.compile(r"""\s*(?:(?:none)?\s*$|["']|[\w-]+\s*:)""", re.I)   # the template's {none}, and braces that hold a value: {}, {"a": 1}, {fill: #e33}
# what the next step sends an agent to read, each for bin/vh know --show (tools/ci.sh checks each is there)
R_PAGE, R_DIRECTOR, R_ANIMATIC, R_LONG, R_LOOKDEV, R_ROLES = (f"playbook/01-pipeline.md#{x}" for x in ("审阅页", "导演模式", "animatic", "长片", "look-dev", "子代理分工"))
R_STOPS, R_READS = "playbook/01-pipeline.md#每处交什么", "playbook/01-pipeline.md#reads"   # what each stop hands over and how it goes on record; reads, before a storyboard
R_RECORD = "templates/REVIEW.md"   # how a stop goes on record
R_SAID = "playbook/01-pipeline.md#交付前"   # before the delivery: what the person said, line by line against the film
R_IDEAS, R_CARDS = "playbook/12-ideation.md#3.", "playbook/12-ideation.md#7."
R_FRAMES, R_PHONE, R_SILENT, R_BUDGET, R_BETTER = (f"playbook/02-verification.md#{x}" for x in ("各引擎的取帧命令", "手机测试", "静默失败", "预算", "自己先改到不再更好"))
R_PURE, R_COLOUR, R_AUDIO_QA, R_FACTS, R_PITFALLS = (f"playbook/02-verification.md#{x}" for x in ("确定性", "色彩标签", "音频 QA", "事实核查", "已知的坑"))
R_SCORES, R_LAYERS, R_QUICK = "templates/TASTE_CHECKLIST.md#打分层", "playbook/02-verification.md#七层检查", "playbook/quick.md"
R_NARRATIVE, R_SOUND, R_HF, R_MANIM = "playbook/09-narrative.md#5. 长片", "playbook/04-audio.md#常用命令", "engines/README.md#HyperFrames", "engines/README.md#Manim CE"
R_CANVAS, R_HANDDRAWN, R_EDIT, R_EDITING = "engines/canvas-film/README.md", "engines/ClaudeAnimationBase/ANIMATION_GUIDE.md", "engines/EDIT.md", "engines/editing.md"
R_OWN_PAGE = "engines/page/README.md"   # no engine (bin/vh new --engine page): the page contract, the tools and the floors they check
R_4K = "engines/README.md#出 4K"   # read only for a film delivered in 4K (the BRIEF's Resolution)
R_TYPE = "playbook/03-motion-design.md#4."   # the text-size floors by Watch on (a floor at every effort), read where the BRIEF is filled
ENGINE_KEYS = {"hyperframes": "hf", "manim": "manim", "claude-animation": "p5", "canvas-film": "canvas", "page": "page"}
OWN_STOP = G.OWN_STOP   # what a Director line can keep for the person (x=own), and its stop (tools/gatecheck.py)
READS = (R_PAGE, R_STOPS, R_READS, R_RECORD, R_SAID, R_DIRECTOR, R_ANIMATIC, R_LONG, R_LOOKDEV, R_ROLES, R_IDEAS, R_CARDS, R_FRAMES, R_PHONE, R_SILENT, R_BUDGET, R_BETTER, R_PURE, R_COLOUR, R_AUDIO_QA, R_FACTS,
         R_PITFALLS, R_SCORES, R_LAYERS, R_QUICK, R_NARRATIVE, R_SOUND, R_HF, R_MANIM, R_CANVAS, R_OWN_PAGE, R_HANDDRAWN, R_EDIT, R_EDITING, R_4K, R_TYPE)


def rel(project, p):
    try:
        return Path(os.path.relpath(p, project)).as_posix()
    except ValueError:
        return str(p)


def iso(t):
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(t)) if t else None


def basics(project):
    """The project as its BRIEF says: title, type, effort (and where it comes from), Director line, review language, Spec; and its id (null until it has one)."""
    raw = reader._read(project / "BRIEF.md", [])
    brief = reader.strip_comments(raw)
    spec = {k: reader.plain(v) for k, v, _ in reader.bullets(reader.section(brief, r"^Spec", r"^规格"))}
    title = (re.search(r"^#\s+BRIEF\s*[：:—–·|-]+\s*(.+)$", brief, re.M) or [None, ""])[1].strip().strip("\"“”'「」") or project.name   # "# BRIEF：片名", or an older "# BRIEF — 片名"
    kind = video_types.from_brief(project, raw, legacy_mention=True)
    external = kind and kind["layer"] != "builtin"
    name = (kind["full_name"] if external else Path(kind["doc"]).stem) if kind else None
    effort, src = G.effort_of(project)
    project_info = {"id": identity.id_of(project), "path": str(project), "slug": project.name, "title": title, "type": name, "effort": effort,
                    "effort_from": src, "director": spec.get("Director") or "default", "lang": R.review_lang(project) or "zh", "spec": spec,
                    "_type": kind or {}}
    if external:
        project_info["type_doc"] = kind["reference"]
    return project_info


director_stops, director_own = G.director_stops, G.director_own   # the Director line's stops and what it keeps (tools/gatecheck.py)


def own_unsettled(project, proj):
    """director_own without what DECISIONS.md's table already has as decided."""
    f = project / "DECISIONS.md"
    dec = G.read(f) if f.is_file() else ""
    return {k: v for k, v in director_own(proj["director"]).items() if not G.row_decided(dec, rf"\b{re.escape(k)}\b")}


def feedback_records(project):
    """Saved review submissions as (path, record), oldest first."""
    return sorted(F._records(project), key=lambda x: F._order(*x))


def stops(project, review_text, review_mtime, effort, asked, lang, no_review=False, *, subs=None, consumed=None, decisions=None):
    """The stops and their states (but in_progress / not_started, which need the order): ([dict], this round).
    no_review: a standard or studio project without REVIEW.md, every stop no_record."""
    pages = R.gate_pages(project)                       # in review order, this round last
    sent = [p for p in pages if R.refusal(project, p.stem[5:]) is None]
    cur = R.current_page(project) or (sent[-1].stem[5:] if sent else None)
    by_stop, extra = {}, []
    for p in pages:
        pid = p.stem[5:]
        s = G.stop_of(pid)
        (by_stop.setdefault(s, []) if s else extra).append(p)
    # the gates of the film's plan; gate ② outside it only when it has a page or a record of its own (the template's empty
    # section is none); a checkpoint when it is asked for, has a page or a section
    plan = G.plan_of(project)
    gates = {"1", "2", "3"} if plan["quick"] else set(plan["gates"])
    asked = set(asked) | set(plan["checkpoints"])

    def on_file(s):
        secs = G.stop_sections(review_text, s)
        return bool(secs) if s not in ("1", "2", "3") else any(any(G.record(ls)) for _, ls in secs) or bool(G.waived_stop(review_text, s))
    present = [s for s in ORDER if s in gates or s in by_stop or s in asked or on_file(s)]
    if consumed is None:
        consumed = F.consumed(project)
    if decisions is None:
        decisions = F.answered(project, review_text)
    if subs is None:
        subs = feedback_records(project)
    out = []
    for key in present + [p.stem[5:] for p in extra]:
        is_stop = key in ORDER
        plist = by_stop.get(key, []) if is_stop else [p for p in extra if p.stem[5:] == key]
        latest = next((p for p in plist if p.stem[5:] == cur), plist[-1] if plist else None)
        pid = latest.stem[5:] if latest else None
        st = {"id": key, "name": R.gate_title(key, lang), "kind": "gate" if key.isdigit() else "checkpoint" if is_stop else "page",
              "state": None, "pages": [p.stem[5:] for p in plist], "page": None, "current": pid is not None and pid == cur,
              "record": None, "feedback": None, "note": None}
        if latest is not None:
            html = latest.with_suffix(".html")
            st["page"] = rel(project, html if html.exists() else latest)
        # the record. Gate ①: gatecheck's own rule over every gate ① section, as bin/vh render and check read it. Another
        # stop: the latest section about its latest page (REVIEW.md grows downwards: a second review of the same page,
        # the desk's section, comes after the first); with none, the stop's own section, if REVIEW.md was written after
        # the page (by date, then: said in the note, as the template's 页面 line would settle it)
        page_secs = G.page_sections(review_text, pid) if pid else []
        stop_secs = G.stop_sections(review_text, key) if is_stop else []
        decided = said = False
        how = None
        if key == "1":
            decided, said = G.gate1(review_text)
            how = "gate1"
        elif page_secs:
            decided = G.record(page_secs[-1][1])[0]
            said = any(G.record(ls)[1] for _, ls in page_secs)
            how = "page"
        elif stop_secs:
            d = s = False
            for _, ls in stop_secs:
                a, b = G.record(ls)
                d, s = d or a, s or b
            if latest is None or review_mtime >= latest.stat().st_mtime:
                decided, said, how = d, s, "stop" if latest is None else "stop_by_date"
            elif d:
                how = "stop_older"   # a decision in the stop's section, written before its page: not counted
        waived = G.waived_stop(review_text, key) if is_stop else None
        st["record"] = {"decided": decided, "said": said, "waived": waived, "from": how}
        missing = []
        if key == "1":   # the concept, from REVIEW.md (the one record of a stop); an older project's DECISIONS.md row still counts
            dec = project / "DECISIONS.md"
            row = dec.is_file() and G.concept_decided(G.read(dec))
            st["record"]["concept_on_record"] = bool(decided and said) or row
            st["record"]["concept_from"] = "REVIEW.md" if decided and said else "DECISIONS.md" if row else None
            st["record"]["concept"] = G.gate1_words(review_text) if decided else None
            if decided and effort != "quick":   # what gatecheck would still ask for
                missing = [] if said else ["the person's words (原话) in REVIEW.md"]
        elif key == "2" and plan["line"] is not None and "2" in plan["gates"] and effort != "quick":
            decided, said = G.stop_record(review_text, "2") if not page_secs else (decided, said)   # as bin/vh gate and check read it
            if decided and not said:
                missing = ["the person's words (原话) in REVIEW.md"]
        # the desk's submissions for this stop's latest page, after it was written
        mine = [(f, j) for f, j in subs if pid and j.get("round") == pid and f.stat().st_mtime >= latest.stat().st_mtime]
        # A decision written directly in REVIEW.md also settles a submission that never went through .consumed.
        pend = [f for f, _ in mine if f.name not in consumed and f.name not in decisions]
        handed = [f for f, _ in mine if f.name in consumed]
        if mine:
            st["feedback"] = {"submitted": len(mine), "handed": len(handed), "pending": len(pend),
                              "last": rel(project, mine[-1][0])}
        stub = f"out/review/gate-{pid or key}.html"
        if no_review and effort != "quick":
            st["state"] = "no_record"
        elif decided and said and not missing:   # decided in the person's own words: settled, whatever a later waiver says
            st["state"] = "done"
            if how == "stop_by_date":
                st["note"] = f"decided in its REVIEW.md section, read by date: the section names no page (its 页面 line: {stub})"
        elif waived or (effort == "quick" and not plist and key not in asked):
            st["state"] = "skipped"
            st["note"] = f"waived in the user's words ({waived})" if waived else "Effort quick: no gates"
        elif decided and missing:   # gatecheck's verdict: not on record yet
            st["state"], st["note"] = "waiting_agent", f"decided, but without {' and '.join(missing)}: " + \
                ("bin/vh render and check refuse the whole film" if key == "1" else "bin/vh gate does not send gate ③'s page, and bin/vh check fails the film")
        elif decided:
            st["state"] = "done"
            if not said:
                st["note"] = "decided, but the person's words are not in REVIEW.md"
            elif how == "stop_by_date":
                st["note"] = f"decided in its REVIEW.md section, read by date: the section names no page (its 页面 line: {stub})"
        elif latest is not None and not latest.with_suffix(".html").exists() and not pend and not handed:
            pass   # written, not sent yet: bin/vh gate makes the page, so it has not reached the person
        elif latest is not None and R.refusal(project, pid) is not None and not pend and not handed:
            st["note"] = "bin/vh gate refused this page, so that run sent the person nothing: fix it and send it again"
        elif latest is not None and pid == cur:
            if pend:
                st["state"], st["note"] = "waiting_agent", f"{len(pend)} submission(s) not handed to the agent yet (see the saved feedback in REVIEW.md)"
            elif handed:
                st["state"], st["note"] = "waiting_agent", "the submission was handed over; REVIEW.md has no decision for it yet"
            else:
                st["state"] = "waiting_person"
        elif latest is not None:
            st["state"], st["note"] = "waiting_agent", f"this round moved on to {cur}; REVIEW.md has no decision for {pid}"
        # a later page of gate ① (1b: the outline again, after the concept was decided) that is out now and that nothing
        # answers yet: gate ①'s record stays as bin/vh render and check read it, but the page waits for its own answer
        if key == "1" and st["state"] == "done" and latest is not None and pid == cur and len(plist) > 1 and pid != plist[0].stem[5:] \
                and latest.with_suffix(".html").exists() and R.refusal(project, pid) is None and not (page_secs and G.record(page_secs[-1][1])[0]):
            if pend:
                st["state"], st["note"] = "waiting_agent", f"{len(pend)} submission(s) for page {pid} not handed to the agent yet (see the saved feedback in REVIEW.md)"
            elif handed:
                st["state"], st["note"] = "waiting_agent", f"the submission for page {pid} was handed over; REVIEW.md has no decision for it yet"
            else:
                st["state"], st["note"] = "waiting_person", f"page {pid} is out and waits for its own answer (gate ① itself is on record)"
        if how == "stop_older" and st["state"] not in ("done", "skipped", "no_record"):
            st["note"] = ((st["note"] + "; ") if st["note"] else "") + \
                f"its REVIEW.md section has a decision, but names no page and is older than the page: not counted (its 页面 line: {stub})"
        if key == "2" and "2" in plan["kept"] and st["state"] not in ("done", "skipped", "no_record"):
            st["note"] = ((st["note"] + "; ") if st["note"] else "") + \
                f"the BRIEF's Stops line leaves it out, but {'; '.join(c['say'] for c in plan['costly'])}: only the user's own words take a stop away (REVIEW.md)"
        out.append(st)
    return out, cur


def renders(project):
    """Video files under out/, renders/ and media/, three levels down, newest first, with what lies beside them."""
    found = []
    for top in ("out", "renders", "media"):
        for p in P.videos_under(project / top, OUT_SKIP if top == "out" else ()):
            if p.is_relative_to(project / F.DIRECTORY):
                continue
            try:
                found.append((p, p.stat()))
            except OSError:   # gone since the listing
                pass
    return sorted(found, key=lambda x: -x[1].st_mtime)


def load(p):
    try:
        j = json.loads(Path(p).read_text(encoding="utf-8"))
        return j if isinstance(j, dict) else None
    except (OSError, ValueError):
        return None


def num(x):
    """A number from a machine-written record, else None (a string, a bool, a list: the record is not trusted)."""
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def text(x):
    return x if isinstance(x, str) else None


def check_records(project):
    """bin/vh check's records (out/check/*.check.json), newest first; each one's fields of the wrong type dropped."""
    d = project / "out" / "check"
    recs = [(load(p), p) for p in d.glob("*.check.json")] if d.is_dir() else []
    out = []
    for r, p in recs:
        if not r or r.get("version") != 1:
            continue
        fs = r.get("findings") if isinstance(r.get("findings"), list) else []
        counts = r.get("counts") if isinstance(r.get("counts"), dict) else {}
        out.append((dict(r, video=text(r.get("video")), t=num(r.get("t")), at=text(r.get("at")), verdict=text(r.get("verdict")),
                         exit=r.get("exit") if isinstance(r.get("exit"), int) and not isinstance(r.get("exit"), bool) else None,
                         findings=[f for f in fs if isinstance(f, dict)], counts={k: v for k, v in counts.items() if num(v) is not None}), p))
    return sorted(out, key=lambda x: -(x[0]["t"] or 0))


RECORD_LINE = re.compile(r"^\s*[-*]\s*\**\s*(成片|交付|Final film|Delivered)\b", re.I)
FILM_PATH = re.compile(r"(?:out|media)/[^\s`'\"，、；;,）)]+\.(?:mp4|mov|m4v|webm)", re.I)


def final_on_record(review_text):
    """The final film REVIEW.md records, for a film delivered and then moved off this machine (an external drive): a line
    "- 成片（2026-10-23）：out/final-4k.mp4…" (or 交付, Final film, Delivered) with a date and a film that counts as the
    delivery (gatecheck's is_final). [(date, [films])], in the file's order."""
    out = []
    for line in (review_text or "").splitlines():
        if not RECORD_LINE.match(line):
            continue
        d = re.search(r"\b(20\d\d-\d\d-\d\d)\b", line)
        films = [f for f in FILM_PATH.findall(line) if G.is_final(f)]
        if d and films:
            out.append((d.group(1), films))
    return out


def legacy_lessons(project):
    """Is LESSONS.md written past its template (a line of its own, not a heading, a code fence or a {placeholder})?"""
    f = Path(project) / "LESSONS.md"
    text = G.strip_comments(G.read(f)) if f.is_file() else ""
    return any(ln.strip() and not re.match(r"\s*(#|```)", ln) and "{" not in ln for ln in text.splitlines())


FINAL_WORDS = re.compile(r"定稿|最终版|交付版|交付检查|成片定了|final cut|delivered", re.I)


def legacy_end(project):
    """A film made before the activity log and the delivery record (no render in .ovh/activity.jsonl; a command run on it
    later, a scout, does not count): it ended when its LESSONS.md was written past the template, the playbook's last step
    ("项目结束时写"). The caller asks only once gate ③ is passed or skipped, or the project keeps no REVIEW.md.
    → {"date", "films"} or None. The day: the latest date on a line of NOTES.md or REVIEW.md that says the film was finalised
    (定稿, 最终版, 交付版 …), else the latest in LESSONS.md; the films: the final films those lines and PACKAGING.md's 成片 line name."""
    project = Path(project)
    log = project / ".ovh" / "activity.jsonl"
    if log.is_file() and any(r.get("cmd") == "render" for r in activity.read(project)):   # made with the log on: its own records say
        return None
    lessons = G.strip_comments(G.read(project / "LESSONS.md")) if (project / "LESSONS.md").is_file() else ""
    own = [ln for ln in lessons.splitlines() if ln.strip() and not re.match(r"\s*(#|```)", ln) and "{" not in ln]
    if not own:
        return None
    dates, films = [], []
    for name in ("NOTES.md", "REVIEW.md", "PACKAGING.md"):
        f = project / name
        text = G.strip_comments(G.read(f)) if f.is_file() else ""
        for ln in text.splitlines():
            if FINAL_WORDS.search(ln) or (name == "PACKAGING.md" and re.search(r"成片|final film", ln, re.I)):
                dates += re.findall(r"\b(20\d\d-\d\d-\d\d)\b", ln) if name != "PACKAGING.md" else []
                films += [x for x in FILM_PATH.findall(ln) if G.is_final(x) and x not in films]
    dates = dates or re.findall(r"\b(20\d\d-\d\d-\d\d)\b", lessons)   # its own sections' days ("## 2026-10-02 …")
    return {"date": max(dates) if dates else None, "films": films}


def outlived(project, st, left):
    """The stops whose page still asks though the film is past it: an earlier round nobody answered waits for no one then. Past
    it for certain: the page is older than the day the film went out (left: went_out's time), or it is a stop before gate ③ and
    older than the page of gate ③ the person passed. Settled in place, with the reason in the note; a page made later (a
    remake) keeps waiting."""
    g3 = next((s for s in st if s["id"] == "3" and s["state"] == "done" and s["page"]), None)
    passed = (project / g3["page"]).stat().st_mtime if g3 and (project / g3["page"]).is_file() else 0
    for s in st:
        page = project / s["page"] if s["page"] else None
        if s["state"] != "waiting_person" or page is None or not page.is_file():
            continue
        before_3 = s["id"] in ORDER and ORDER.index(s["id"]) < ORDER.index("3")
        if page.stat().st_mtime < max(left, passed if before_3 else 0):
            s["state"] = "done" if (s["record"] or {}).get("decided") else "skipped"
            s["note"] = f"page {s['pages'][-1] if s['pages'] else s['id']} was not answered before the film went out"


def went_out(recorded, ended):
    """The time before which the film had not gone out, in epoch seconds: the start of the day a 成片 line in REVIEW.md names, or, for a
    film from before the delivery record, of the day its files give (that day's pages may be later than it: a note of today on the
    finished film can be about the page out now). 0 when nothing says: a final that passed its check, or an upload copy bin/vh
    deliver made, has not gone anywhere yet."""
    try:
        day = recorded[-1][0] if recorded else ended["date"] if ended else None
        return datetime.fromisoformat(day).timestamp() if day else 0
    except (TypeError, ValueError):
        return 0


def film_changed(r, st):
    """Is the film (st: its os.stat) other than the one the check record r was made of? By the size and mtime_ns the record
    kept (a film put back with an old modification time differs in one of them); a record from before those: the film is
    newer than the record."""
    ch = C.film_changed(r, st)
    return st.st_mtime > (r["t"] or 0) if ch is None else ch


def check_summary(project, r, p):
    v = (project / r["video"] if not os.path.isabs(r["video"]) else Path(r["video"])) if r["video"] else None
    try:
        stale = film_changed(r, v.stat()) if v else None
    except (OSError, ValueError):
        stale = None
    fails = [f["message"] for f in r["findings"] if f.get("severity") == "fail" and isinstance(f.get("message"), str)]
    return {"record": rel(project, p), "video": r["video"], "at": r["at"], "t": r["t"], "verdict": r["verdict"],
            "exit": r["exit"], "counts": r["counts"], "fails": fails[:3], "stale": stale}


def render_info(side):
    """What a .render.json says, each field of the wrong type dropped: frames, fps, pixels [w, h], span [a, b], seconds."""
    def pair(x):
        return x if isinstance(x, list) and len(x) == 2 and all(num(y) is not None for y in x) else None
    return {"frames": num(side.get("frames")), "fps": num(side.get("fps")), "pixels": pair(side.get("pixels")),
            "span": pair(side.get("span")), "seconds": num(side.get("seconds"))}


def unfilled(project):
    """{file: how many {…} are still in it}, comments and code aside (a stylesheet in a ``` block or between `…`); braces that hold
    a value (NOT_BLANK) are no blanks, nor is the BRIEF Output line's {frames} after an exact length (speccheck.output_blanks)."""
    out = {}
    for name in ("BRIEF.md", "STYLE.md", "STORYBOARD.md"):
        f = project / name
        if not f.is_file():
            continue
        secs = G.sections(reader.strip_comments(G.read(f)))
        lines = [t for t, _ in secs] + [x for _, ls in secs for x, code in ls if not code]
        n = sum(1 for x in lines for b in PLACEHOLDER.findall(re.sub(r"`[^`\n]*`", "", x)) if not NOT_BLANK.match(b[1:-1]))
        if name == "BRIEF.md":   # a {frames} after an exact length is no blank, as bin/vh check has it: the count follows from the length
            o = spec_line(G.read(f), "Output") or ""
            if "{frames}" in o and "{frames}" not in output_blanks(o):
                n -= o.count("{frames}")
        if n:
            out[name] = n
    return out


def has_sound(project, proj):
    """Narration or music: something in audio/, or a narration the BRIEF's Language line names."""
    d = project / "audio"
    said = re.search(r"narration:\s*([^\s{}][^{}\n]*)", proj["spec"].get("Language") or "")
    return (d.is_dir() and any(not x.name.startswith(".") for x in d.iterdir())) or bool(said and said.group(1).strip().lower() not in ("none", "无"))


def shown(project):
    """The project as a command takes it: from the repo's root when it is under it (bin/vh runs from there), else whole."""
    try:
        return shlex.quote(project.relative_to(HERE.parent.resolve()).as_posix())
    except ValueError:
        return shlex.quote(str(project))


def engine_named(proj):
    """The engine the BRIEF's Engine line names first (a concept can change the type's own): hf, manim, p5, canvas, page (no
    engine: a page of the agent's own, bin/vh new --engine page), or other (Remotion: no commands here); with the line not
    filled in, the type's own, or None."""
    line = (proj["spec"].get("Engine") or "").lower()
    if not line or "{" in line:
        return ENGINE_KEYS.get(proj["_type"].get("default_engine"))
    if re.match(r"page\b", line.strip()):
        return "page"
    m = re.search(r"hyperframes|manim|claudeanimationbase|p5|canvas", line)
    return {"hyperframes": "hf", "manim": "manim", "canvas": "canvas"}.get(m.group(0), "p5") if m else "other"


def engine_here(project, proj):
    """The engine this project runs on: what its files show (page: a page of its own, which bin/vh render draws), else the named one."""
    if (project / "edit.json").is_file() or (project / "film.html").is_file():   # canvas-film's, or the page path's own film (Engine: page)
        return "page" if engine_named(proj) == "page" else "canvas"
    if (project / "hyperframes.json").is_file():
        return "hf"
    if (project / "render.mjs").is_file():
        return "p5"
    return "page" if (project / "index.html").is_file() else engine_named(proj)


def hyperframes_install(project, proj):
    if ((project / "hyperframes.json").is_file() or engine_here(project, proj) == "hf"
            or engine_cache.declared_version(project) is not None or (project / engine_cache.PACKAGE).is_dir()):
        return engine_cache.where(project)
    return None


def hf_init(project, proj):
    m = re.search(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", proj["spec"].get("Output") or "")
    frame = {(1080, 1350): "4:5", (1080, 1440): "3:4", (1080, 1080): "square", (1920, 1080): "landscape"}.get((int(m[1]), int(m[2])) if m else None, "portrait")
    return f"bin/vh hf-init {shown(project)} {frame}"


def scaffold_todo(project, proj):
    """The command that makes an engine's scaffold the project lacks, by the engine the BRIEF names, else its type's; None when
    there is nothing to make, and for what bin/vh new leaves to the first picture (engine_setup)."""
    if (project / "film.html").is_file() or (project / "edit.json").is_file():
        return None
    engine = engine_named(proj)
    if engine == "hf" and not footage_edit(proj) and not (project / "hyperframes.json").is_file() and not (project / "index.html").is_file():
        return hf_init(project, proj)
    if engine == "p5" and (project / "render.mjs").is_file() and not (project / "node_modules").is_dir():
        return f"(cd {shown(project)} && npm install)"
    return None


def engine_setup(project, proj):
    """What bin/vh new only names and the first picture needs: Manim's project or a HyperFrames scaffold."""
    engine = engine_here(project, proj)
    if engine == "manim" and not (project / "pyproject.toml").is_file():
        return f"(cd {shown(project)} && uv init --bare --python 3.12 && uv add manim)"
    if engine == "hf":
        if not (project / "hyperframes.json").is_file():
            return hf_init(project, proj)
        return engine_cache.where(project).fix
    return None


def manim_quality(proj, final):
    """Manim's flags for a draft or the final. A vertical film goes by its size: -ql and -qh put the frame back to landscape
    (engines/README.md, 竖屏)."""
    m = re.search(r"(\d{3,4})\s*[x×]\s*(\d{3,4})", proj["spec"].get("Output") or "")
    w, h = (int(m[1]), int(m[2])) if m else (1920, 1080)
    if h > w:
        return f"-r {w},{h} --fps 30" if final else f"-ql -r {w // 2},{h // 2}"
    return "-qh --fps 30" if final else "-ql"


def frame_cmd(project, proj):
    """How to look at a frame before there is a film. bin/vh frames draws a page; Manim has none, and keeps its last frame."""
    engine = engine_here(project, proj)
    if engine == "manim":
        return f"(cd {shown(project)} && uv run manim {manim_quality(proj, False)} -s scene.py <Scene>)"
    return None if engine == "other" else f"bin/vh frames {shown(project)} --at 1,5,9"


def render_cmd(project, proj, final):
    """The command that renders this project's film (out/draft.mp4 or out/final.mp4), by the engine it runs on."""
    p, name, engine = shown(project), "out/final.mp4" if final else "out/draft.mp4", engine_here(project, proj)
    if engine == "hf":
        return f"bin/vh hf run {p} render --quality {'delivery' if final else 'draft'} --output {name}"
    if engine == "p5":
        return f"(cd {p} && node render.mjs --clip --out={name})"
    if engine == "manim":
        return f"(cd {p} && uv run manim {manim_quality(proj, final)} scene.py <Scene>)"
    k4 = engine == "page" and final and re.search(r"4k|2160p|uhd", (proj["spec"].get("Resolution") or "").lower())
    return None if engine == "other" else f"bin/vh render {p} --out {p}/{name}" + (" --dpr 2" if k4 else "")


def hf_chrome_note(project, proj):
    """Say when the first HyperFrames render has a browser download ahead."""
    if engine_here(project, proj) != "hf" or (sys.platform.startswith("linux") and platform.machine().lower() in ("aarch64", "arm64")):
        return ""
    if hf_browser.managed_chrome(project):
        return ""
    return (f" (HyperFrames' first snapshot or render downloads its Chrome first, about 200 MB into ~/.cache/hyperframes, with nothing"
            f" shown; {hf_browser.chrome_hint(project)} fetches it beforehand and shows the download)")


def footage_edit(proj):
    kind = proj["_type"]
    return kind.get("scaffold") == "edit-list" and kind["default_engine"] == "hyperframes"


def engine_docs(project, proj):
    """What to read for this project's engine at the first picture: its section or guide, and the edit list's where it goes through one."""
    kind, engine = proj["_type"], engine_here(project, proj)
    doc = {"canvas": R_CANVAS, "hf": R_HF, "p5": R_HANDDRAWN, "manim": R_MANIM, "page": R_OWN_PAGE}.get(engine)
    k4 = engine == "hf" and re.search(r"4k|2160p|uhd", (proj["spec"].get("Resolution") or "").lower())   # HyperFrames' 4K steps; the others' are in their own docs
    edit_list = (kind and video_types.canvas_edit(kind)) or (project / "edit.json").is_file()
    return [doc, R_EDITING if footage_edit(proj) else None, R_EDIT if edit_list else None, R_4K if k4 else None]


def film_state(project, by_video):
    """The newest film and its check: (path from the project or None, none | unchecked | stale | failed | passed, what failed)."""
    film = P.newest_film(project)
    if film is None:
        return None, "none", []
    r = rel(project, film)
    c = by_video.get(r)
    if not c:
        return r, "unchecked", []
    try:
        if film_changed(c[0], film.stat()):
            return r, "stale", []
    except OSError:
        return r, "unchecked", []
    if c[0]["verdict"] == "pass":
        return r, "passed", []
    return r, "failed", [f["message"] for f in c[0]["findings"] if f.get("severity") == "fail" and isinstance(f.get("message"), str)][:2]


is_final = G.is_final   # a film that counts as the delivery (tools/gatecheck.py)


def unread_line(unread):
    """The rounds of the notes no agent has taken, in words: "E1 (a later batch, written after it was taken)", "1b"."""
    by = {}
    for x in unread:
        by.setdefault(x["round"], []).append(x)
    return ", ".join(f"{r} ({len(xs)} submission(s)" + (", a later batch written after that round was taken" if any(x["late"] for x in xs) else "") + ")"
                     for r, xs in by.items())


def unread_covered(st, unread):
    """The notes no agent has taken are all the stop-at-hand's own new submission, which its waiting_agent line already
    says how to read: nothing more to say about them."""
    s = next((x for x in st if x["state"] in ("waiting_agent", "in_progress")), None)
    if not unread:
        return True
    # A delivered film has no ordinary next stop. A previously unfinished checkpoint can still get a submission.
    if any(x["state"] == "waiting_person" or (x["id"] == "deliver" and x["state"] == "done") for x in st):
        return False
    if s is None or not (s.get("feedback") or {}).get("pending"):
        return False
    pid = Path(s["page"]).stem[5:] if s["page"] else s["id"]
    return all(x["round"] == pid and not x["late"] for x in unread)


def open_choices(st, unsettled):
    """Things the director keeps that have neither a decision in DECISIONS.md nor a completed or waived stop."""
    closed = {s["id"] for s in st if s["state"] in ("done", "skipped")}
    return {key: stop for key, stop in unsettled.items() if stop not in closed}


def next_step(project, proj, st, paused, no_record, working, by_video, unread=(), unrecorded="", *, own=None, proposal=None):
    """{who, do, commands, read, unfilled}: who has the next move at the stop the project is at, and how to take it.
    unread: the person's notes no agent has taken yet (feedback.unread): unless they are just the stop's own new submission,
    reading them comes before anything else, a stop that waits for the person included."""
    p = shown(project)
    left = unfilled(project)
    if own is None:
        own = open_choices(st, own_unsettled(project, proj))
    quick = proj["effort"] == "quick"
    kind = proj["_type"]
    doc = kind.get("reference")
    opening = video_types.opening_sections(doc, quick)
    type_reads = [f"{doc}#{section}" for section in opening] if doc and opening else [doc]
    page_doc = doc if kind.get("default_engine") == "page" else None   # a type made for a page of its own: its doc goes with the page's card
    long_film = kind.get("long_form", False)
    m = re.search(r"(\d+)\s*s\b", proj["spec"].get("Output") or "")
    if m and int(m.group(1)) > 180:
        long_film = True

    def out(who, do, commands=(), read=()):
        if who == "agent" and own:
            names = ", ".join(f"{k} (at {R.gate_title(v, proj['lang'])})" if v else k for k, v in own.items())
            do, read = f"the Director line keeps {names} for the person, with no record yet: options and your pick at that stop, then wait for them; {do}", [R_DIRECTOR, *read]
        return {"who": who, "do": do, "commands": [c for c in commands if c], "read": list(dict.fromkeys(x for x in read if x)),
                "unfilled": {} if who == "nobody" else left}   # a delivered film has nothing left to fill
    busy = f"{working[0]['cmd']} is running (bin/vh activity {p}); when it ends: " if working else ""
    if paused:
        return out("person", "paused (REVIEW.md): the person resumes it")
    if proposal and proposal.get("reason") == "reply":
        import plan_review
        return out("agent", busy + plan_review.stale_note(proposal), read=[R_RECORD])
    if proposal and proposal["state"] == "revise" and all(x["round"] == proposal["round"] for x in unread) and not unrecorded:
        note = next(s["note"] for s in st if s["id"] == "1")
        return out("agent", busy + ("read the saved change request, then " if unread else "") + note, read=[R_RECORD, R_PAGE])
    if proposal and proposal["state"] == "approved" and unread and all(x["round"] == proposal["round"] for x in unread):
        return out("agent", busy + "pick up the saved reply in Studio; confirmation is already on record for this plan", read=[R_RECORD])
    if not unread_covered(st, unread):   # notes the person sent that nobody took: before anything else, and never left behind
        return out("agent", busy + f"read the saved feedback for round {unread_line(unread)} and record the decisions in REVIEW.md",
                   read=[R_RECORD])
    if unrecorded:
        return out("agent", busy + unrecorded, read=[R_RECORD])
    wait = next((s for s in st if s["state"] == "waiting_person"), None)
    if wait:
        if wait["id"] == "1" and proposal:
            return out("person", "stop here and wait for the person to confirm this published version in Studio or in chat (bin/vh gate --confirm)")
        where = wait["page"] or "the chat"
        return out("person", f"the person reviews {wait['name']} on {where}: stop here, and write their words into REVIEW.md when they answer")
    if st and st[-1]["state"] == "done":   # it went out: what is left of the stops before it no longer waits for anyone
        lessons = (project / "LESSONS.md").is_file() and legacy_lessons(project)
        return out("agent" if working else "nobody", busy + ("delivered" if lessons else "delivered: what this film taught goes into LESSONS.md"))
    if no_record:
        return out("agent" if working else "unknown", busy + "no REVIEW.md: this project keeps no review record (made before the templates had one), so carry on from its files")
    s = next((x for x in st if x["state"] in ("waiting_agent", "in_progress")), None)
    if s is None:
        delivered = st[-1]["state"] == "done"
        return out("nobody" if delivered and not working else "agent", busy + ("delivered: what this film taught goes into LESSONS.md" if delivered else "carry on"))
    todo = scaffold_todo(project, proj)

    def scaffold_first():
        return out("agent", busy + "the engine's scaffold is not there: this makes it", [todo], [R_HF] if "hf-init" in todo else [])
    # what needs no engine goes first (bin/vh new --no-install, or a scaffold that failed offline): gate ①'s cards, BRIEF and
    # outline, and a quick film's BRIEF and storyboard table; the scaffold comes before the scenes
    if todo and s["id"] != "1" and not (quick and s["kind"] == "deliver"):
        return scaffold_first()
    later = todo
    key = s["id"]
    pid = Path(s["page"]).stem[5:] if s["page"] else key
    if s["state"] == "waiting_agent":
        if key == "1" and proposal and s["note"]:
            return out("agent", busy + s["note"], read=[R_PAGE, R_RECORD])
        fb = s["feedback"] or {}
        if fb.get("pending"):
            return out("agent", busy + f"read the saved submission for {s['name']} and record the decision in REVIEW.md", read=[R_RECORD])
        if fb.get("handed"):
            return out("agent", busy + f"record what was decided and changed for {s['name']} in REVIEW.md", read=[R_RECORD])
        return out("agent", busy + (s["note"] or f"record the decision for {s['name']} in REVIEW.md"), [], [R_RECORD])
    mine = ", ".join(k for k, v in own.items() if v == key)   # what the person keeps at this stop
    refused = R.refusal(project, pid)
    if refused is not None:
        return out("agent", busy + f"bin/vh gate refused the page for {s['name']}, so the person got nothing: fix it ({'; '.join(refused[:3])}), then send it again", [f"bin/vh gate {p} {pid}"], [R_PAGE])
    film, fstate, fails = film_state(project, by_video)
    if later and s["kind"] == "deliver" and fstate != "none":
        return scaffold_first()
    check = [f"bin/vh check {p}"]
    # what the scenes need to be right: 02's seven layers and budget, and its sections after the frame commands (quick reads less: playbook/quick.md)
    own_page = engine_here(project, proj) == "page"   # no engine: the card (engines/page/README.md) instead of the type doc and the methods
    writing = [] if quick else [R_BUDGET, R_AUDIO_QA if has_sound(project, proj) else None, R_FACTS] if own_page else [
        R_LAYERS, R_BUDGET, R_PURE, R_SILENT, R_COLOUR, R_AUDIO_QA if has_sound(project, proj) else None, R_FACTS, R_PITFALLS,
        R_ROLES if long_film or proj["effort"] == "studio" else None]
    also = P.film_of(project)[1]
    named = film and film + (f" (also here: {P.also_here(project, also)})" if also else "")   # the film in a sentence

    def fill(what):
        """what, with the {…} the files it names still have in front of it; for the BRIEF, the blanks of its Output line, which
        bin/vh check holds the film to."""
        blank = output_blanks(proj["spec"].get("Output"))
        return ", ".join(f"fill {n} ({left[n]} {{…}} left: fill what this film uses, delete the lines it does not" + (f"; its Output line's {', '.join(blank)} too: bin/vh check holds the film to that line" if n == "BRIEF.md" and blank else "") + ")"
                         for n in what if n in left)

    def first_scenes():
        """What the first picture is made of: an edit list for a recap, or a cut, with no edit.json yet; else scenes."""
        chrome = hf_chrome_note(project, proj)
        if kind.get("scaffold") == "edit-list" and not (project / "edit.json").is_file():
            return ("write the cut as edit.json" if footage_edit(proj) else "write the photos and clips in their order as edit.json") + " (engines/EDIT.md), look at its frames, then render a draft" + chrome
        return "write the scenes, look at their frames, then render a draft" + chrome

    taught = [f"bin/vh know --lessons {p}"] if any_from_others(project) else []   # what the person's earlier films found, once the direction is set

    two_stop = not quick and not any(x["id"] == "2" for x in st)   # no storyboard stop: show it on gate ③'s page

    def template_left():
        """The film's files that are still the engine's template (tools/templatecheck.py: the example unchanged, or its
        placeholder marker left in), as a phrase; "" when none is. The BRIEF's blanks are said by fill()."""
        import templatecheck   # what bin/vh check fails the film on
        try:
            hit = [f for f in templatecheck.scan(project)["findings"] if f["what"] != "brief"]
        except Exception:   # a status that cannot tell says nothing of it: bin/vh check still fails the film
            return ""
        return ", ".join(dict.fromkeys(f["file"] for f in hit))

    def page():
        """The gate JSON's state: what to say about it, and the commands that send it."""
        f = project / "out" / "review" / f"gate-{key}.json"
        send = f"bin/vh gate {p} {key}"
        try:
            n = len(R.placeholders(json.loads(f.read_text(encoding="utf-8-sig")))) if f.is_file() else None
        except (OSError, ValueError):
            n = None
        if n:
            return f"fill out/review/gate-{key}.json ({n} placeholders left), then send it", [send]
        return (f"send the page for {s['name']}", [send]) if f.is_file() else (f"then the page for {s['name']}", [f"bin/vh gate {p} {key} --init", send])
    ideas = "if the direction is open, write your own ideas from the material in NOTES.md, then check bin/vh strategy near before choosing"
    effort = f"bin/vh effort {proj['effort']}"   # what this level does, item by item: run before the first stop's work (CLAUDE.md step 2)
    if key == "1":
        say, cmds = page()
        if any(c.endswith("--init") for c in cmds):   # the first stop, not begun: what this level does comes first
            cmds = [effort, *cmds]
        if later:
            cmds, say = [*cmds, later], f"{say}; the engine is not installed yet: {later} (it needs the network) before the scenes"
        own_only = quick and mine and "concept" not in own   # quick's concept is the agent's: a page only for what the person kept
        return out("agent", busy + "; ".join(x for x in (fill(["BRIEF.md"]), ideas, f"your own concept (a quick film's), then options for {mine} with a frame each" if own_only
                                                         else "concept cards that really differ, a frame each, and the outline (one viable direction: show one card and a line per alternative set aside; "
                                                         "the user's own words already settle the concept: no cards, "
                                                         "their words and 定了 under 关卡 ① in REVIEW.md, one message that says what you will make and where it stops, and carry on); "
                                                         "bin/vh gate's message tells the person where this film stops", say) if x),
                   cmds, ([page_doc, R_OWN_PAGE, R_TYPE, None if quick else R_CARDS] if own_page else
                          [R_QUICK if quick else None, *type_reads, R_TYPE, R_IDEAS, R_CARDS])
                   + [None if quick else R_STOPS, None if quick else R_DIRECTOR, R_PAGE, None if own_page else R_FRAMES])
    if key == "2":
        say, cmds = page()
        return out("agent", busy + "; ".join(x for x in (fill(["STYLE.md", "STORYBOARD.md"]), "the shots in shots.json, then their key frames and the rhythm chart", say) if x),
                   [f"bin/vh storyboard {p}", f"bin/vh rhythm {p}"] + cmds, [R_STOPS, R_READS, R_PAGE, R_ANIMATIC, R_LOOKDEV if proj["effort"] == "studio" else None, R_FRAMES, R_LONG if long_film else None, R_NARRATIVE if long_film else None])
    if key == "3":
        if fstate == "none":
            plan_first = "the shots and their reads in STORYBOARD.md or shots.json before the scenes (no stop for it: the person sees it on gate ③'s page)" if two_stop else ""
            return out("agent", busy + "; ".join(x for x in (fill(["BRIEF.md"]) if quick else fill(["STYLE.md", "STORYBOARD.md"]) if two_stop else "", plan_first, first_scenes()) if x),
                       [*taught, engine_setup(project, proj), frame_cmd(project, proj), render_cmd(project, proj, False)],
                       [*engine_docs(project, proj), R_READS if two_stop else None, None if own_page else R_FRAMES, *writing, R_LONG if long_film else None])
        if fstate in ("unchecked", "stale"):
            return out("agent", busy + f"check {named} and look at its contact sheet", check + [f"bin/vh sheet {p}/{film}"], [R_BUDGET, R_FRAMES, R_PHONE, R_SILENT])
        if fstate == "failed":
            return out("agent", busy + f"fix what bin/vh check failed on {film}" + (": " + "; ".join(fails) if fails else ""), check, [R_SILENT])
        say, cmds = page()
        if quick:   # no reviewer here: only what the person kept
            return out("agent", busy + f"put {mine or 'what they asked to see'} to the person beside {film}; {say}", cmds, [R_PAGE])
        board = "; the storyboard goes on this page too, each shot passed unless the person says otherwise (bin/vh storyboard draws a frame a shot, and the page includes it)" if two_stop else ""
        return out("agent", busy + f"look at {film} as its audience: remake the weakest passage another way, keep the better one, and again until a new try no longer wins; then a fresh reviewer scores it and you fix what is worth fixing; on the page, what you changed yourself and what you like least{board}; {say}",
                   ([f"bin/vh storyboard {p}"] if two_stop else []) + cmds, [R_BETTER, R_SCORES, R_LAYERS, R_STOPS, R_PAGE])
    if s["kind"] != "deliver":
        say, cmds = page()
        return out("agent", busy + f"prepare {s['name']}{f' for {mine}' if mine else ''}, a stop the director mode asks for; {say}", cmds, [R_DIRECTOR, R_LOOKDEV if key == "E0" else None, R_PAGE])
    # delivery: quick's whole path, and the end of the others'
    if fstate == "none":
        unset = f"the engine is not installed yet: {later} (it needs the network) before the scenes" if later else None
        left_t = template_left()
        final = f"{left_t} is still the engine's template: {first_scenes()}, before the final" if left_t else "render the final"
        return out("agent", busy + "; ".join(x for x in (fill(["BRIEF.md"]), f"{ideas}; a short storyboard table, then {first_scenes()}" if quick else final, unset) if x),
                   [effort if quick else None, engine_setup(project, proj) or later, frame_cmd(project, proj) if left_t and not quick else None,
                    render_cmd(project, proj, not quick and not left_t)],
                   ([page_doc, *engine_docs(project, proj), R_TYPE, R_PHONE] if own_page else [R_QUICK, *type_reads, R_TYPE, *engine_docs(project, proj), R_PHONE]) if quick
                   else [*engine_docs(project, proj), None if own_page else R_FRAMES, *writing])
    if fstate in ("unchecked", "stale"):
        return out("agent", busy + f"check {named}" + (" and look at its contact sheet" if not is_final(film) else ""),
                   check + ([f"bin/vh sheet {p}/{film}"] if not is_final(film) else []), [R_PHONE] if quick else [])
    if fstate == "failed":
        return out("agent", busy + f"fix what bin/vh check failed on {film}" + (": " + "; ".join(fails) if fails else ""), check, [R_SILENT])
    if s.get("again"):   # sent once, the film changed since and passes: the copy to upload is made anew
        return out("agent", busy + f"{s['note']}; deliver it again before it goes up", [f"bin/vh deliver {p}/{s['again']}"], [R_SAID])
    if not is_final(film):
        left_t = template_left()
        if left_t:   # a draft made from the template (checked before this rule, or by hand): the film comes before the final
            return out("agent", busy + f"{left_t} is still the engine's template: {first_scenes()}; then check it again (bin/vh check fails the template)",
                       [frame_cmd(project, proj), render_cmd(project, proj, False), f"bin/vh check {p}"], [*engine_docs(project, proj), None if own_page else R_FRAMES])
        manim = engine_here(project, proj) == "manim"   # its film lands in media/videos/<scene>/1080p30/, by the scene's name
        return out("agent", busy + (f"this is Manim's draft: render it at high quality ({manim_quality(proj, True).split(' --')[0]})" if manim else "render the final at delivery quality")
                   + ", put the sound on when it has any (bin/vh mix, qa, mux), and check it",
                   [render_cmd(project, proj, True), f"bin/vh check {p}" if manim else f"bin/vh check {p}/out/final.mp4"], [R_SOUND])
    return out("agent", busy + "the final passes bin/vh check: go through what the person said, line by line against the film (NOTES.md, 交付核对), then bin/vh deliver makes the copy to upload",
               [f"bin/vh deliver {p}/{film}"], [R_SAID])


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="bin/vh status", description=__doc__.split("\n\n")[0],
                                 usage="bin/vh status <project> [--json] [--light]  |  bin/vh status --words [--json]")
    ap.add_argument("project", nargs="?", help="project folder (or a file inside it), or its name under projects/")
    ap.add_argument("--json", action="store_true", help="every field, as JSON (version 1)")
    ap.add_argument("--light", action="store_true", help="the quick read bin/vh projects takes of each film: assets, cast and research are null")
    ap.add_argument("--words", action="store_true", help="the words the now line is made of (tools/standing.py's WORDS), zh and en; no project")
    a = ap.parse_args(argv)
    if a.words:
        if a.project or a.light:
            ap.error("--words takes no project, nor --light")
        if a.json:
            print(json.dumps({"version": 1, "tool": "bin/vh status", "words": standing.WORDS}, ensure_ascii=False, indent=1))
        else:
            for k, v in standing.WORDS.items():
                print("\t".join((k,) + tuple(v)))
        return 0
    if not a.project:
        ap.error("the following arguments are required: project")
    p = Path(a.project).expanduser()
    project = G.project_of(p) if p.exists() else None
    if project is None:
        project = R.find_project(a.project)
        if project is None:
            jsonerr.mark("no_project")
            return 2
        if not (project / "BRIEF.md").is_file():
            return jsonerr.fail("no_project", f"status: {project} is not a project (no BRIEF.md)")
    out = collect(project, light=a.light)
    import packs_lock

    if note := packs_lock.warning(project):
        out["pack_lock_warning"] = note
    if a.json:
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return 0
    show(out, time.time())
    return 0


def media(project):
    """What a client plays and scrubs, as paths from the project; only what is there. The current film (the newest current version, else
    what bin/vh check takes), its proxy, thumbs and peaks (bin/vh proxy, thumbs, peaks), and which of those were made of another
    film (stale: size and time, as they keep them; bin/vh proxy, thumbs and peaks make them anew). No hash, no ffprobe."""
    film, versioned = P.current_film(project)
    out = {"film": None, "version": None, "from": None, "proxy": None, "thumbs": None, "peaks": None, "stale": []}
    if film is None:
        return out
    path = rel(project, film)
    out.update(film=path, version=P.current_version(project, film), **{"from": "versions" if versioned else "newest"})
    d, name = P.out_dir(film, project, None), P.name_of(film, project)
    now = P.ident(film)
    for key, f, record in (("proxy", d / f"{name}.mp4", d / f"{name}.mp4.json"), ("thumbs", d / f"{name}.thumbs" / "thumbs.json", d / f"{name}.thumbs" / "thumbs.json"),
                           ("peaks", d / f"{name}.peaks.json", d / f"{name}.peaks.json")):
        if key == "peaks" and not f.is_file():   # another --bins, when that is what there is
            f = record = next(iter(sorted(d.glob(f"{glob.escape(name)}.peaks-*.json"))), f)
        if f.is_file():
            out[key] = rel(project, f)
            j = load(record)
            if not j or j.get("source_ident") != now:
                out["stale"].append(key)
    return out


def collect(project, now=None, light=False):
    """Everything bin/vh status says of a project, as its --json. Reads only, prints nothing. light leaves out what a list of
    projects does not show and that takes the most on a large project: the asset ledger, the cast and the research (null)."""
    now = time.time() if now is None else now
    proj = basics(project)
    rv = project / "REVIEW.md"
    review_text = G.strip_comments(G.read(rv)) if rv.is_file() else ""
    review_mtime = rv.stat().st_mtime if rv.is_file() else 0
    no_record = not rv.is_file() and proj["effort"] != "quick"   # made before the templates had one: nothing to read
    paused = reader._history(review_text)[1] if review_text else False
    unsettled = own_unsettled(project, proj)
    asked = director_stops(proj["director"]) | {v for v in unsettled.values() if v}
    # Use one snapshot for the stations, open items, next move and the client's now line. A hand-over can
    # happen during status, and only a decision naming that submission settles it, not a later round.
    subs, took, decisions = feedback_records(project), F.taken(project), F.answered(project, review_text)
    pending, rounds = F.pending(subs, took, decisions)
    proposal = G.current_plan(project, review_text, subs) if proj["effort"] != "quick" else None
    st, cur = stops(project, review_text, review_mtime, proj["effort"], asked, proj["lang"], no_record,
                    subs=subs, consumed=took, decisions=decisions)
    if proposal:
        import plan_review
        first = next(s for s in st if s["id"] == "1")
        state = proposal["state"]
        approved = state == "approved" and rv.is_file()
        if not approved:
            for s in st:
                if s is not first and s["state"] == "waiting_person":
                    s["state"] = "not_started"
        first["record"].update(decided=approved, said=approved, concept_on_record=approved,
                               concept_from="REVIEW.md" if approved else None, concept=None)
        first["state"] = "done" if approved else "waiting_person" if state == "waiting" else "waiting_agent"
        first["note"] = {
            "revise": "revise the plan, note the response under Handled: (已处理：) on this submission in REVIEW.md, then publish a new plan round and wait for approval",
            "stale": plan_review.stale_note(proposal) if state == "stale" else None,
            "draft": "finish the plan and publish it with bin/vh gate --page",
        }.get(state)
        if state == "stale" and R.refusal(project, proposal["round"]) is not None:
            first.update(state="in_progress", note="bin/vh gate refused this page; fix it and send it again")
    # in_progress: the first stop with nothing yet after the last one that has something (a skipped stop has nothing of
    # its own), once every stop before it is done or skipped; the ones passed over, and those after a stop that still
    # waits, stay not_started
    last = max((i for i, s in enumerate(st) if s["state"] not in (None, "skipped")), default=-1)
    frontier = next((i for i, s in enumerate(st) if i > last and s["state"] is None), None)
    clear = frontier is not None and all(s["state"] in ("done", "skipped") for s in st[:frontier])
    for i, s in enumerate(st):
        if s["state"] is None:
            s["state"] = "in_progress" if i == frontier and clear else "not_started"
    # delivery: bin/vh deliver's records, or the final film checked and passing
    deliveries = []
    for top in ("out", "media"):
        base = project / top
        for rec in (base.rglob("*.deliver.json") if base.is_dir() else []):
            j = load(rec)
            if j and text(j.get("output")):
                master = (rec.parent / j["master"]).resolve() if text(j.get("master")) else None
                try:   # another film at the master's path since: by size (a copied project keeps the bytes, not the times)
                    changed = isinstance(j.get("master_size"), int) and master is not None and master.stat().st_size != j["master_size"]
                except OSError:   # moved away: nothing newer to send
                    changed = False
                deliveries.append({"record": rel(project, rec), "output": rel(project, rec.parent / j["output"]),
                                   "master": rel(project, master) if master else None, "time": text(j.get("time")), "master_changed": changed})
    vids = renders(project)
    checks = check_records(project)
    by_video = {}
    for r, p in checks:
        if r["video"]:
            by_video.setdefault(r["video"], (r, p))
    finals = [(v, s) for v, s in vids if is_final(rel(project, v))]
    passing = [c[0] for v, s in finals if (c := by_video.get(rel(project, v))) and c[0]["verdict"] == "pass" and not film_changed(c[0], s)]
    final_ok = bool(passing)
    recorded = [] if no_record else final_on_record(review_text)   # a final film REVIEW.md records: delivered, then moved off this machine
    gates_through = all(s["state"] in ("done", "skipped") for s in st)
    g3 = next((s for s in st if s["id"] == "3"), None)
    g3_through = g3 is not None and g3["state"] in ("done", "skipped")   # delivered: the person has seen the draft (or waived it)
    ended = None if (deliveries or final_ok or recorded) or not (g3_through or no_record) else legacy_end(project)   # a film from before the delivery record
    shipped = bool(deliveries or final_ok or recorded or ended)
    sent = max(deliveries, key=lambda x: x["time"] or "", default=None)
    again = sent if sent and sent["master_changed"] else None   # the film changed after its copy was made: that copy is the earlier film
    deliver = {"id": "deliver", "name": "交付" if proj["lang"] == "zh" else "Delivery", "kind": "deliver", "pages": [], "page": None,
               "current": False, "record": None, "feedback": None, "note": None,
               "state": "done" if ((shipped and g3_through) or ended) and not again else "no_record" if no_record else "in_progress" if gates_through else "not_started"}
    if again:
        deliver["again"] = again["master"]
    if shipped:
        films = []
        if deliveries:
            what, when, films = f"bin/vh deliver: {sent['output']}", sent["time"], [sent["output"]]
        elif final_ok:
            best = max(passing, key=lambda c: ("silent" not in Path(c["video"]).stem.lower(), c.get("t") or 0))
            what, when, films = "the final film passed bin/vh check", text(best.get("at")), [best["video"]]
        elif recorded:
            when, films = recorded[-1]
            gone = not any((project / f).exists() for f in films)
            what = f"REVIEW.md records the final film ({', '.join(films)}, {when})" + ("; it is not on this machine now" if gone else "")
        else:
            when, films = ended["date"], ended["films"]
            what = "LESSONS.md is written: the film ended (made before the delivery record" + (f"; finalised {when}" if when else "") + ")" \
                + (f"; its final film ({', '.join(films)}) is not on this machine now" if films and not any((project / f).exists() for f in films) else "")
        deliver["delivered"] = {"date": (when or "")[:10] or None, "films": films}   # the day it went out and the film
        deliver["note"] = f"{again['master']} changed after bin/vh deliver made {again['output']} from it: that copy is the earlier film" if again and g3_through \
            else what if deliver["state"] == "done" else f"{what} (no REVIEW.md says whether gate ③ was passed)" if no_record \
            else f"{what}, but gate ③ is not decided yet: the delivery counts once it is"
        if deliver["state"] == "done" and not (proposal and proposal["state"] == "waiting"):
            outlived(project, st, went_out(recorded, ended))
    st.append(deliver)
    # the activity log: what runs now (and who is only waiting), and the last runs
    runs, _ = activity.runs(activity.read(project), now)
    running = [r for r in runs if r["state"] == "running"]
    working = [r for r in running if r["cmd"] not in LISTENING]
    listening = [r for r in running if r["cmd"] in LISTENING]
    recent = [r for r in runs if r["state"] in ("ok", "failed", "gone")][-5:]
    # the current review page and any previously saved feedback
    cur_stop = next((s for s in st if s["current"]), None)
    # open review items: a submission's change / ask items whose REVIEW.md section has no decision yet
    open_items = []
    for f, j in subs:
        if f.name in decisions:
            continue
        for it in j.get("items") if isinstance(j.get("items"), list) else []:
            if isinstance(it, dict) and it.get("status") in ("change", "ask") and isinstance(it.get("target"), str):
                try:   # the label as REVIEW.md shows it (a span with its times)
                    label = F.readable(dict(it, label=it.get("label") or it["target"]), j.get("lang"))
                except (KeyError, TypeError, ValueError):
                    label = text(it.get("label")) or it["target"]
                open_items.append({"round": text(j.get("round")), "file": rel(project, f), "target": it["target"], "status": it["status"],
                                   "label": str(label), "text": (text(it.get("text")) or "")[:200]})
    warnings = []
    _, todo = reader._facts(reader.strip_comments(reader._read(project / "NOTES.md", warnings)), warnings)
    facts = [x["text"] for x in todo if not x["done"] and not x["text"].startswith("{")]   # not the template's {claim} line
    unread = [{"round": j["round"], "file": rel(project, f), "late": late, "submitted_at": j["submitted_at"],
               "items": len(j["items"]) if isinstance(j.get("items"), list) else 0,
               "decisions": len(j["decisions"]) if isinstance(j.get("decisions"), dict) else 0}
              for f, j, late in pending]
    unrecorded = ""
    if rounds and not unread:
        unrecorded = f"review the feedback already handed over for round {', '.join(rounds)} and record each outstanding decision in REVIEW.md"
    if proposal and proposal["state"] == "revise" and rounds == [proposal["round"]]:
        unrecorded = first["note"]
    # who is waited on, and the next step in one line
    waiting = [s for s in st if s["state"] == "waiting_person"]
    agent = [s for s in st if s["state"] in ("waiting_agent", "in_progress")]
    if paused:
        waiting_on, nxt = "person", "paused (REVIEW.md): the person resumes it"
    elif not unread_covered(st, unread):
        waiting_on, nxt = "agent", f"the agent: read the person's notes no agent has taken yet (round {unread_line(unread)})"
    elif unrecorded:
        waiting_on, nxt = "agent", f"the agent: {unrecorded}"
    elif waiting:
        s = waiting[0]
        waiting_on, nxt = "person", f"the person: review {s['name']} on " + (s["page"] or "the chat")
    elif deliver["state"] == "done" and not working:   # it went out: an older stop's gap waits for no one
        waiting_on, nxt = "nobody", "delivered"
    elif no_record:
        waiting_on, nxt = ("agent", f"the agent: {working[0]['cmd']} is running") if working else \
            ("unknown", "no REVIEW.md: this project keeps no review record (made before the templates had one)")
    elif agent or working:
        waiting_on = "agent"
        s = agent[0] if agent else None
        nxt = ("the agent: " + (s["note"] or f"work towards {s['name']}")) if s else f"the agent: {working[0]['cmd']} is running"
    elif deliver["state"] == "done":
        waiting_on, nxt = "nobody", "delivered"
    else:
        waiting_on, nxt = "agent", "the agent: carry on"
    # the versions of the project's films (bin/vh versions): null before the first render or patch recorded one
    vers = None
    if (V.store(project) / V.RECORD).is_file() or (project / ".ovh" / "keeps.json").is_file():
        try:
            L = V.listing(project)
            vers = {"record": L["record"], "keep": L["keep"], "current": L["current"], "kept_bytes": L["kept_bytes"],
                    "stamp": L.get("stamp"), "last_switch": L.get("last_switch"), "keeps": L.get("keeps"),
                    "list": [{k: x.get(k) for k in ("id", "at", "t", "film", "file", "state", "made_by", "from", "note", "changed", "frames",
                                                     "pixels", "check", "snapshot", "editable", "editable_why", "held_by")
                              if k not in ("editable_why", "held_by") or x.get(k) is not None} for x in L["versions"]]}
        except (ValueError, OSError) as e:
            vers = {"error": str(e)}
    cur_of = {f: i for f, i in (vers or {}).get("current", {}).items()}
    assets = cast = research = None
    if not light:
        # the material on record (bin/vh assets, tools/assets/uses.py): how many, the licences not cleared, what the films loaded
        # that the ledger lacks, and the spend against the budget; a ledger that cannot be read is said, never a failure
        try:
            from assets import uses as U
            assets = U.overview(project)
        except Exception as e:
            assets = {"error": f"the asset ledger could not be read ({e})"}
        # the cast's settled references (bin/vh cast, tools/cast.py's overview): files only, never a failure
        try:
            import cast as CA
            cast = CA.overview(project)
        except Exception as e:
            cast = {"error": f"cast/ could not be read ({e})"}
        # the research on record (bin/vh scout, bin/vh ref; tools/scout/scout.py's overview): files only, never a failure
        try:
            from scout import scout as S
            research = S.overview(project)
        except Exception as e:
            research = {"error": f"research/ could not be read ({e})"}

    def vinfo(v, s):
        side = V.picture_record(v)
        dl = load(str(v) + ".deliver.json")
        c = by_video.get(rel(project, v))
        return {"path": rel(project, v), "size": s.st_size, "mtime": iso(s.st_mtime), "t": round(s.st_mtime, 3),
                "render": render_info(side) if side else None,
                "patches": len(side["patches"]) if side and isinstance(side.get("patches"), list) else 0,
                "delivery": {"master": text(dl.get("master")), "time": text(dl.get("time"))} if dl else None,
                "check": check_summary(project, *c) if c else None, "version": cur_of.get(rel(project, v))}
    plan = G.plan_of(project)
    out = {"version": 1, "project": {key: val for key, val in proj.items() if key != "_type"}, "paused": paused, "waiting_on": waiting_on, "next": nxt, "stations": st,
           "stops": {"gates": plan["gates"], "checkpoints": plan["checkpoints"], "line": plan["line"], "costly": [c["say"] for c in plan["costly"]],
                     "kept": plan["kept"], "note": G.plan_note(plan)},
           "review": {"current": cur, "plan": proposal, "page": cur_stop["page"] if cur_stop else None, "desk": None, "unread": unread,
                      "taken": {k: {"t": v.get("t"), "program": v.get("program"), "by": v.get("by")} for k, v in took.items()},
                      "revisions": F.listing(project)},   # a few small records: the space's card says when a change waits for review
           "open": {"review_items": open_items, "facts_to_verify": facts},
           "renders": [vinfo(v, s) for v, s in vids[:10]], "deliveries": deliveries, "versions": vers,
           "check": check_summary(project, *checks[0]) if checks else None, "assets": assets, "cast": cast, "research": research,
           "activity": {"running": working, "listening": listening, "recent": recent, "key_stop": standing.key_stop(runs)},   # (the whole log: a stop for an API Key nothing settled)
           "media": None, "next_step": None, "now": None, "plan": None, "holder": None}
    if install := hyperframes_install(project, proj):
        out["hyperframes"] = dict(install.record(), note=install.message())
    try:   # what cannot be read is said, never a failure of status
        out["media"] = media(project)
    except Exception as e:
        out["media"] = {"film": None, "version": None, "from": None, "proxy": None, "thumbs": None, "peaks": None, "stale": [], "error": f"{type(e).__name__}: {e}"}
    # Use the same outstanding decisions in the person's plan and the agent's instructions.
    own = open_choices(st, unsettled)
    try:   # not the command that asks (bin/vh new); what cannot be worked out is said, never a failure of status
        out["next_step"] = next_step(project, proj, st, paused, no_record, [r for r in working if r.get("run") != os.environ.get("OVH_ACTIVITY_RUN")],
                                     by_video, unread, unrecorded, own=own, proposal=proposal)
    except Exception as e:
        out["next_step"] = {"who": "unknown", "do": f"the next step could not be worked out ({e})", "commands": [], "read": [], "unfilled": {}}
    try:   # where it stands for the person, in a sentence (tools/standing.py): what Studio says too
        out["now"] = standing.of(project, out, now, pending, rounds if unrecorded else ())
    except Exception as e:
        out["now"] = {"code": "unknown", "who": "unknown", "say": standing.both("unknown"), "more": {"zh": str(e), "en": str(e)},
                      "short": standing.both("unknown.short"), "act": {"kind": "none"}, "facts": {"paths": []}}
    try:
        out["plan"] = standing.plan_line(out, own)
    except Exception:
        out["plan"] = None
    try:   # who is open on the film, by name, and whether outside Studio's window: who picks the person's notes up
        out["holder"] = standing.holder(project, out, now)
    except Exception:
        out["holder"] = None
    return out


def show(o, now):
    p = o["project"]
    spec = p["spec"]
    m = re.search(r"\d{3,4}\s*[x×]\s*\d{3,4}", spec.get("Output") or "")   # the frame size, however the line is written
    watch = (spec.get("Watch on") or "").split()
    head = " · ".join(x for x in (p["title"], p["type"], p["effort"], f"director {p['director']}" if p["director"] != "default" else "",
                                   m.group(0) if m else "", watch[0] if watch and "{" not in watch[0] else "") if x)
    print(head)
    if o.get("hyperframes"):
        print(o["hyperframes"]["note"])
    print(f"stops: {o['stops']['note']}")
    if o.get("pack_lock_warning"):
        print(o["pack_lock_warning"])
    w = max(len(s["name"]) for s in o["stations"])
    for s in o["stations"]:
        bits = [STATE_WORDS[s["state"]]]
        if s["state"] in ("waiting_person", "waiting_agent") and s["page"]:
            bits.append(s["page"])
        if s["note"]:
            bits.append(s["note"])
        print(f"  {STATE_MARK[s['state']]} {s['name']:<{w}}  {' · '.join(bits)}")
    print(f"waiting on: {o['waiting_on']} — {o['next']}")
    n = o["next_step"]
    print(f"next: {n['who']} — {n['do']}")
    if n["commands"]:
        print("  run: " + " · ".join(n["commands"]))
    if n["read"]:
        print("  read: " + " · ".join(n["read"]) + "  (with a #section: bin/vh know --show \"<file>#<section>\" prints it; without: the whole file)")
    nw = o.get("now") or {}
    if nw.get("say") and nw.get("code") not in ("idle", "setup", "agent_open", "agent_outside", "no_record", "unknown"):   # the person's words, as Studio says them
        # (tools/standing.py), when they say more than next: does; the view stays short (plan: is in --json and in Studio)
        print(f"now: {nw['say']['en']}")
        if nw.get("more"):
            print(f"  {nw['more']['en']}")
    un = (o.get("review") or {}).get("unread") or []
    if un:   # the person's notes nobody took: said on a line of their own, whatever the next step is
        print(f"unread: {len(un)} saved submission(s) no agent has taken yet: round {unread_line(un)} "
              "(see REVIEW.md and the saved feedback files)")
    ri, fv = o["open"]["review_items"], o["open"]["facts_to_verify"]
    if ri or fv:
        print("open: " + " · ".join(x for x in (f"{len(ri)} review item(s) (round {', '.join(dict.fromkeys(str(i['round']) for i in ri))})" if ri else "",
                                               f"{len(fv)} fact(s) to verify (NOTES.md)" if fv else "") if x))
    bits = []
    if o["renders"]:
        r = o["renders"][0]
        rd = r["render"]
        d = ([f"{rd['frames']} frames"] if rd and rd.get("frames") is not None else []) \
            + ([f"{rd['pixels'][0]}x{rd['pixels'][1]}"] if rd and rd.get("pixels") else [])
        bits.append(f"last render {r['path']} ({r['mtime'][5:16].replace('T', ' ')}" + (", " + " ".join(d) if d else "") + ")")
    c = o["check"]
    if c and c.get("verdict"):
        n = c.get("counts") or {}
        bits.append(f"last check {c['verdict']} on {c['video']} ({n.get('fail', 0)} fail, {n.get('warn', 0)} warn"
                    + (", the video changed since" if c.get("stale") else "") + ")")
    if bits:
        print(" · ".join(bits))
    a = o.get("assets") or {}
    bud = a.get("budget") or {}
    if a.get("ledger") or bud.get("spent") or bud.get("limit") or bud.get("unlimited") or a.get("error"):
        try:
            from assets import budget
            money = budget.line(Path(o["project"]["path"]))
        except Exception:   # tools/assets could not be read (said in a["error"])
            money = ""
        bits = [f"{a.get('records', 0)} on record"] + [x for x in (
            f"{a['uncleared']} not cleared" + (f" ({a['not_taken']} not taken under {a['policy']})" if a.get("not_taken") else "") if a.get("uncleared") else "",
            f"{a['unregistered']} loaded but not on record" if a.get("unregistered") else "", f"{a['aigc']} AI-generated" if a.get("aigc") else "") if x]
        print("assets: " + ", ".join(bits) + (f" · {money}" if money else "") + (f" · {a['error']}" if a.get("error") else "") + " (bin/vh assets)")
    ca = o.get("cast") or {}
    if ca.get("entries") or ca.get("error"):
        kinds = ", ".join(f"{n} {k}{'' if n == 1 else 's'}" for k, n in sorted((ca.get("by_kind") or {}).items()))
        print("cast: " + (ca["error"] if ca.get("error") else f"{ca['entries']} entr{'y' if ca['entries'] == 1 else 'ies'} ({kinds}), {ca.get('final', 0)} settled"
              + (f", {ca['failures']} failure{'' if ca['failures'] == 1 else 's'} in its check" if ca.get("failures") else "")) + " (bin/vh cast)")
    rs = o.get("research") or {}
    sc, hot, refs, web = rs.get("scout") or {}, rs.get("hot") or {}, rs.get("refs") or {}, rs.get("web") or {}
    bits = [x for x in (
        f"{sc['records']} scout record{'s' if sc['records'] != 1 else ''} ({sc['latest']} looked at"
        + (f", {sc['films']} your own" if sc.get("films") else "") + ")" if sc.get("records") else "",
        f"hot lists on {hot['days']} day{'s' if hot['days'] != 1 else ''} (the last {hot['last']})" if hot.get("days") else "",
        f"{refs['records']} reference{'s' if refs['records'] != 1 else ''}" if refs.get("records") else "",
        f"{web['records']} web page{'s' if web['records'] != 1 else ''} kept" if web.get("records") else "",
        refs.get("error") or "", web.get("error") or "", rs.get("error") or "") if x]
    if bits:
        print("research: " + " · ".join(bits) + " (bin/vh scout, bin/vh ref, bin/vh web)")
    vs = o.get("versions") or {}
    if vs.get("list"):
        kept = sum(1 for x in vs["list"] if x["state"] == "kept")
        print("versions: " + (", ".join(f"{i} current at {f}" for f, i in vs["current"].items()) or "none current")
              + (f" · {kept} kept" if kept else "") + " (bin/vh versions)")
    elif vs.get("error"):
        print(f"versions: {vs['error']}")
    rv = o["review"].get("revisions") or []
    if rv:
        pending = sum(r["state"] == "pending" and r["available"] for r in rv)
        print(f"revisions: {pending} awaiting review · {len(rv)} recorded")
    for r in o["activity"]["running"]:
        pr = r.get("progress") or {}
        print(f"running: {r['cmd']} {' '.join(str(x) for x in r['args'][1:4])}".rstrip()
              + f" ({int(now - r['start'])} s" + (f", {pr['done']}/{pr.get('total', '?')} {pr.get('unit', '')}".rstrip() if pr.get("done") is not None else "") + ")")


if __name__ == "__main__":
    try:
        sys.exit(jsonerr.guard(lambda: main(sys.argv[1:])))
    except BrokenPipeError:
        sys.exit(0)
