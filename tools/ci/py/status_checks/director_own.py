import re, sys; sys.path.insert(0, "tools"); import status as S; d = S.director_own
from standing import plan_line


def plan(director="default", gates=(), checkpoints=(), states=None):
    return plan_line({"project": {"director": director}, "stops": {"gates": gates, "checkpoints": checkpoints},
                      "stations": [{"id": k, "state": v} for k, v in (states or {}).items()]})


# Quick has no default stops. Its director may still ask for a choice at one.
assert plan()["zh"] == "中间不停，做完给你看"
assert plan("concept=own, outline=own", states={"1": "in_progress"}) == {
    "zh": "中间停下给你看：立意、大纲", "en": "It stops for you at the concept, the outline"}
assert plan("hook=own", ["2"], states={"1": "in_progress", "2": "skipped"})["en"] == "It stops for you at the opening"
assert plan("voice=own", ["1", "3"], states={"E1": "not_started"}) == {
    "zh": "中间停下给你看：立意、配音、初版", "en": "It stops for you at the concept, the voice, the first draft"}
assert plan("script=own, stop=E1", ["1", "3"], ["E1"], {"E1": "in_progress"})["zh"].count("文案") == 1
assert plan("voice=own", ["1", "3"], states={"1": "done", "3": "in_progress"}) == plan(gates=["1", "3"])

named = set(re.findall(r"`(\w+)`", next(x for x in open("playbook/01-pipeline.md", encoding="utf-8") if x.startswith("- **能点名的事**")).split("。")[0]))
sys.exit(0 if d("hook=own, stop=E1, rest=delegate") == {"hook": "1"} and d("Voice = OWN，script=own") == {"voice": "E1", "script": "E1"} and d("default") == {} and d("hook=review") == {} and d("nope=own") == {"nope": None} \
  and set(d("hook=review, rest=own")) == set(S.OWN_STOP) - {"hook"} and set(S.OWN_STOP.values()) <= set(S.ORDER) and named == set(S.OWN_STOP) else 1)
