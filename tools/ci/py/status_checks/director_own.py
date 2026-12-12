"""What the Director line asks the person to decide, in both the next instruction and the film plan."""
from pathlib import Path
import re
import sys
import tempfile

sys.path.insert(0, "tools")
import status as S  # noqa: E402


def plan(director="default", effort="quick", decided=""):
    with tempfile.TemporaryDirectory(prefix="ovh-director-") as tmp:
        project = Path(tmp)
        (project / "BRIEF.md").write_text(f"# BRIEF\n## Spec\n- Effort: {effort}\n- Director: {director}\n- Stops: default\n", encoding="utf-8")
        (project / "REVIEW.md").write_text("# REVIEW\n", encoding="utf-8")
        if decided:
            (project / "DECISIONS.md").write_text(f"| Item | 状态 |\n|---|---|\n| {decided} | 已定：A |\n", encoding="utf-8")
        result = S.collect(project, light=True)
        assert result["plan"] == S.collect(project)["plan"]
        if decided == "hook":
            assert result["next_step"]["do"].startswith("the Director line keeps outline")
        return result["plan"]


assert plan()["zh"] == "中间不停，做完给你看"
assert plan("concept=own, outline=own") == {
    "zh": "中间停下给你看：立意、大纲", "en": "It stops for you at the concept, the outline"}
assert plan("hook=own, outline=own", decided="hook") == {
    "zh": "中间停下给你看：大纲", "en": "It stops for you at the outline"}
assert plan("voice=own", "standard") == {
    "zh": "中间停下给你看：立意、配音、初版", "en": "It stops for you at the concept, the voice, the first draft"}
assert plan("voice=own", "standard", decided="voice") == plan(effort="standard")
assert plan("script=own, voice=own, stop=E1", "standard") == {
    "zh": "中间停下给你看：立意、文案、配音、初版", "en": "It stops for you at the concept, the script, the voice, the first draft"}
assert plan("hook=own", "standard") == {
    "zh": "中间停下给你看：立意、开场、初版", "en": "It stops for you at the concept, the opening, the first draft"}
assert plan("stop=E4", "standard") == {
    "zh": "中间停下给你看：立意、第一章样片、初版", "en": "It stops for you at the concept, the first chapter, the first draft"}
assert plan("concept=own", "standard") == plan(effort="standard")
# An external type can list a storyboard gate even when quick skips it.
assert S.standing.plan_line({"stops": {"gates": ["2"]}, "stations": [{"id": "2", "state": "skipped"}]}) == plan()

d = S.director_own
named = set(re.findall(r"`(\w+)`", next(x for x in open("playbook/01-pipeline.md", encoding="utf-8") if x.startswith("- **能点名的事**")).split("。")[0]))
sys.exit(0 if d("hook=own, stop=E1, rest=delegate") == {"hook": "1"} and d("Voice = OWN，script=own") == {"voice": "E1", "script": "E1"} and d("default") == {} and d("hook=review") == {} and d("nope=own") == {"nope": None} \
  and set(d("hook=review, rest=own")) == set(S.OWN_STOP) - {"hook"} and set(S.OWN_STOP.values()) <= set(S.ORDER) and named == set(S.OWN_STOP) else 1)
