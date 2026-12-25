"""Check the optional strategy review from the Gate 1 skeleton through the page and chat."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

sh, repo, scratch = sys.argv[1:4]
root, tmp = Path(repo), Path(scratch).resolve()
sys.path.insert(0, str(root / "tools"))
from gatecheck import gate1, gate1_words
from schemalite import load, problems

WORDS = {
    "zh": dict(critic="策略复核", critic_pick="倾向", critic_cautions="提醒", critic_questions="待确认"),
    "en": dict(critic="Strategy review", critic_pick="Favors", critic_cautions="Cautions", critic_questions="Open questions"),
}
BLOCK = '<section class="g-critic">'
SCHEMAS = root / "tools/schemas"
SCHEMA = load(SCHEMAS / "gate.schema.json")


def vh(*args, code=0):
    result = subprocess.run([sh, str(root / "bin/vh"), *map(str, args)], capture_output=True, text=True)
    assert result.returncode == code, f"{args}: expected exit {code}, got {result.returncode}\n{result.stderr}"
    return result


def project_for(name, effort, lang):
    project = tmp / name
    (project / "out/review").mkdir(parents=True)
    (project / "BRIEF.md").write_text(f"# BRIEF: Tides\n\n## Spec\n- Effort: {effort}\n- Review language: {lang}\n", encoding="utf-8")
    return project


def check_skeleton(project, effort, lang):
    vh("gate", project, "1", "--init")
    data = load(project / "out/review/gate-1.json")
    if effort != "studio":   # a studio film's first page asks for the review; another writes the block when one was run
        assert "critic" not in data, f"{lang}: {effort} skeleton has a critic"
        return
    c = data["critic"]
    assert set(c) == {"by", "pick", "summary", "cautions", "questions"}, c
    assert all(isinstance(c[k], list) and len(c[k]) == 1 for k in ("cautions", "questions")), c
    prefix = "{填：" if lang == "zh" else "{fill in: "
    placeholders = [c["by"], c["pick"], c["summary"], c["cautions"][0], c["questions"][0]]
    assert all(s.startswith(prefix) and s.endswith("}") for s in placeholders), c


def check_html(html, labels, wide):
    assert html.count(BLOCK) == 1
    block = html.split(BLOCK, 1)[1].split("</section>", 1)[0]
    assert f'<h2 class="g-h">{labels["critic"]}<span class="meta">Fresh session</span></h2>' in block
    assert f'<span class="k">{labels["critic_pick"]}</span><strong>Clarify first</strong>' in block
    assert '<p class="g-critic-sum">Both cards need a <code>setting</code>.</p>' in block
    for key, item in (("critic_cautions", "A &lt;5 s opener may rush the setup."),
                      ("critic_questions", "Will people watch with sound?")):
        assert f'<p class="g-critic-k">{labels[key]}</p><ul class="g-critic-list"><li>{item}</li></ul>' in block
    if wide:
        assert 'class="g-body has-side"' in html
        assert html.index('class="g-dec wide"') < html.index(BLOCK) < html.index('<aside class="g-side">')
    else:
        assert 'class="g-body">' in html and '<aside class="g-side">' not in html
        assert html.index('class="g-decs"') < html.index(BLOCK) < html.index('class="g-act"')


def check_rendering(project, lang, data):
    folder = project / "out/review"
    pack, page = folder / "gate-1.json", folder / "gate-1.html"
    labels = WORDS[lang]
    c = data["critic"]
    base = {key: value for key, value in data.items() if key != "critic"}

    def publish(value):
        errors = problems(SCHEMA, value)
        assert not errors, errors
        pack.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return vh("gate", project, "1", "--page").stdout

    baseline = publish(base)
    assert BLOCK not in page.read_text(encoding="utf-8")
    colon, why = ("：", "：") if lang == "zh" else (": ", " — ")
    page_line = f'{"页面" if lang == "zh" else "Page"}{colon}{page}\n'
    assert page_line in baseline
    prefix = f'{labels["critic"]}{colon}'
    pick = f'{labels["critic_pick"]} Clarify first'
    summary = "Both cards need a setting."

    decision = base["decisions"][0]
    frames = []
    for option in decision["options"]:
        name = f'card-{option["id"]}.svg'
        shutil.copyfile(root / "tools/fixtures/review/demo/out/review" / name, folder / name)
        frames.append(dict(option, frame=f"out/review/{name}"))
    wide_decision = dict(decision, options=frames)
    padded = dict(c, by=f'  {c["by"]}  ', cautions=[None, f'  {c["cautions"][0]}  ', " "])
    for wide, cards in ((False, decision), (True, wide_decision)):
        chat = publish(dict(base, decisions=[cards], critic=padded))
        assert chat == baseline.replace(page_line, f"{prefix}{pick}{why}{summary}\n{page_line}", 1), chat
        static = page.read_text(encoding="utf-8")
        body = json.loads(vh("review", project, "1", "--body", "--json").stdout)
        assert body["lang"] == lang and not body["errors"] and not body["warnings"], body
        check_html(static, labels, wide)
        check_html(body["html"], labels, wide)

    for value, note, visible in (
        (None, "", False),
        ({}, "", False),
        ({"by": " ", "questions": [None, " "]}, "", False),
        ({"by": c["by"]}, "", True),
        ({"pick": c["pick"]}, pick, True),
        ({"summary": c["summary"]}, summary, True),
        ({"pick": "A\nor B", "summary": "line1\nline2"}, f'{labels["critic_pick"]} A or B{why}line1 line2', True),
        ({"by": 2, "pick": 1, "summary": 42}, f'{labels["critic_pick"]} 1{why}42', True),
    ):
        chat = publish(dict(base, critic=value))
        assert chat == (baseline.replace(page_line, f"{prefix}{note}\n{page_line}", 1) if note else baseline), chat
        assert (BLOCK in page.read_text(encoding="utf-8")) == visible, value

    # included critic passes once filled, and an unfilled critic placeholder blocks gate/review
    inc = folder / "critic-inc.json"
    inc.write_text(json.dumps({"critic": c}, ensure_ascii=False), encoding="utf-8")
    chat = publish(dict(base, include="out/review/critic-inc.json"))
    assert chat == baseline.replace(page_line, f"{prefix}{pick}{why}{summary}\n{page_line}", 1), chat
    assert BLOCK in page.read_text(encoding="utf-8")
    inc.write_text(json.dumps({"critic": {"summary": "{fill in: verdict}"}}, ensure_ascii=False), encoding="utf-8")
    vh("gate", project, "1", "--page", code=2)
    inc.unlink()


def check_invalid(project, good, bad):
    folder = project / "out/review"
    for value, field in ((bad, "critic.cautions"), (dict(good, critic="bad"), "critic"),
                         (dict(good, critic={"questions": "nope"}), "critic.questions"),
                         (dict(good, critic={"pick": True}), "critic.pick")):
        assert problems(SCHEMA, value), value
        (folder / "gate-1.json").write_text(json.dumps(value), encoding="utf-8")
        result = vh("review", project, "1", code=2)
        assert f'`{field}`' in result.stderr and not result.stdout, result.stderr
        assert not any((folder / name).exists() for name in ("gate-1.html", "index.html", ".current")), value


def main():
    good = load(SCHEMAS / "fixtures/gate.good-critic.json")
    bad = load(SCHEMAS / "fixtures/gate.bad-critic.json")
    assert not problems(SCHEMA, good)
    for lang in WORDS:
        project = project_for(f"standard-{lang}", "standard", lang)
        check_skeleton(project, "standard", lang)
        check_skeleton(project_for(f"studio-{lang}", "studio", lang), "studio", lang)
        check_skeleton(project_for(f"quick-{lang}", "quick", lang), "quick", lang)
        check_rendering(project, lang, good)
    check_invalid(project_for("invalid", "standard", "en"), good, bad)
    words = json.loads(vh("review", "--words", "--json").stdout)["words"]
    for lang, labels in WORDS.items():
        assert {key: words[lang].get(key) for key in labels} == labels, lang
    for effort in ("quick", "standard", "studio"):
        assert "策略复核与读稿" in vh("effort", effort).stdout, effort
    css = (root / "tools/review_ui/ui.css").read_text(encoding="utf-8")
    assert ".g-main>.g-critic{order:1}" in css, "narrow-viewport order does not keep .g-critic above .g-side"
    sec9 = vh("know", "--show", "playbook/09-narrative.md#9.").stdout
    sec91 = vh("know", "--show", "playbook/09-narrative.md#9.1").stdout
    assert "长片分章交给 subagent" in sec9 and "长片分章交给 subagent" not in sec91, "9.1 swallowed section 9's closing paragraph"
    for notes in (
        '## 关卡 ① 立意和大纲\n- 定了：待定　改了：无\n- 策略复核：倾向 B（「先从海边讲」）\n',
        '## 关卡 ① 立意和大纲\n- 定了：　改了：\n- 策略复核（独立新会话）：倾向 B（「先从海边讲」）\n',
        '## 关卡 ① 立意和大纲\n- 定了：　改了：\n- **策略复核**（独立新会话）：倾向 B（「先从海边讲」）\n',
        '## 关卡 ① 立意和大纲\n- 定了：　改了：\n- 策略复核 · 倾向 B（「先从海边讲」）\n',
        '## 关卡 ① 立意和大纲\n- 定了：　改了：\n- 策略 Critic：倾向 B（「先从海边讲」）\n',
        '## 关卡 ① 立意和大纲\n- 定了：　改了：\n- 策略复核：\n  - 倾向 B（「先从海边讲」）\n',
        '## 关卡 ① 立意和大纲\n- 定了：　改了：\n- 策略复核：倾向 B\n  理由：「先从海边讲」更贴合目的\n',
        '## Gate 1\n- Decided:\n- **Strategy review** (fresh session): favors B ("Start on the shore")\n',
        '## Gate 1\n- Decided:\n- Strategy critic: favors B ("Start on the shore")\n',
    ):
        assert gate1(notes) == (False, False), f"the strategy review counted as the person's decision or words: {notes!r}"
        assert gate1_words(notes) is None, f"the strategy review counted as gate1_words: {notes!r}"
    assert gate1('## 关卡 ① 立意和大纲\n- 原话："策略复核：说得对，选 B"\n- 定了：立意卡 B\n') == (True, True)
    assert gate1('## 关卡 ① 立意和大纲\n- 策略复核：倾向 B\n  理由：「先从海边讲」\n- "就选 B"\n') == (False, True)


if __name__ == "__main__":
    main()
