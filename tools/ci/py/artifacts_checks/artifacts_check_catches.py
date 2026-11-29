import copy, json, sys
sys.path.insert(0, "tools")
import artifacts as A
t = A.table()
cmds = {c["name"]: c for c in A.stages_table()["commands"]}
by = lambda tt, i: next(e for e in tt["artifacts"] if e["id"] == i)   # noqa: E731
def rules(change):
    x = copy.deepcopy(t); change(x); return A.own_rules(x, cmds)
def seen(word, got, what):
    return [] if any(word in g for g in got) else [f"{what}: no problem naming {word!r} in {got[:3]}"]
bad = []
bad += seen("is no command", rules(lambda x: by(x, "brief")["writers"].append("no-such")), "a writer that is no command")
bad += seen("only a reader can be page", rules(lambda x: by(x, "brief")["writers"].append("page")), "page as a writer")
bad += seen("no doc", rules(lambda x: by(x, "brief").update(doc="")), "no doc")
bad += seen("no such section", rules(lambda x: by(x, "shots").update(doc="playbook/01-pipeline.md#没有这一节")), "a section that is not there")
bad += seen("ids of this table", rules(lambda x: by(x, "cues")["stale"].update({"from": ["no-such"]})), "stale from an unknown id")
bad += seen("no rule for it", rules(lambda x: by(x, "brief").update(stale={"from": ["edit"], "by": "sha256", "recorded_in": "edit.json"})), "a stale with no rule")
bad += seen("its stale is null", rules(lambda x: by(x, "cues").update(stale=None)), "a rule with no stale")
bad += seen("is none of", rules(lambda x: by(x, "brief").update(path="<name>.md")), "a placeholder the table does not know")
bad += seen("one plain Chinese line", rules(lambda x: by(x, "brief").update(purpose="in English")), "a purpose in English")
x = copy.deepcopy(t); by(x, "gate-1")["schema"] = None; by(x, "gate-2")["schema"] = None; by(x, "gate-3")["schema"] = None; by(x, "gate-other")["schema"] = None
bad += seen("no entry of tools/artifacts.json names it", A.schema_problems(x), "a schema no entry names")
x = copy.deepcopy(t); by(x, "shots")["schema"] = "tools/schemas/no-such.schema.json"
bad += seen("no such file", A.schema_problems(x), "a schema file that is not there")
x = copy.deepcopy(t); by(x, "frames")["clean"] = "stays"
bad += seen("lists under rebuilt", A.clean_problems(x), "clean that tools/clean.py does not do")
x = copy.deepcopy(t); by(x, "shots")["clean"] = "rebuilt"
bad += seen("keeps", A.clean_problems(x), "clean that says a kept file goes")
c2 = copy.deepcopy(cmds); c2["render"]["writes"].append("<project>/out/new-kind.bin and <project>/brand-new.json")
bad += seen("brand-new.json: no entry", A.writes_problems(t, c2), "a write no entry matches")
c2 = copy.deepcopy(cmds); c2["sheet"]["writes"].append("<project>/shots.json")
bad += seen("does not list it in writers", A.writes_problems(t, c2), "a write by a command the entry does not list")
x = copy.deepcopy(t); x["ignored_writes"].append({"path": "gone/nothing.json", "why": "no reason"})
bad += seen("no command writes it now", A.writes_problems(x, cmds), "a stale line of ignored_writes")
x = copy.deepcopy(t); by(x, "gate-1")["writers"] = ["check"]
bad += seen("writers lists check", A.writes_problems(x, cmds), "a writer changed to a real command that does not write it")
bad += seen("gate-1 does not list it in writers", A.writes_problems(x, cmds), "gate ① with no gate among its writers")
for i in ("gate-1", "gate-2", "gate-3", "gate-other", "brief", "ledger"):
    x = copy.deepcopy(t); by(x, i)["writers"] = []
    bad += seen(f"{i} does not list it in writers", A.writes_problems(x, cmds), f"{i} with its writers taken out")
x = copy.deepcopy(t); by(x, "mix-record")["writers"] = ["tts"]
bad += seen("mix-record: writers lists tts", A.writes_problems(x, cmds), "an entry whose writer's lines never name it")
c2 = copy.deepcopy(cmds); c2["mix"]["writes"] = [w for w in c2["mix"]["writes"] if ".mix.json" not in w]
bad += seen("mix-record: writers lists mix", A.writes_problems(t, c2), "a writer whose line no longer names the file")
x = copy.deepcopy(t); x["artifacts"] = [e for e in x["artifacts"] if e["format"] != "lock"]
bad += seen("nothing needs it now", A.writes_problems(x, cmds), "a line of NOT_SAID nothing needs")
import schemalite
for sch in ({"items": [{"type": "string"}]}, {"properties": {"a": {"items": [{"type": "integer"}]}}}, {"$defs": {"d": {"anyOf": [{"items": []}]}}}):
    if "items (a list)" not in schemalite.keywords(sch):
        bad.append(f"schemalite.keywords lets a list-form items through in {sch}")
if schemalite.keywords({"items": {"type": "string"}, "properties": {"a": {"items": {"type": "integer"}}}}):
    bad.append("schemalite.keywords refuses an items that is one schema")
print("\n".join(bad)); sys.exit(1 if bad else 0)
