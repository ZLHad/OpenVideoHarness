"""A hand-over is not a decision, even after the next gate or delivery. No client or network required."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[4]


def status(project, light=False):
    args = [os.environ.get("VH_BASH") or "bash", str(ROOT / "bin/vh"), "status", str(project), "--json"]
    env = dict(os.environ, PYTHONUTF8="1", OVH_ACTIVITY_AGENT="0", OVH_LOCAL_MD=str(project / "LOCAL.md"),
               OVH_PACKS_DIR=str(project / "packs"))
    output = subprocess.check_output(args + (["--light"] if light else []), env=env, encoding="utf-8", timeout=30)
    result = json.loads(output)
    assert result["waiting_on"] == result["next_step"]["who"] == result["now"]["who"], result
    return result


def check(project):
    (project / "BRIEF.md").write_text("# BRIEF\n## Spec\n- Effort: standard\n- Stops: default\n", encoding="utf-8")
    review = project / "REVIEW.md"
    folder = project / "out/review"
    notes = folder / "feedback"
    notes.mkdir(parents=True)
    first = notes / "1-20261213-100000.json"
    second = notes / "1-20261213-100000-2.json"
    submit = {"decision_scope": "submission", "round": "1", "submitted_at": "2026-12-13T10:00:00+08:00", "general": "Shorten the opening"}
    first.write_text(json.dumps(submit), encoding="utf-8")
    taken = notes / ".consumed"
    text = ("## Gate 1\n- Verbatim: Pick A\n- Decided: A\n"
            f"## Review desk feedback · Gate 1 · 2026-12-13\n- Page: out/review/feedback/{first.name}\n"
            "- Verbatim: Shorten the opening\n- Decided: {…}  Changed:\n"
            "<!-- - Decided: keep it -->\n```text\n- Decided: keep it\n```\n")
    review.write_text(text, encoding="utf-8")
    (folder / "gate-3.json").write_text("{}", encoding="utf-8")
    (folder / "gate-3.html").write_text("Draft", encoding="utf-8")
    (folder / ".current").write_text("3", encoding="utf-8")
    before = status(project)
    assert before["waiting_on"] == "agent" and before["review"]["unread"][0]["round"] == "1", before
    taken.write_text(json.dumps({"files": [first.name]}), encoding="utf-8")  # older client, no timestamps
    for light in (False, True):
        result = status(project, light)
        assert result["review"]["current"] == "3" and result["stations"][1]["state"] == "waiting_person", result
        assert result["waiting_on"] == "agent" and not result["review"]["unread"] and first.name in result["review"]["taken"], result
        assert "round 1" in result["next_step"]["do"] and not result["next_step"]["commands"], result
        assert "picked up your notes" in result["now"]["more"]["en"], result["now"]

    # A later submission of the same round has its own decision. The first still needs an answer.
    second.write_text(json.dumps(dict(submit, general="Keep the ending")), encoding="utf-8")
    taken.write_text(json.dumps({"files": [first.name], "taken": {first.name: {"t": 10}}}), encoding="utf-8")
    assert status(project)["review"]["unread"][0]["late"]
    text += (f"\n## 审阅台反馈 · 关卡 1 · 2026-12-13\n- 反馈原件：`out/review/feedback/{second.name}`\n"
             "- 定了：结尾保留\n")
    review.write_text(text, encoding="utf-8")
    assert status(project)["waiting_on"] == "agent"
    done = text.replace("Decided: {…}", "Decided: Shorten it")
    review.write_text(done, encoding="utf-8")
    assert status(project)["waiting_on"] == "person"
    delivery = "\n## Gate 3\n- Verbatim: Approved\n- Decided: Ship\n## 交付\n- 成片（2026-12-13）：out/final.mp4\n"
    review.write_text(text + delivery, encoding="utf-8")
    for light in (False, True):
        result = status(project, light)
        assert result["stations"][-1]["state"] == "done" and result["waiting_on"] == "agent", result
        assert "REVIEW.md" in result["next_step"]["do"] and "picked up your notes" in result["now"]["more"]["en"], result
    review.write_text(text + delivery + "\n## 暂停 · 2026-12-13\n- 原话：先停一下\n", encoding="utf-8")
    assert status(project)["now"]["code"] == "paused"
    review.write_text(done + delivery, encoding="utf-8")
    result = status(project)
    assert result["waiting_on"] == "nobody" and result["now"]["code"] == "delivered", result

    # Legacy clients recorded some decisions in ## Gate 1 and marked the submission taken.
    # A newly submitted note in the very same project must still be settled separately.
    legacy = {k: v for k, v in submit.items() if k != "decision_scope"}
    first.write_text(json.dumps(legacy), encoding="utf-8")
    for light in (False, True):
        for tail, who in (("", "person"), (delivery, "nobody")):
            review.write_text(text + tail, encoding="utf-8")
            assert status(project, light)["waiting_on"] == who
    taken.write_text(json.dumps({"files": [first.name, second.name]}), encoding="utf-8")
    review.write_text((text + delivery).replace("定了：结尾保留", "定了："), encoding="utf-8")
    assert status(project)["waiting_on"] == "agent"


def check_checkpoint(project):
    """The first answer was written directly in REVIEW.md. Only the second went through the client."""
    folder = project / "out/review"
    notes = folder / "feedback"
    notes.mkdir(parents=True)
    (project / "BRIEF.md").write_text("# BRIEF\n- Effort: standard\n", encoding="utf-8")
    (folder / "gate-E1.json").write_text("{}", encoding="utf-8")
    (folder / "gate-E1.html").write_text("Script", encoding="utf-8")
    (folder / ".current").write_text("E1", encoding="utf-8")
    text = "## Gate 1\n- Verbatim: Pick A\n- Decided: A\n"
    for i, decision in enumerate(("保留", ""), 1):
        name = f"E1-20261213-10000{i}.json"
        submit = {"decision_scope": "submission", "round": "E1", "submitted_at": f"2026-12-13T10:00:0{i}+08:00", "general": f"第{i}条"}
        (notes / name).write_text(json.dumps(submit), encoding="utf-8")
        if i == 1:
            # Cross-references in a decision are not decisions on the other submission.
            decision += "。另见 out/review/feedback/E1-20261213-100002.json"
        text += f"## 审阅台反馈 · 关卡 E1 · 2026-12-13\n- 页面：审阅台（`bin/vh desk`）；反馈原件 `out/review/feedback/{name}`\n- 定了：{decision}\n"
    (project / "REVIEW.md").write_text(text, encoding="utf-8")
    assert status(project)["now"]["code"] == "notes_unheard"
    # A submission at the first unfinished checkpoint used to hide behind a later delivery record.
    delivery = "\n## Gate 3\n- Verbatim: Approved\n- Decided: Ship\n## 交付\n- 成片（2026-12-13）：out/final.mp4\n"
    (project / "REVIEW.md").write_text(text + delivery, encoding="utf-8")
    for light in (False, True):
        result = status(project, light)
        assert result["stations"][-1]["state"] == "done" and result["waiting_on"] == "agent", result
        assert "round E1" in result["next_step"]["do"] and result["review"]["unread"][0]["round"] == "E1", result
    (project / "REVIEW.md").write_text(text, encoding="utf-8")
    (notes / ".consumed").write_text(json.dumps({"files": [name]}), encoding="utf-8")
    for light in (False, True):
        result = status(project, light)
        fb = next(s["feedback"] for s in result["stations"] if s["id"] == "E1")
        assert not result["review"]["unread"] and (fb["submitted"], fb["handed"], fb["pending"]) == (2, 1, 0), fb
        assert "round E1" in result["next_step"]["do"] and result["now"]["code"] == "idle", result
        assert "picked up your notes" in result["now"]["more"]["en"], result["now"]


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="ovh-handover-") as td:
        check(Path(td).resolve())
        check_checkpoint(Path(td).resolve() / "checkpoint")
