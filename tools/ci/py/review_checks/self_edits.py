"""The review page's record of what the agent changed on its own, and its one unasked idea: shown, kept as text, optional.

usage: python3 tools/ci/py/review_checks/self_edits.py
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

root = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(root / "tools"))
import project_reader, review

PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360606060000000050001a5f645400000000049454e44ae426082")
BASE = {"version": 1, "summary": "Look at the draft", "decisions": []}


def page(project, extra):
    f = project / "out/review/gate-3.json"
    f.write_text(json.dumps(BASE | extra, ensure_ascii=False), encoding="utf-8")
    r = subprocess.run([sys.executable, str(root / "tools/review.py"), str(project), "3"], capture_output=True, encoding="utf-8",
                       env=os.environ | {"PYTHONUTF8": "1"})
    return r, (project / "out/review/gate-3.html").read_text(encoding="utf-8") if r.returncode < 2 else ""


with tempfile.TemporaryDirectory() as tmp:
    for lang, words in review.T.items():
        project = Path(tmp) / lang
        (project / "out/review").mkdir(parents=True)
        (project / "BRIEF.md").write_text(f"# BRIEF\n\n- Effort: standard\n- Review language: {lang}\n", encoding="utf-8")
        for name in ("a", "b"):
            (project / f"out/review/{name}.png").write_bytes(PNG)
        r, html = page(project, {})
        assert r.returncode == 0 and 'class="g-edits"' not in html and 'class="g-idea"' not in html, r.stderr
        r, html = page(project, {"self_edits": [{"id": "2.0–4.5 s", "was": "turns <evenly>", "now": "holds, then turns", "before": "out/review/a.png", "after": "out/review/b.png"},
                                                "The last frame keeps its shadow"], "idea": {"text": "Tell it from the shadow", "cost": "half an hour"}})
        assert r.returncode == 0, r.stderr
        edits = html.split('class="g-edits"', 1)[1].split("</section>", 1)[0]
        assert edits.count("<li>") == 2 and "0:02.0–0:04.5" in edits and "turns &lt;evenly&gt;" in edits and "a.png" in edits and "b.png" in edits, edits
        assert words["edits"] in edits and "The last frame keeps its shadow" in edits
        idea = html.split('class="g-idea"', 1)[1].split("</section>", 1)[0]
        assert "Tell it from the shadow" in idea and "half an hour" in idea and words["idea_note"] in idea, idea
        assert words["chat_edits"].format(n=2) in r.stdout and "Tell it from the shadow" in r.stdout, r.stdout
        r, html = page(project, {"self_edits": [{"now": "x", "after": "out/review/gone.png"}]})
        assert r.returncode == 1 and "gone.png" in r.stderr, (r.returncode, r.stderr)   # a picture that is not there is said, as elsewhere
        for bad in ({"self_edits": "x"}, {"self_edits": [3]}, {"idea": ["x"]}, {"idea": {"text": ["x"]}}):
            r, _ = page(project, bad)
            assert r.returncode == 2 and "must be" in r.stderr, (bad, r.returncode, r.stderr)
    d = project_reader._normalize_round({"self_edits": ["x"], "idea": "y"})
    assert d["self_edits"] == [{"id": "", "now": "x"}] and d["idea"] == {"text": "y"}, d
    assert "self_edits" not in project_reader._normalize_round({}), "a page without them must stay without them"
print("review page: what the agent changed on its own (was, now, before and after) and its one idea are shown and said in the chat, escaped, optional, in both languages")
