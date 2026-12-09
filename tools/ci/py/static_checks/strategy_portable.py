"""Exercise the native strategy CLI with isolated projects and ledgers."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
import schemalite  # noqa: E402
import strategy  # noqa: E402

SCHEMAS = ROOT / "tools" / "schemas"
RECORD = schemalite.load(SCHEMAS / "strategy.schema.json")


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def write_json(path, data):
    write(path, json.dumps(data, ensure_ascii=False))


def run(*args, rc=0):
    result = subprocess.run([sys.executable, str(ROOT / "tools" / "cli.py"), "strategy", *map(str, args)],
                            cwd=ROOT, capture_output=True, encoding="utf-8", stdin=subprocess.DEVNULL, timeout=30)
    assert result.returncode == rc, f"{args}: exit {result.returncode}, wanted {rc}\n{result.stdout}\n{result.stderr}"
    return result


def checked(schema, data):
    assert not schemalite.problems(schema, data) and not schemalite.undeclared(schema, data), data


def output(command, *args):
    result = run(command, *args, "--json")
    data = json.loads(result.stdout)
    checked(schemalite.load(SCHEMAS / "output" / f"strategy-{command}.schema.json"), data)
    assert result.stderr.strip(), result
    return data


def failure(*args, code="usage", rc=2):
    plain = run(*args, rc=rc)
    assert not plain.stdout and plain.stderr.strip(), plain
    result = run(*args, "--json", rc=rc)
    data = json.loads(result.stdout)
    checked(schemalite.load(SCHEMAS / "output" / "error.schema.json"), data)
    assert data["error"]["code"] == code and result.stderr.strip(), result


def chinese_project(project):
    write(project / "BRIEF.md", """# BRIEF：信号的旅程

## Spec
- Platform / audience: a public feed
- Language: zh-CN, narration: guide track

## Content
### Strategy
- **目的：** 让观众解释延迟
- Speaker: 测试台上的工程师 <!-- 隐藏注释 -->
- 观众和情境：在实验室上课的学生
- Source material: 波形图
- Specifics: {fill in: evidence}
- 素材：记录表
- 时间由谁定：实验的三次读数
- 领域与红线：无
- 一句话：量到传播时间
- 会问的问题：延迟从哪里来？
- Concept (one line): 跟着信号走
<!-- - Purpose: ignored -->

## TYPE
- Type doc: video-types/01-math-science-explainer.md
""")
    write_json(project / "out/review/gate-1.json", {
        "decisions": [{"id": "palette", "options": [{"id": "P1"}]},
                      {"id": "concept", "options": [{"id": "A", "label": "从远处讲", "pro": "先定位"},
                                                    {"id": "B", "label": "从实验台讲", "pro": "先读示波器\n再看时钟"}]}],
        "critic": {"pick": "A", "summary": "让读数先出现。\n随后解释时钟。"},
    })
    write(project / "REVIEW.md", """# REVIEW
## 关卡 ① 之前：准备
- 原话：不要用这一行
- 定了：立意卡 A
## 关卡 ① 立意和大纲
- 原话：“选 B，先看读数。”
- 定了：立意卡 B　改了：替换开场
- 策略复核：倾向 B · 与人的选择一致
## 关卡 ② 分镜
- 改了：这一条属于分镜
## 关卡 ③ 初版
- 原话：听到了
- 定了：保留　改了：缩短图表停留。
""")
    write(project / "NOTES.md", "## 策略复核与观众读稿\n- 策略复核 · 已有摘要时用关卡上的版本\n")


def english_project(project):
    write(project / "BRIEF.md", """# BRIEF — Signals after dark

## Spec
- Platform / audience: students in a lab
- Language: en, narration: a recorded explanation

## Content
- Purpose: Explain why light takes time
- Speaker: demo host
- Audience: 待定
- Domain: cite measurements
- Source material: a stopwatch
- Concept: Follow the test pulse

## TYPE
- Type doc: @examples/lab:demo-explainer
""")
    pack = project / ".ovh" / "packs" / "examples" / "lab"
    write_json(pack / "pack.json", {"version": 1, "id": "@examples/lab", "name": "Lab films", "pack_version": "1.0.0",
                                    "tier": "draft", "kinds": ["types"], "license": "CC0-1.0",
                                    "requires": {"format": 1, "interface": 8}, "network_at_render": False})
    kind = pack / "types" / "demo-explainer"
    write(kind / "TYPE.md", "# Demo explainer\n")
    shutil.copyfile(SCHEMAS / "fixtures" / "types.good-pack.json", kind / "type.json")
    write_json(project / "out/review/gate-1.json", {
        "decisions": [{"id": "approach", "options": ["L1", {"id": "H2", "label": "Follow the pulse"}]}],
        "critic": {"pick": "L1"},
    })
    write(project / "REVIEW.md", """# REVIEW
## Gate 1 concept and outline
- Verbatim:
  > Go with Card H2.
  > Keep the measurement in the opening.
- Decided: {fill in: decision}
## Gate 3 first draft
- Verbatim:
  ```text
  Leave a breath after the result.
  ```
""")
    write(project / "NOTES.md", "## 策略复核与观众读稿\n- 策略复核 · Lead with the measurement.\n")


def check_add_and_list(tmp):
    chinese = tmp / "projects" / "2026-12-09-orbit"
    chinese_project(chinese)
    result = output("add", "orbit")
    ledger_dir = tmp / "ledger 默认"
    ledger_path = ledger_dir / "ledger.jsonl"
    assert result["ledger"] == ledger_dir.as_posix(), result
    rec = result["record"]
    checked(RECORD, rec)
    assert (rec["id"], rec["project"], rec["title"], rec["type"]) == (
        "orbit", chinese.as_posix(), "信号的旅程", "01-math-science-explainer"), rec
    assert rec["axes"] == {"purpose": "让观众解释延迟", "speaker": "测试台上的工程师", "audience": "在实验室上课的学生",
                           "material": "波形图 · 记录表", "time_source": "实验的三次读数", "boundaries": ""}, rec
    assert (rec["takeaway"], rec["core_question"]) == ("量到传播时间", "延迟从哪里来？"), rec
    assert rec["cards"] == [{"id": "A", "label": "从远处讲", "summary": "先定位"},
                            {"id": "B", "label": "从实验台讲", "summary": "先读示波器 再看时钟"}], rec
    assert rec["chosen"] == {"card": "B", "concept": "立意卡 B", "words": "选 B，先看读数。"}, rec
    assert rec["critic"] == {"pick": "B", "summary": "让读数先出现。 随后解释时钟。", "agreed": True}, rec
    assert rec["gate3_changes"] == "缩短图表停留。" and rec["post"] is None, rec
    assert json.loads(ledger_path.read_text(encoding="utf-8")) == rec
    log = chinese / ".ovh" / "activity.jsonl"
    activity = log.read_bytes()
    assert b'"strategy"' in activity, activity
    assert output("near", chinese)["matches"] == []
    assert output("list")["agreement"] == {"compared": 1, "agreed": 1, "rate": 1.0}
    assert log.read_bytes() == activity

    english = tmp / "projects" / "2026-12-09-signal lab"
    english_project(english)
    rec = output("add", english)["record"]
    assert (rec["id"], rec["title"], rec["type"]) == ("signal-lab", "Signals after dark", "@examples/lab:demo-explainer"), rec
    assert (rec["axes"]["audience"], rec["axes"]["time_source"], rec["axes"]["boundaries"]) == (
        "students in a lab", "a recorded explanation", "cite measurements"), rec
    assert rec["chosen"] == {"card": "H2", "concept": "Follow the test pulse", "words": "Go with Card H2.\nKeep the measurement in the opening."}, rec
    assert rec["critic"] == {"pick": "L1", "summary": "Lead with the measurement.", "agreed": False}, rec
    assert rec["gate3_changes"] == "Leave a breath after the result.", rec
    assert [card["id"] for card in rec["cards"]] == ["L1", "H2"], rec

    extra_ledger = tmp / "other ledger 空格"
    request = "Trace a test pulse.\u2028Show the reading."
    override = output("add", english, "--ledger", extra_ledger, "--id", "lab-recap", "--request", request,
                      "--chosen-card", "L1", "--rejected", "H2: Extra setup: second take", "--rejected", "H3:Missing data",
                      "--critic-pick", "L1", "--critic-agreed", "unknown", "--gate3-changes", "Kept the pause",
                      "--post-views", "0", "--post-notes", "First screening")["record"]
    assert override["request"] == request and override["id"] == "lab-recap", override
    assert override["chosen"]["card"] == "L1" and override["critic"] == dict(rec["critic"], agreed=None), override
    assert override["rejected"] == [{"card": "H2", "reason": "Extra setup: second take"}, {"card": "H3", "reason": "Missing data"}], override
    assert override["gate3_changes"] == "Kept the pause" and override["post"] == {"views": 0, "notes": "First screening"}, override
    listing = output("list", "--ledger", extra_ledger)
    assert listing["records"] == [override] and listing["agreement"] == {"compared": 0, "agreed": 0, "rate": None}, listing
    listing = output("list")
    assert listing["agreement"] == {"compared": 2, "agreed": 1, "rate": 0.5} and listing["count"] == 2, listing

    ledger_path.write_bytes(ledger_path.read_bytes() + b'{"id":"signal-lab"}\n["unfinished"')
    updated = output("add", "orbit", "--request", "An updated request", "--critic-agreed", "no")["record"]
    raw = run("list", "--json")
    assert raw.stderr.count("skipped") == 2 and "Traceback" not in raw.stderr, raw
    listing = output("list")
    assert listing["records"] == [updated, rec] and listing["agreement"] == {"compared": 2, "agreed": 0, "rate": 0.0}, listing
    assert "Critic agreement 0/2" in run("list").stdout
    lines = [line for line in ledger_path.read_text(encoding="utf-8").split("\n") if line]
    assert len(lines) == 5, lines
    for i in (0, 1, 4):
        checked(RECORD, json.loads(lines[i]))
    checked(RECORD, override)

    with (english / "REVIEW.md").open("a", encoding="utf-8") as file:
        file.write("\n## Gate 1 follow-up\n- Strategy critic: Pick: H2, agreed: no\n")
    rec = output("add", english, "--ledger", extra_ledger)["record"]
    assert rec["critic"]["pick"] == "H2" and rec["critic"]["agreed"] is False, rec
    for text in ("Pick H2 · no animation in the opening", "Pick L1 or H2"):
        write(english / "REVIEW.md", f"## Gate 1\n- Decided: H2\n- Strategy review: {text}\n")
        rec = output("add", english, "--ledger", extra_ledger)["record"]
        assert rec["critic"]["agreed"] is (True if text.startswith("Pick H2") else None), rec

    brief = tmp / "projects" / "concept-only"
    write(brief / "BRIEF.md", "# BRIEF\n\n## Content\n- Concept: Card A or B\n")
    write(brief / "out/review/gate-1.json", "{malformed")
    rec = output("add", brief, "--critic-pick", "Undecided between approaches", "--ledger", extra_ledger)["record"]
    assert rec["title"] is None and rec["cards"] == [] and rec["chosen"]["card"] is None and rec["critic"]["agreed"] is None, rec
    write(brief / "REVIEW.md", "## Gate 1\n- Verbatim: L1\n- Decided: L1\n")
    rec = output("add", brief, "--critic-pick", "H2", "--ledger", extra_ledger)["record"]
    assert rec["chosen"]["card"] == "L1" and rec["critic"]["agreed"] is False, rec
    rec = output("add", brief, "--critic-pick", "L1 or H2", "--chosen-card", "H2", "--ledger", extra_ledger)["record"]
    assert rec["critic"]["agreed"] is None, rec
    rec = output("add", brief, "--critic-pick", "L1", "--chosen-card", "L1 or H2", "--ledger", extra_ledger)["record"]
    assert rec["critic"]["agreed"] is None, rec
    rec = output("add", brief, "--critic-pick", "L1", "--critic-agreed", "yes", "--ledger", extra_ledger)["record"]
    assert rec["critic"]["agreed"] is True, rec


def check_search(tmp):
    query = tmp / "2026-12-09-search"
    write(query / "BRIEF.md", """# BRIEF: A timing test
## Content
- Purpose: orbit signal
- Audience: school lab
- Speaker: engineer
- Domain: cite
- Source material: diagram
- Time source: beat
- Takeaway: window
- Core question: when
## TYPE
- Type doc: video-types/01-math-science-explainer.md
""")
    kind = "01-math-science-explainer"

    def past(rid, axes, date="2026-10-01", **extra):
        return {"v": 1, "id": rid, "added_at": date + "T10:00:00+0000", "axes": axes, **extra}

    recs = [past("search", {"purpose": "orbit signal"}),
            past("own-custom", {"purpose": "orbit signal"}, project=query.as_posix()),
            past("purpose-old", {"purpose": "orbit signal"}),
            past("purpose-z", {"purpose": "orbit signal"}, "2026-11-01"),
            past("purpose-a", {"purpose": "orbit signal"}, "2026-11-01"),
            past("audience", {"audience": "school lab"}),
            past("part", {"purpose": "orbit", "audience": "lab"}),
            past("type-only", {"purpose": "unrelated"}, type=kind),
            past("full", {"purpose": "orbit signal", "audience": "school lab", "speaker": "engineer",
                          "boundaries": "cite", "material": "diagram", "time_source": "beat"},
                 type=kind, takeaway="window", core_question="when")]
    directory = tmp / "ranked ledger"
    write(directory / "ledger.jsonl", "".join(json.dumps(r) + "\n" for r in recs))
    search = output("near", query, "--ledger", directory)
    assert search["against"] == 7 and search["query"]["type"] == kind, search
    assert [(r["id"], r["score"]) for r in search["matches"]] == [
        ("full", 13.0), ("purpose-a", 3.0), ("purpose-z", 3.0), ("purpose-old", 3.0), ("part", 2.75)], search
    assert set(search["matches"][0]["matched_axes"]) == set(strategy.WEIGHTS), search

    flags = output("near", "--purpose", "Orbit signal", "--audience", "school lab", "--top", "2", "--ledger", directory)
    assert flags["query"]["project"] is None and flags["against"] == 9, flags
    assert [(r["id"], r["score"]) for r in flags["matches"]] == [("full", 5.5), ("purpose-a", 3.0)], flags
    overridden = output("near", query, "--material", "wire", "--time-source", "timestamp", "--takeaway", "", "--question", "why", "--ledger", directory)
    assert overridden["query"]["axes"]["time_source"] == "timestamp" and overridden["query"]["takeaway"] is None, overridden
    assert overridden["query"]["core_question"] == "why" and overridden["matches"][0]["score"] == 9.5, overridden
    zero = output("near", "--audience", "commuters", "--ledger", directory)
    assert zero["against"] == 9 and zero["matches"] == [], zero
    type_only = output("near", query, "--top", "20", "--ledger", directory)
    assert "type-only" not in {r["id"] for r in type_only["matches"]}, type_only

    empty_dir = tmp / "missing ledger"
    empty = output("near", "--purpose", "Signal", "--ledger", empty_dir)
    assert empty["against"] == 0 and empty["matches"] == [], empty
    listing = output("list", "--ledger", empty_dir)
    assert listing["count"] == 0 and listing["records"] == [] and listing["agreement"]["rate"] is None, listing
    assert not empty_dir.exists()


def check_errors(tmp):
    for args in ((), ("bogus",), ("near", "--top", "0", "--purpose", "example"), ("near",), ("near", "--purpose", "   ")):
        failure(*args)
    failure("add", "not-a-project", code="no_project")
    failure("add", tmp, code="no_project")
    empty = tmp / "empty project"
    empty.mkdir()
    for name in ("BRIEF.md", "REVIEW.md", "NOTES.md"):
        shutil.copyfile(ROOT / "templates" / name, empty / name)
    write_json(empty / "out/review/gate-1.json", {"decisions": [{"options": [{"id": "A", "label": "{填：立意}"}]}]})
    directory = tmp / "unwritten ledger"
    failure("add", empty, "--ledger", directory, rc=1, code="invalid")
    failure("near", empty)
    failure("add", empty, "--post-views", "-1", "--ledger", directory)
    valid_min = tmp / "valid min project"
    write(valid_min / "BRIEF.md", "# BRIEF · 最小样例\n## Strategy\n- Purpose: Trace signal\n")
    failure("add", valid_min, "--id", "   ", "--ledger", directory, rc=1, code="invalid")
    assert not directory.exists()


def check_audit_regressions(tmp):
    reg_ledger = tmp / "regressions ledger"
    # P0-1: distinct Unicode project slugs do not collapse to the same ID or self-exclude each other.
    p_anc = tmp / "projects" / "2026-12-09-降噪耳机"
    p_dop = tmp / "projects" / "2026-12-10-多普勒效应"
    write(p_anc / "BRIEF.md", """# BRIEF · 主动降噪耳机怎么把噪音变安静

## Strategy
- **目的：** 讲清相位抵消的边界，公式保留 $e^{i\\pi} + 1 = 0$
- **讲述者：** 声学工程师
- **观众和情境：** B站理工科观众
- **素材：** 实测频谱 {x | x > 0}
- **领域红线：** 无。
""")
    write_json(p_anc / "out/review/cards.json", {
        "decisions": [{"id": "concept", "options": [
            {"id": "A", "label": "反相波叠加 {x | x > 0}", "pro": "直接从波形讲"},
            {"id": "B", "label": "生活噪音拆解", "pro": 42},
        ]}]
    })
    write_json(p_anc / "out/review/gate-1.json", {
        "include": "out/review/cards.json",
        "critic": {"pick": "B", "summary": "先听声音变化 {t >= 0}"},
    })
    write(p_anc / "REVIEW.md", """# REVIEW
## 关卡 ① 立意和大纲
- **原话：**“A calmer opening? 不用了，选B吧，B站观众更爱看实测。”
- **定了：** 立意卡 B，**改了：** 删掉旧开场
- **策略复核（独立新会话）：** 倾向 B · 与常见做法不同 · 与人的选择一致
## 关卡 ③ 初版
- **定了：** 保留；**改了：** 加快 0:15 切点
""")
    write(p_anc / "NOTES.md", "## Strategy review\n- **Strategy review:** Fallback summary.\n")
    rec_anc = output("add", p_anc, "--ledger", reg_ledger)["record"]
    assert rec_anc["id"] == "降噪耳机", rec_anc
    assert rec_anc["title"] == "主动降噪耳机怎么把噪音变安静", rec_anc
    assert "$e^{i\\pi} + 1 = 0$" in rec_anc["axes"]["purpose"], rec_anc
    assert "{x | x > 0}" in rec_anc["axes"]["material"] and rec_anc["axes"]["boundaries"] == "", rec_anc
    assert rec_anc["cards"] == [
        {"id": "A", "label": "反相波叠加 {x | x > 0}", "summary": "直接从波形讲"},
        {"id": "B", "label": "生活噪音拆解", "summary": "42"},
    ], rec_anc
    assert rec_anc["chosen"]["card"] == "B" and rec_anc["critic"]["agreed"] is True, rec_anc
    assert rec_anc["gate3_changes"] == "加快 0:15 切点", rec_anc

    write(p_dop / "BRIEF.md", """# BRIEF · 多普勒效应

## 创作策略
- 目的：讲清波形压缩与相位边界
- 观众和情境：B站理工科观众
""")
    rec_dop = output("add", p_dop, "--ledger", reg_ledger)["record"]
    assert rec_dop["id"] == "多普勒效应" and rec_dop["id"] != rec_anc["id"], rec_dop
    near_dop = output("near", p_dop, "--ledger", reg_ledger)
    assert near_dop["against"] == 1 and [m["id"] for m in near_dop["matches"]] == ["降噪耳机"], near_dop

    # P1-2 & P2: review_agreement edge cases, stale agreed reset on override, Chinese colon --rejected.
    cases = [
        ("倾向 B · 与 BRIEF 目的一致", None),
        ("倾向 B · rewrite: no", None),
        ("倾向 B · 两张卡切入点不同", None),
        ("倾向 B · 一致：是", True),
        ("倾向 B · 一致：否", False),
        ("倾向 B · 没有一致", False),
        ("倾向 B · 不太一致", False),
        ("倾向 B · 未达成一致", False),
        ("Pick B · not yet agreed", False),
        ("Pick B · didn't agree", False),
        ("Pick B · agreed: true", True),
        ("Pick B · agreed: false", False),
    ]
    for line, expected in cases:
        assert strategy.review_agreement(line) is expected, (line, strategy.review_agreement(line), expected)

    # P1-3: card_ids false positives ("A calmer...", "B站", "A股") vs real single-letter mentions ("Go with B.").
    assert strategy.card_ids("A calmer opening for B站 and A股", {"A", "B"}) == set()
    assert strategy.card_ids("Go with B.", {"A", "B"}) == {"B"}

    # Stale critic.agreed reset when CLI overrides chosen card or critic pick, plus Chinese colon in --rejected.
    overridden = output("add", p_anc, "--ledger", reg_ledger, "--id", "anc-override-card",
                        "--chosen-card", "A", "--rejected", "B：节奏太慢")["record"]
    assert overridden["critic"]["agreed"] is False, overridden
    assert overridden["rejected"] == [{"card": "B", "reason": "节奏太慢"}], overridden
    ambig = output("add", p_anc, "--ledger", reg_ledger, "--id", "anc-override-pick",
                   "--critic-pick", "Undecided between approaches")["record"]
    assert ambig["critic"]["agreed"] is None, ambig

    # English Notes fallback heading when gate-1.json has no summary.
    write_json(p_anc / "out/review/gate-1.json", {"decisions": [{"id": "concept", "options": [{"id": "B", "label": "Lab"}]}]})
    fallback = output("add", p_anc, "--ledger", reg_ledger, "--id", "anc-notes")["record"]
    assert fallback["critic"]["summary"] == "Fallback summary.", fallback


def check_concurrent_adds(tmp):
    project = tmp / "concurrent project"
    write(project / "BRIEF.md", "# BRIEF\n## Content\n- Purpose: Trace the pulse\n")
    directory = tmp / "concurrent ledger"
    ids = ["first", "second", "third"]
    with ThreadPoolExecutor(max_workers=len(ids)) as executor:
        writes = [executor.submit(output, "add", project, "--id", rid, "--ledger", directory) for rid in ids]
        for write_result in writes:
            write_result.result()
    rows = output("list", "--ledger", directory)["records"]
    assert sorted(r["id"] for r in rows) == ids, rows


def main():
    with tempfile.TemporaryDirectory(prefix="ovh strategy ") as folder:
        tmp = Path(folder).resolve()
        with patch.dict(os.environ, {"OVH_PACKS_DIR": str(tmp / "packs"), "OVH_PROJECTS": str(tmp / "projects"),
                                     "XDG_CONFIG_HOME": str(tmp / "config"), "OVH_KEYSTORE": "none",
                                     "OVH_STRATEGY": str(tmp / "ledger 默认")}):
            check_add_and_list(tmp)
            check_search(tmp)
            check_errors(tmp)
            check_audit_regressions(tmp)
            check_concurrent_adds(tmp)
        with patch.dict(os.environ):
            os.environ.pop("OVH_STRATEGY", None)
            assert strategy.where(SimpleNamespace(ledger=None)) == (Path.home() / ".ovh" / "strategy").resolve()
    print("strategy extraction, overrides, JSONL, weighted ranking, agreement and errors")


if __name__ == "__main__":
    main()
