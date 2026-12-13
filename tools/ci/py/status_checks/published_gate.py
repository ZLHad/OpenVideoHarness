"""Ordinary gate 1 uses the same version and approval on both status routes, check and render."""
import json
import os
from pathlib import Path
import sys
import tempfile

from plan_review import ROOT, run, vh, write


def check(p):
    out = p / "out/review"
    out.mkdir(parents=True)
    review = p / "REVIEW.md"
    old = "## Gate 1\n- Verbatim: Please change the first shot\n- Decided: Changed, waiting for approval\n"
    review.write_text(old, encoding="utf-8")
    brief = p / "BRIEF.md"
    body = ("# BRIEF\n## Spec\n- Effort: standard\n- Stops: 1, 3\n- Review language: en\n\n"
            "## Outline\n| # | Segment | Time | What the viewer sees | Key visual |\n|---|---|---|---|---|\n| 1 | Moon | 0–4 s | Look up | Sea |\n")
    brief.write_text(body, encoding="utf-8")
    frame = out / "sky.svg"
    frame.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
    page = {"summary": "Choose an opening", "appendix": [{"title": "BRIEF", "path": "BRIEF.md"}], "decisions": [
        {"id": "opening", "question": "First shot?", "options": [{"id": "A", "label": "Moon", "frame": "out/review/sky.svg"},
         {"id": "B", "label": "Sea"}], "recommend": "A"}]}
    answer = ["--said", "Use A as shown", "--choice", "opening=A"]

    def verify(state):
        for extra in ([], ["--light"]):
            s = vh("status", p, *extra)
            assert s["review"]["plan"]["state"] == state, (s["review"], state)
            assert (s["stations"][0]["state"] == "done") == (state == "approved"), s["stations"][0]
        for mode in ("render", "check"):
            run(sys.executable, ROOT / "tools/gatecheck.py", p, "--for", mode, rc=0 if state == "approved" else 1)

    def confirm(rid, version, *args, rc=0):
        run("bash", ROOT / "bin/vh", "gate", p, rid, "--confirm", version, *args, rc=rc)

    write(out / "gate-1.json", page)
    release = vh("gate", p, "1", "--chat")
    first = release["plan_version"]
    assert "no note means" not in release["message"]
    assert ' checked data-rec=' not in (out / "gate-1.html").read_text(encoding="utf-8")
    review.write_text(old + "\n## 暂停 · 2026-12-13\n", encoding="utf-8")
    confirm("1", first, *answer, rc=2)
    review.write_text(old, encoding="utf-8")
    live = vh("review", p, "1", "--body", "--live")
    assert not live["take_all"] and " checked data-rec=" not in live["html"] and "g-submit" not in live["html"]
    verify("waiting")
    confirm("1", first, "--said", "Yes", rc=2)  # no silent defaults
    confirm("1", first, *answer)
    verify("approved")
    brief.write_text(body.replace("# BRIEF", "# BRIEF: New title").replace("- Stops:", "- Budget: $5\n- Director: stop=E3\n- Stops:"), encoding="utf-8")
    verify("approved")
    assert vh("gate", p, "1")["plan_version"] == first
    brief.write_text(body, encoding="utf-8")
    verify("approved")
    page["decisions"][0]["options"][1]["needs_note"] = True
    write(out / "gate-1b.json", page)
    run("bash", ROOT / "bin/vh", "review", p, "1b")
    second = vh("status", p)["review"]["plan"]["version"]
    assert second != first
    html = (out / "gate-1b.html").read_text(encoding="utf-8")
    assert 'data-settled="done"' not in html and ' disabled data-rec=' not in html
    confirm("1b", second, "--said", "Make changes first", "--choice", "opening=B", rc=2)
    confirm("1", first, *answer, rc=2)
    with review.open("a", encoding="utf-8") as f:
        f.write("\n## 关卡 1b\n- 原话：把画面换成海岸\n- 定了：已修改，等人再看。\n")
    verify("waiting")
    confirm("1b", second, *answer)
    confirm("1b", second, "--said", "Use B", "--choice", "opening=B", rc=2)
    verify("approved")
    write(out / "gate-1b.json", dict(page, decisions=[{"id": "x", "question": "Bad?", "options": []}]))
    run("bash", ROOT / "bin/vh", "gate", p, "1b", rc=1)
    verify("stale")
    write(out / "gate-1b.json", page)
    brief.write_text(body.replace("Moon", "Sea"), encoding="utf-8")
    verify("stale")
    third = vh("gate", p, "1b")["plan_version"]
    confirm("1b", second, *answer, rc=2)
    confirm("1b", third, *answer)
    frame.write_text("<svg/>", encoding="utf-8")
    verify("stale")
    fourth = vh("gate", p, "1b")["plan_version"]
    assert fourth != third
    confirm("1b", third, *answer, rc=2)
    verify("waiting")
    (out / ".plan.json").unlink()
    verify("stale")
    review.write_text(old + '\n- Waived by the user (2026-12-13). Verbatim: "Go straight to the film"\n', encoding="utf-8")
    run(sys.executable, ROOT / "tools/gatecheck.py", p, "--for", "render")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="ovh-ordinary-") as tmp:
        os.environ.update(OVH_ACTIVITY_AGENT="0", OVH_LOCAL_MD=str(Path(tmp) / "LOCAL.md"), OVH_PACKS_DIR=str(Path(tmp) / "packs"))
        check(Path(tmp).resolve())
