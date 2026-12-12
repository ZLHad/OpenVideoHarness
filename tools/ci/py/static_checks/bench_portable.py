"""The benchmark CLI on synthetic local artifacts, with no engine, media tools, or network."""
import base64
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
import schemalite  # noqa: E402

BENCH = ROOT / "tools/bench/bench.py"
CORE = ["H", "P", "S", "R1", "R2"]
EXTENDED = ["T", "E"]
DIMENSIONS = ("concept", "audience_fit", "pacing", "craft", "readability", "motion", "sound", "ending")
CHECK_SCHEMA = schemalite.load(ROOT / "tools/schemas/output/check.schema.json")
PNG = base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+a3ioAAAAASUVORK5CYII=")
CHECKED_NS = 1760000000000000000   # the film's mtime_ns that check_file's records keep (with "size": 256)
# textcheck.json as tools/textcheck/textcheck.mjs writes it: fail = the failed read + one distinct error; warn = not drawn,
# unmeasured, bad window, the failed read missing part of its window, the unstable read, a flagged extra line, a caption
# over a bright picture, one interface span
TEXTCHECK = {"composition": "index.html", "size": [1080, 1920], "duration": 42, "registry": "texts.json",
             "options": {"captionClose": 0.3, "samples": 3},
             "reads": [{"text": "A", "status": "ok", "missingAt": [], "unstable": False},
                       {"text": "B", "status": "fail", "missingAt": [1.5], "unstable": False},
                       {"text": "C", "status": "not drawn"}, {"text": "D", "status": "unmeasured", "unstable": True},
                       {"text": "E", "status": "dom"}, {"text": "F", "status": "bad window"}],
             "extra": [{"text": "x", "flagged": True}, {"text": "y", "flagged": False}],
             "captions": [{"text": "c1", "worst": {"close": 0.5}}, {"text": "c2", "worst": {"close": 0.1}}],
             "ui": {"spans": [{"name": "bar"}], "checked": 3},
             "errors": [{"t": 1, "msg": "boom\nstack one"}, {"t": 2, "msg": "boom\nstack two"}]}


def cli(*args, rc=0, cwd=ROOT):
    command = [sys.executable, str(BENCH), *map(str, args)]
    result = subprocess.run(command, cwd=cwd, capture_output=True, encoding="utf-8", timeout=30, stdin=subprocess.DEVNULL)
    assert result.returncode == rc, f"{args}: exit {result.returncode}, expected {rc}\n{result.stdout}\n{result.stderr}"
    return result


def record(*args, **kw):
    return json.loads(cli(*args, "--json", **kw).stdout)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def save(path, value):
    return write(path, json.dumps(value, ensure_ascii=False))


def check_catalog():
    schema = schemalite.load(BENCH.with_name("tasks.schema.json"))
    catalog = schemalite.load(BENCH.with_name("tasks.json"))
    assert schemalite.problems(schema, catalog) == []
    assert sorted(schemalite.keywords(schema)) == []   # keywords() returns a set.
    core = record("list", "--suite", "core")
    extended = record("list", "--suite", "extended")
    assert record("list") == {**catalog, "suite": "all"}
    assert core["version"] == 1 and core["suite"] == "core"
    assert [task["id"] for task in core["tasks"]] == CORE
    assert [task["id"] for task in extended["tasks"]] == EXTENDED
    assert {task["contrast_pair"] for task in core["tasks"] if task["id"] in ("R1", "R2")} == {"critical-illness"}
    assert cli("list").stdout.splitlines()[0].split("\t") == ["ID", "SUITE", "PAIR", "ASPECT", "EFFORT", "NARRATION", "TITLE"]
    return core["tasks"]


def confirm_init(directory, label, tasks):
    run = record("init", directory.name, "--label", label, cwd=directory.parent)
    assert run == schemalite.load(directory / "run.json")
    assert run["version"] == 1 and run["label"] == label and run["suite"] == "core" and run["tasks"] == tasks
    assert datetime.fromisoformat(run["created_at"]).utcoffset() == timedelta(0)
    assert run["git"].keys() == {"head", "branch", "dirty"}
    head = run["git"]["head"]
    assert head is None or re.fullmatch(r"[0-9a-f]{7,40}", head)
    assert run["git"]["dirty"] is None or isinstance(run["git"]["dirty"], bool)
    assert run["docs"]["claude_bytes"] == (ROOT / "CLAUDE.md").stat().st_size
    assert run["docs"]["agents_bytes"] == (ROOT / "AGENTS.md").stat().st_size
    assert all({"type", "quick", "start", "standard", "sound", "max", "engine"} <= row.keys() for row in run["docs"]["readpath"])
    assert run["docs"]["readpath"]
    for task in tasks:
        folder = directory / "tasks" / task["id"]
        prompt = (folder / "PROMPT.txt").read_text(encoding="utf-8")
        assert prompt == task["prompt"] + "\n" and task["purpose_hint"] not in prompt
        meta = schemalite.load(folder / "meta.json")
        assert meta == {"version": 1, "task_id": task["id"], "notes": "", **dict.fromkeys(
            ("project", "runner", "model", "wall_s", "tokens_in", "tokens_out", "cost_usd"))}
    assert "not empty" in cli("init", directory, rc=2).stderr
    return run


def metadata(directory, task_id, **fields):
    path = directory / "tasks" / task_id / "meta.json"
    save(path, {**schemalite.load(path), **fields})


def check_file(project, name, *, passes, still=None, opening=None, kinds=(), private=""):
    findings = [{"kind": kind, "severity": severity, "message": private, "t": 0.0, "t1": None,
                 "frame": None, "frames": None, "evidence": {"image": private}, "confirmed": None}
                for kind, severity in kinds]
    motion = None if still is None else {"moving": 1 - still, "still_share": still, "cuts": 4}
    if opening is not None:
        events, least = opening
        motion["opening"] = {"seconds": 3.0, "events": events, "cuts": 0, "starts": events,
                             "first": 0.25 if events else None, "still_share": still, "least": least, "warn": events < least}
    report = {"version": 1, "tool": "bin/vh check", "video": (project / "out/final.mp4").as_posix(),
              "project": project.as_posix(), "record": (project / "out/check" / name).as_posix(),
              "t": 1760000000.0, "at": "2025-10-09T08:53:20+0000", "size": 256, "mtime_ns": 1760000000000000000,
              "args": {"allow": None, "against": None}, "exit": 0 if passes else 1, "verdict": "pass" if passes else "fail",
              "counts": {severity: sum(f["severity"] == severity for f in findings) for severity in ("fail", "warn", "info")},
              "probe": {"duration": 42.0, "size": 256, "streams": []}, "motion": motion, "findings": findings,
              "skipped": [{"check": "captions", "why": private}]}
    assert schemalite.problems(CHECK_SCHEMA, report) == []
    return save(project / "out/check" / name, report)


def film(path, ns, size=256):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\0" * size)
    os.utime(path, ns=(ns, ns))
    return path


def make_projects(a, b, secrets):
    ha, hb = (directory / "tasks/H/project" for directory in (a, b))
    private = "\n".join(secrets)
    label = secrets[6]
    brief = ("# BRIEF\n\n- Effort: quick <!-- note -->\n- **Watch on:** phone\nPace：brisk\n"
             "- Output: 1080x1920, 30 fps, exactly 42s\n\n## Strategy\n讲给通勤时刷视频的人。\n"
             "- Concept (one line): 用冷热两杯水讲气流。\n\n" + private + "\n")
    write(ha / "BRIEF.md", brief)
    write(hb / "BRIEF.md", brief.replace("## Strategy", "## 策略"))
    passing = check_file(ha, "final.check.json", passes=True, still=0.46, opening=(3, 2), kinds=[("check.spec", "info")], private=private)
    older = check_file(ha, "zzz-old.check.json", passes=False, still=0.99, opening=(0, 2))
    tied = check_file(ha, "aaa-tie.check.json", passes=False, still=0.99, opening=(0, 2))
    for path, ns in ((passing, 1760000100000000000), (older, 1760000000000000000), (tied, 1760000100000000000)):
        os.utime(path, ns=(ns, ns))
    check_file(hb, "draft.check.json", passes=False, still=0.92, opening=(0, 2),
               kinds=[("check.opening", "warn"), ("check.freeze", "fail"), ("check.freeze", "warn")], private=private)
    for project, concept, motion in ((ha, 6.5, 7), (hb, 8.5, 9)):
        folder = project / "out/check"
        save(folder / "final.av-review.json", {"version": 1, "scores": {"concept": concept, "motion": motion, "omitted": True},
             "findings": [{"category": "opening", "severity": "warn", "path": private}, {"category": "opening", "severity": "info"},
                          {"category": project.as_posix(), "severity": private}], "source": private})
        # Pictures that are not contact sheets may carry names (a concept board draws the slug): never packed.
        for name in (f"{project.parents[2].name}-frames.png", "concept-board.png", "rhythm.png", "cast-final-101010.png",
                     "scale-fail-1.png"):
            (folder / name).write_bytes(PNG + label.encode("utf-8"))
        film(project / "out/final.mp4", CHECKED_NS)
    # H in A: the final film, checked and unchanged, with a newer draft beside it; the draft's review and sheet are newer.
    film(ha / "out/draft.mp4", CHECKED_NS + 500 * 10**9)
    draft_review = save(ha / "out/check/draft.av-review.json", {"version": 1, "scores": {"concept": 1, "motion": 1}})
    os.utime(draft_review, ns=(CHECKED_NS + 900 * 10**9,) * 2)
    for name, tag in (("final-sheet-120000.png", b"own"), ("final-sheet-gray-120001.png", b"gray"), ("draft-sheet-130000.png", b"draft")):
        (ha / "out/check" / name).write_bytes(PNG + b"\0" + tag)
    # H in B: its final film has no record or sheet of its own, so the draft's are taken and said to be another film's.
    (hb / "out/check/draft-sheet-100000.png").write_bytes(PNG + b"\0b-draft")
    save(ha / "out/check/textcheck/textcheck.json", TEXTCHECK)
    save(hb / "out/check/textcheck/textcheck.json", {"reads": [{"status": "fail"}, {"status": "ok"}, None, "bad"]})
    save(ha / "out/check/readcheck.json", {"summary": {"counts": {"fails": ["a"], "warnings": 2}}})
    save(hb / "out/check/readcheck-frame.json", [{"severity": "warn"}, {"severity": "warn"}, {"state": "fail"}, []])
    pa = a / "tasks" / "数据故事"
    pb = b / "portable project"
    check_file(pa, "final.check.json", passes=True)
    check_file(pb, "older.check.json", passes=True, still=0.625)
    write(pa / "BRIEF.md", "<!-- Audience: fake -->\n- **Purpose:** 讲里程碑间隔\n- Concept (one line): {placeholder}\n")
    check_file(a / "tasks/P/project", "fallback.check.json", passes=False)
    metadata(a, "H", runner="manual", model="test-model", wall_s=30, tokens_in=100, tokens_out=40, cost_usd=0.125)
    metadata(b, "H", runner="local", model="test-model", wall_s=40, tokens_in=150, tokens_out=55, cost_usd=0.25)
    metadata(a, "P", project="../数据故事", wall_s=50, cost_usd=0)
    metadata(b, "P", project=str(pb), wall_s=65)
    write(a / "tasks/S/BRIEF.md", "# Test\n```\nAudience: sample only\nConcept: an example only\n```\n")
    (b / "tasks/S/out").mkdir()
    write(b / "tasks/R1/project/BRIEF.md", "## 立意\n两张账单：并排解释两种保障。\n- 观众：刚接触保险的人\n")
    (a / "tasks/R2/project").mkdir()
    metadata(a, "R2", project="./not-produced")
    return ha, hb, pa, pb


def check_measurement(a, b, projects):
    first, second = (record("measure", folder) for folder in (a, b))
    assert first == schemalite.load(a / "summary.json") and second == schemalite.load(b / "summary.json")
    assert first["version"] == second["version"] == 1
    rows_a, rows_b = ({t["id"]: t for t in doc["tasks"]} for doc in (first, second))
    assert [row["status"] for row in rows_a.values()] == ["pass", "pass", "unchecked", "missing", "missing"]
    assert [row["status"] for row in rows_b.values()] == ["fail", "pass", "unchecked", "unchecked", "missing"]
    ha, hb, pa, pb = projects
    for row, project in ((rows_a["H"], ha), (rows_b["H"], hb), (rows_a["P"], pa), (rows_b["P"], pb)):
        assert row["project"] == project.as_posix() and "\\" not in row["project"]
        assert row["sources"]["check"]["path"].startswith(project.as_posix() + "/out/check/")
        assert "\\" not in row["sources"]["check"]["path"]
    h, fail = rows_a["H"], rows_b["H"]
    assert h["brief"] == {"effort": "quick", "watch_on": "phone", "pace": "brisk", "output": "1080x1920, 30 fps, exactly 42s",
                           "has_strategy_block": True, "has_concept": True}
    assert rows_a["P"]["brief"]["has_strategy_block"] and not rows_a["P"]["brief"]["has_concept"]
    assert not rows_a["S"]["brief"]["has_strategy_block"] and not rows_a["S"]["brief"]["has_concept"]
    assert rows_b["R1"]["brief"]["has_strategy_block"] and rows_b["R1"]["brief"]["has_concept"]
    assert h["sources"]["check"]["path"].endswith("/final.check.json") and h["sources"]["check"]["of_film"] is True
    assert h["film"] == (ha / "out/final.mp4").resolve().as_posix() and h["check_freshness"] == "current"
    assert h["sources"]["av_review"]["path"].endswith("/final.av-review.json")
    assert h["av_review_freshness"] == fail["av_review_freshness"] == "current"
    assert rows_a["P"]["av_review_freshness"] is None
    assert fail["sources"]["check"]["path"].endswith("/draft.check.json") and fail["check_freshness"] == "other_film"
    assert rows_a["P"]["check_freshness"] == "unknown" and rows_a["P"]["film"] is None
    assert rows_a["R2"]["reason"].startswith("meta.json project './not-produced' is not a folder")
    assert rows_a["R1"]["reason"].startswith("no project") and h["reason"] is None
    assert h["check"]["probe"] == {"duration": 42.0} and h["check"]["skipped"] == ["captions"]
    assert fail["check"]["exit"] == 1 and fail["check"]["counts"] == {"fail": 1, "warn": 2, "info": 0}
    assert fail["check"]["finding_kinds"] == {"check.opening": 1, "check.freeze": 2}
    assert h["slide_deck_risk"] == {"value": 0.14, "advisory": True, "formula": "still_share_and_opening_events_v1",
                                    "inputs": {"still_share": 0.46, "opening_events": 3, "opening_least": 2}}
    assert fail["slide_deck_risk"]["value"] == 1.0 and rows_b["P"]["slide_deck_risk"]["value"] == 0.5
    assert all(rows_a[task]["slide_deck_risk"]["value"] is None for task in ("P", "S", "R1", "R2"))
    av = h["av_review"]
    assert av["scores"] == {"concept": 6.5, "motion": 7}
    assert av["findings"]["total"] == 3 and av["findings"]["by_category"]["opening"] == 2
    assert av["findings"]["by_severity"]["warn"] == 1
    assert h["textcheck"] == {"fail": 2, "warn": 8} and h["readcheck"] == {"fail": 1, "warn": 2}
    assert rows_a["P"]["textcheck"] is None
    assert fail["textcheck"] == {"fail": 1, "warn": 0} and fail["readcheck"] == {"fail": 1, "warn": 2}
    assert h["model"] == "test-model" and h["runner"] == "manual"
    ag, bg = first["aggregates"], second["aggregates"]
    assert (ag["total_tasks"], ag["present_tasks"], ag["checked_tasks"], ag["floor_pass_count"], ag["floor_pass_rate"]) == (5, 3, 2, 2, 1.0)
    assert (bg["present_tasks"], bg["checked_tasks"], bg["floor_pass_count"], bg["floor_pass_rate"]) == (4, 2, 1, 0.5)
    assert (ag["stale_checks"], bg["stale_checks"], ag["unreadable_tasks"]) == (0, 1, 0)
    assert bg["mean_opening_events"] == 0 and bg["mean_slide_deck_risk"] == 0.75
    assert ag["total_wall_s"] == 80 and ag["mean_wall_s"] == 40 and ag["total_tokens_out"] == 40
    assert ag["total_cost_usd"] == 0.125 and ag["mean_cost_usd"] == 0.0625
    assert bg["mean_av_review_scores"] == {"concept": 8.5, "motion": 9}


def expected_mapping(seed):
    result = {}
    for task in CORE:
        value = hashlib.sha256(f"{seed}:{task}".encode("utf-8")).digest()[0]
        first = "B" if value % 2 else "A"
        result[task] = {f"{task}-1": first, f"{task}-2": "A" if first == "B" else "B"}
    return result


def verify_packet(packet, manifest, tasks, secrets):
    for path in packet.rglob("*"):
        assert path.name.casefold() not in {"meta.json", "run.json"}
        relative = path.relative_to(packet).as_posix().casefold()
        assert all(secret.casefold() not in relative for secret in secrets), path
        if path.is_file() and path.suffix.lower() in (".md", ".txt", ".json"):
            text = path.read_text(encoding="utf-8").casefold()
            assert all(secret.casefold() not in text for secret in secrets), path
    template = schemalite.load(packet / "scores.template.json")
    assert template["version"] == 1 and list(template["pairs"]) == CORE
    assert re.fullmatch(r"[0-9a-f]{64}", template["manifest"]) and template["manifest"] not in json.dumps(manifest)
    assert template["items"].keys() == {item for pair in manifest["mapping"].values() for item in pair}
    guide = (packet / "PROMPT.md").read_text(encoding="utf-8")
    assert "purpose_fit" in guide and "better_purpose_fit" in guide and "purpose_divergence" not in guide
    for task in tasks:
        for item_id in manifest["mapping"][task["id"]]:
            item = packet / "items" / item_id
            assert (item / "PROMPT.txt").read_text(encoding="utf-8") == task["prompt"] + "\n"
            rubric = template["items"][item_id]
            assert all(rubric[dim] is None for dim in DIMENSIONS) and rubric["notes"] == ""
            assert ("purpose_fit" in rubric) == (task["id"] in ("R1", "R2"))
            if task["id"] == "H":
                sheets = sorted(path.name for path in (item / "sheets").iterdir())
                if manifest["mapping"]["H"][item_id] == "A":   # the final film's sheets, colour then gray
                    assert sheets == ["sheet-01.png", "sheet-02.png"]
                    assert [(item / "sheets" / name).read_bytes() for name in sheets] == [PNG + b"\0own", PNG + b"\0gray"]
                else:   # no sheet of its own film: the contact sheets there are
                    assert sheets == ["sheet-01.png"] and (item / "sheets/sheet-01.png").read_bytes() == PNG + b"\0b-draft"
                assert "用冷热两杯水讲气流" in (item / "BRIEF.md").read_text(encoding="utf-8")
                if manifest["mapping"]["H"][item_id] == "A":
                    assert "Main domain example." in (item / "BRIEF.md").read_text(encoding="utf-8")
                check = schemalite.load(item / "check.summary.json")
                assert check.keys() == {"verdict", "exit", "counts", "probe", "motion", "finding_kinds"}
                assert check["verdict"] == ("pass" if manifest["mapping"]["H"][item_id] == "A" else "fail")
                av = schemalite.load(item / "av-review.summary.json")
                assert av.keys() == {"scores", "findings"}
                assert av["findings"]["by_category"] == {"opening": 2}
    return template


def fill_scores(template):
    expected = expected_mapping(42)
    scores = deepcopy(template)
    for task_id, mapping in expected.items():
        by_arm = {arm: item for item, arm in mapping.items()}
        for arm, item in by_arm.items():
            scores["items"][item].update({key: 6 if arm == "A" else 8 for key in DIMENSIONS})
            if task_id in ("R1", "R2"):
                scores["items"][item]["purpose_fit"] = (5 if arm == "A" else 8) + int(task_id == "R2")
        pair = scores["pairs"][task_id]
        pair.update(more_novel=by_arm["A"], better_craft=by_arm["B"], would_ship="tie", idea_similarity=7)
        if task_id in ("R1", "R2"):
            pair["better_purpose_fit"] = by_arm["B"] if task_id == "R1" else "tie"
    return scores


def compare_runs(a, b, pack, template):
    objective = record("compare", a, b)
    ag = objective["aggregates"]
    assert objective["blind"] is None
    assert [row["id"] for row in objective["tasks"]] == CORE
    assert ag["floor_pass_rate"] == {"a": 1.0, "b": 0.5, "delta": -0.5}
    assert ag["total_wall_s"]["delta"] == 25 and ag["mean_opening_events"]["delta"] == -3
    assert ag["mean_av_review_scores"]["motion"]["delta"] == 2
    h = objective["tasks"][0]
    assert h["status"] == {"a": "pass", "b": "fail"}
    assert math.isclose(h["metrics"]["still_share"]["delta"], 0.46) and h["metrics"]["slide_deck_risk"]["delta"] == 0.86
    assert h["metrics"]["tokens_in"]["delta"] == 50 and h["metrics"]["cost_usd"]["delta"] == 0.125
    assert h["av_review"]["concept"]["delta"] == 2
    docs = objective["docs"]
    assert docs["claude_bytes"]["delta"] == 37 and docs["agents_bytes"]["delta"] == -8
    first_type = schemalite.load(a / "run.json")["docs"]["readpath"][0]["type"]
    assert docs["readpath"][first_type]["quick"]["delta"] == -200
    assert docs["readpath"][first_type]["standard"]["delta"] == 777
    assert "only-on-b" not in docs["readpath"]
    assert "## 客观指标" in cli("compare", a, b).stdout

    manifest = pack / "manifest.json"
    assert "supplied together" in cli("compare", a, b, "--manifest", manifest, rc=2).stderr
    scores = fill_scores(template)
    scores_path = save(pack / "packet/scores.json", scores)
    report = pack / "result.md"
    arguments = ("compare", a, b, "--manifest", manifest, "--scores", scores_path)
    blind = record(*arguments, "--out", report)["blind"]
    assert all(blind["scores"][dim] == {"a": 6, "b": 8, "delta": 2} for dim in DIMENSIONS)
    assert blind["scores"]["purpose_fit"] == {"a": 5.5, "b": 8.5, "delta": 3.0}
    assert blind["wins"] == {"more_novel": {"A": 5, "B": 0, "tie": 0}, "better_craft": {"A": 0, "B": 5, "tie": 0},
                             "would_ship": {"A": 0, "B": 0, "tie": 5}, "better_purpose_fit": {"A": 0, "B": 1, "tie": 1}}
    assert blind["mean_idea_similarity"] == 7
    assert "## 盲评分数" in report.read_text(encoding="utf-8") and "| purpose_fit | 5.5 | 8.5 | 3 |" in report.read_text(encoding="utf-8")
    assert "does not match" in cli("compare", b, a, "--manifest", manifest, "--scores", scores_path, rc=1).stderr

    for section, key, field, value, error in (
            ("items", "H-1", "concept", 11, "H-1.concept"), ("items", "H-1", "motion", True, "H-1.motion"),
            ("pairs", "H", "more_novel", "R1-1", "H.more_novel"), ("pairs", "R2", "idea_similarity", 7.5, "R2.idea_similarity")):
        bad = deepcopy(scores)
        bad[section][key][field] = value
        save(scores_path, bad)
        assert error in cli(*arguments, rc=1).stderr
    save(scores_path, {**scores, "items": {**scores["items"], "S-3": scores["items"]["S-1"]}})
    assert "S-3" in cli(*arguments, rc=1).stderr
    save(scores_path, {**scores, "version": 2})
    assert "version 1" in cli(*arguments, rc=1).stderr

    # Scores belong to the pack they were filled for.
    save(scores_path, {key: value for key, value in scores.items() if key != "manifest"})
    assert "no manifest fingerprint" in cli(*arguments, rc=1).stderr
    save(scores_path, {**scores, "manifest": "0" * 64})
    assert "another blind pack" in cli(*arguments, rc=1).stderr
    # A task is scored whole or not at all: both items, and its pair row exactly then.
    def subset(items, pairs, **changes):
        chosen = {"version": 1, "manifest": scores["manifest"], "items": {k: deepcopy(scores["items"][k]) for k in items},
                  "pairs": {k: scores["pairs"][k] for k in pairs}}
        for item, field in changes.items():
            del chosen["items"][item.replace("_", "-")][field]
        return save(scores_path, chosen)
    subset(("H-1", "P-2"), ("H", "P"))
    assert "scores cover H-1 but not H-2" in cli(*arguments, rc=1).stderr
    subset(("H-1", "H-2"), ())
    assert "pair H must be given exactly when" in cli(*arguments, rc=1).stderr
    subset(("H-1", "H-2"), ("H", "S"))
    assert "pair S must be given exactly when" in cli(*arguments, rc=1).stderr
    subset(("R1-1", "R1-2"), ("R1",), R1_1="purpose_fit")
    assert "purpose_fit for one item of task R1" in cli(*arguments, rc=1).stderr
    subset((), ())
    assert "cover no task" in cli(*arguments, rc=1).stderr
    subset(("H-1", "H-2"), ("H",))
    partial = record(*arguments)["blind"]
    assert all(partial["scores"][dim] == {"a": 6, "b": 8, "delta": 2} for dim in DIMENSIONS)
    assert partial["wins"]["more_novel"] == {"A": 1, "B": 0, "tie": 0} and "purpose_fit" not in partial["scores"]
    save(scores_path, scores)
    invalid = schemalite.load(manifest)
    invalid["mapping"]["H"] = {"H-1": "A", "H-2": "A"}
    save(manifest, invalid)
    assert "mapping for H" in cli(*arguments, rc=1).stderr


def check_rebuilt_pack(a, b, pack, root):
    """A rebuilt pack keeps a reviewer's filled scores, and scores filled for another mapping are refused."""
    filled = pack / "packet/scores.json"
    before = filled.read_bytes()
    refused = cli("blind-pack", a, b, "--out", pack, "--seed", 43, "--force", rc=2)
    assert "holds a reviewer's scores" in refused.stderr and filled.read_bytes() == before
    moved = root / "old-scores.json"
    filled.replace(moved)
    record("blind-pack", a, b, "--out", pack, "--seed", 43, "--force")
    arguments = ("compare", a, b, "--manifest", pack / "manifest.json", "--scores", moved)
    assert "another blind pack" in cli(*arguments, rc=1).stderr
    said = cli("blind-pack", a, b, "--out", pack, "--seed", 42, "--force").stdout   # the pack the scores were filled for
    manifest = schemalite.load(pack / "manifest.json")
    assert record(*arguments)["blind"]["mean_idea_similarity"] == 7
    redactions = manifest["redactions"]
    removed = sum(row["removed"] for row in redactions.values())
    assert sorted(redactions) == ["H-1", "H-2"] and removed > 0
    assert f"{removed} identifier(s) cut from 2 brief(s), 1 line(s) dropped" in said
    item_b = next(item for item, arm in manifest["mapping"]["H"].items() if arm == "B")
    assert redactions[item_b]["lines_dropped"] == 1
    brief_b = (pack / "packet/items" / item_b / "BRIEF.md").read_text(encoding="utf-8")
    assert "Show the baseline grid." in brief_b and "Made by  here." in brief_b and "Labels" not in brief_b


def check_stale_film(a, project):
    final = project / "out/final.mp4"
    os.utime(final, ns=(CHECKED_NS + 10**9,) * 2)
    summary = record("measure", a, "--tasks", "H")
    assert summary["tasks"][0]["check_freshness"] == "stale" and summary["aggregates"]["stale_checks"] == 1
    assert "the film changed since its check" in cli("measure", a, "--tasks", "H").stdout
    os.utime(final, ns=(CHECKED_NS,) * 2)


def check_review_identity(a, b, root, project):
    review = project / "out/check/final.av-review.json"
    original = schemalite.load(review)
    current = {**original, "tool": "bin/vh av-review", "mode": "review",
               "video": "out/final.mp4", "size": 256, "mtime_ns": CHECKED_NS}
    save(review, current)
    summary = record("measure", a, "--tasks", "H")
    assert summary["tasks"][0]["av_review_freshness"] == "current"
    assert summary["aggregates"]["mean_av_review_scores"]["concept"] == 6.5

    def excluded(task, state):
        summary = record("measure", a, "--tasks", task)
        row = summary["tasks"][0]
        assert row["av_review"] is None and row["av_review_freshness"] == state
        assert row["sources"]["av_review"]["path"].endswith(".av-review.json")
        assert not summary["aggregates"]["mean_av_review_scores"]
        return row["sources"]["av_review"]

    review.rename(review.with_suffix(".saved"))
    assert excluded("H", "other_film")["of_film"] is False   # only draft.av-review.json is available
    review.with_suffix(".saved").rename(review)
    save(review, {**current, "video": "out/draft.mp4"})
    assert excluded("H", "other_film")["of_film"] is False   # the record has the right name but reviews another film
    for key in ("video", "size", "mtime_ns"):
        save(review, {k: v for k, v in current.items() if k != key})
        excluded("H", "unknown")
    save(review, {**current, "size": True})
    excluded("H", "unknown")
    save(review, {**current, "size": 257})
    excluded("H", "stale")
    save(review, {**current, "mtime_ns": CHECKED_NS - 10**9})
    assert excluded("H", "stale")["of_film"] is True   # same name and same length, rendered again
    missing = save(a / "tasks/数据故事/out/check/final.av-review.json", current)
    assert excluded("P", "unknown")["of_film"] is None
    packet = root / "review-freshness"
    manifest = record("blind-pack", a, b, "--out", packet, "--seed", 42)
    for task in ("H", "P"):
        for item, arm in manifest["mapping"][task].items():
            path = packet / "packet/items" / item / "av-review.summary.json"
            assert path.is_file() == (task == "H" and arm == "B")
    missing.unlink()
    save(review, original)


def check_unreadable(a, b, root):
    """One BRIEF that is not UTF-8 leaves the other tasks measured and packed; a byte order mark is not text."""
    brief = a / "tasks/S/BRIEF.md"
    original = brief.read_bytes()
    brief.write_bytes(b"\xb2\xe2\xca\xd4 BRIEF\n")   # GBK
    summary = record("measure", a)
    rows = {row["id"]: row for row in summary["tasks"]}
    assert rows["S"]["status"] == "unreadable" and "BRIEF.md is not UTF-8 text" in rows["S"]["reason"]
    assert rows["H"]["status"] == "pass" and summary["aggregates"]["unreadable_tasks"] == 1
    assert schemalite.load(a / "summary.json") == summary
    pack = root / "review-unreadable"
    result = cli("blind-pack", a, b, "--out", pack, "--seed", 42, "--json")
    manifest = json.loads(result.stdout)
    item = next(item for item, arm in manifest["mapping"]["S"].items() if arm == "A")
    assert list(manifest["unreadable"]) == [item] and "not UTF-8" in manifest["unreadable"][item]
    assert f"item {item} has only its prompt" in result.stderr
    assert [path.name for path in (pack / "packet/items" / item).iterdir()] == ["PROMPT.txt"]
    brief.write_bytes("﻿- Effort: quick\n- Audience: 初学者\n".encode("utf-8"))
    row = record("measure", a, "--tasks", "S")["tasks"][0]
    assert row["status"] == "unchecked" and row["brief"]["effort"] == "quick" and row["brief"]["has_strategy_block"]
    brief.write_bytes(original)


def check_briefs_and_paths(root, extended_dir):
    """Template placeholders count as missing; meta.json's project and --out take ~; a left marker names itself."""
    run = root / "briefs-run"
    record("init", run, "--tasks", "H,P,S")
    write(run / "tasks/H/project/BRIEF.md", "# BRIEF\n## Spec\n- Effort: standard  <!-- quick | standard -->\n"
          "- Output: 1080x1920, {fps} fps, exactly {N}s\n- Watch on: {watch}\n- Pace: TBD\n## Content\n"
          "- Concept (one line): {how this film tells it}\n- Purpose: {…}\n- Audience: 待定\n- Hook:\n"
          "## Strategy\n{who it is for}\n- Hook:\n\n## 立意\nTBD\n")
    metadata(run, "P", project="")
    home = root / "home"
    write(home / "elsewhere/BRIEF.md", "- Watch on: desktop\n")
    metadata(run, "S", project="~/elsewhere")
    saved = {key: os.environ.get(key) for key in ("HOME", "USERPROFILE")}
    os.environ.update(HOME=str(home), USERPROFILE=str(home))
    try:
        rows = {row["id"]: row for row in record("measure", run)["tasks"]}
        cli("compare", run, run, "--out", "~/report.md")
    finally:
        for key, value in saved.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
    assert rows["H"]["brief"] == {"effort": "standard", "watch_on": None, "pace": None, "output": None,
                                  "has_strategy_block": False, "has_concept": False}
    assert rows["P"]["status"] == "missing" and rows["P"]["reason"].startswith("meta.json project is empty")
    assert rows["S"]["project"] == (home / "elsewhere").resolve().as_posix() and rows["S"]["brief"]["watch_on"] == "desktop"
    assert (home / "report.md").read_text(encoding="utf-8").startswith("# 基准运行对比")
    marker = extended_dir / ".bench-writing"
    marker.mkdir()
    left = cli("init", extended_dir, "--suite", "extended", "--force", rc=2).stderr
    assert f"delete {marker.as_posix()}" in left and "min ago" in left
    marker.rmdir()


def main():
    tasks = check_catalog()
    with tempfile.TemporaryDirectory(prefix="ovh-bench-") as directory:
        root = (Path(directory) / "基准样本").resolve()
        root.mkdir()
        os.environ["OVH_PACKS_DIR"] = str(root / "packs")
        a, b = root / "arm-alpha-secret-token", root / "arm-beta-secret-token"
        run_a = confirm_init(a, "Workflow Alpha Private Label", tasks)
        run_b = confirm_init(b, "Workflow Beta Private Label", tasks)
        absent = root / "absent"
        assert "unknown task ID" in cli("init", absent, "--tasks", "H,XYZ", rc=2).stderr and not absent.exists()
        assert "run.json is missing" in cli("measure", absent, rc=2).stderr
        assert "bench.py measure" in cli("compare", a, b, rc=2).stderr
        extended_dir = root / "extended-baseline"
        extended = record("init", extended_dir, "--suite", "all", "--tasks", "T")
        assert extended["label"] == extended_dir.name and [t["id"] for t in extended["tasks"]] == ["T"]
        assert "no common tasks" in cli("blind-pack", a, extended_dir, "--out", absent, rc=2).stderr
        record("measure", extended_dir)
        preserved = write(extended_dir / "keep.txt", "keep\n")
        record("init", extended_dir, "--suite", "extended", "--force")
        assert preserved.is_file() and not (extended_dir / "summary.json").exists()

        run_a["git"]["branch"] = "main"
        run_a["git"]["head"] = run_a["git"]["head"] or "4c6ceca827666c87fba104550cbbffa10dd53207"
        run_b["git"].update(head="e1b2d30f9a8b7c", branch="private-beta-revision")
        run_b["docs"]["claude_bytes"] += 37
        run_b["docs"]["agents_bytes"] -= 8
        run_b["docs"]["readpath"][0]["quick"] -= 200
        run_b["docs"]["readpath"][0]["standard"] += 777
        run_b["docs"]["readpath"].append({"type": "only-on-b", "quick": 1})
        save(a / "run.json", run_a)
        save(b / "run.json", run_b)
        secrets = [a.name, b.name, a.as_posix(), b.as_posix(), str(a), str(b),
                   run_a["label"], run_b["label"], run_a["git"]["head"], run_a["git"]["head"][:7],
                   run_b["git"]["head"], run_b["git"]["head"][:7], run_b["git"]["branch"]]
        projects = make_projects(a, b, [*secrets, run_a["label"].upper(), a.as_posix().replace("/", "\\")])
        # Common words like "domain" / "main" in BRIEF.md must survive when baseline runs on branch "main".
        ha_brief = projects[0] / "BRIEF.md"
        ha_brief.write_text(ha_brief.read_text(encoding="utf-8") + "Main domain example.\n", encoding="utf-8")
        # Identifiers are cut only as whole tokens; a line holding one inside a longer word is dropped, and counted.
        hb_brief = projects[1] / "BRIEF.md"
        hb_brief.write_text(hb_brief.read_text(encoding="utf-8") + "Show the baseline grid.\nMade by "
                            f"{run_b['label']} here.\n{run_b['label']}s stay out of review.\n", encoding="utf-8")

        first, second, third = (root / name for name in ("review-one", "review-two", "review-three"))
        before = record("blind-pack", a, b, "--out", first, "--seed", 42)
        assert before["mapping"] == expected_mapping(42) and before == schemalite.load(first / "manifest.json")
        assert before["arm_a"] == {"label": run_a["label"], "git_head": run_a["git"]["head"], "dir": a.as_posix()}
        assert not (a / "summary.json").exists() and not (b / "summary.json").exists()
        assert not (first / "packet/manifest.json").exists()
        verify_packet(first / "packet", before, tasks, secrets)
        check_measurement(a, b, projects)

        after = record("blind-pack", a, b, "--out", second, "--seed", 42)
        assert after == before
        assert "not empty" in cli("blind-pack", a, b, "--out", second, rc=2).stderr
        template = verify_packet(second / "packet", after, tasks, secrets)
        for path in (first / "packet").rglob("*"):
            if path.is_file():
                assert path.read_bytes() == (second / "packet" / path.relative_to(first / "packet")).read_bytes()
        shuffled = record("blind-pack", a, b, "--out", third, "--seed", 43)
        assert shuffled["mapping"] == expected_mapping(43) and shuffled["mapping"] != after["mapping"]
        verify_packet(third / "packet", shuffled, tasks, secrets)
        stale = write(third / "packet/obsolete.txt", "old packet\n")
        kept = write(third / "keep.txt", "keep\n")
        record("blind-pack", a, b, "--out", third, "--seed", 43, "--force")
        assert kept.is_file() and not stale.exists()
        # A label that is a plain word could only be cut out of ordinary text: refused before anything is written.
        for label in ("version", "Baseline", "基线", "ab-"):
            save(a / "run.json", {**run_a, "label": label})
            refused = cli("blind-pack", a, b, "--out", third, "--seed", 42, "--force", rc=2)
            assert "plain word" in refused.stderr and schemalite.load(third / "manifest.json") == shuffled
        save(a / "run.json", {**run_a, "label": "audience_fit"})   # distinctive, but a fixed field of the packet
        collision = cli("blind-pack", a, b, "--out", third, "--seed", 42, "--force", rc=1)
        assert "contains an arm identifier" in collision.stderr and schemalite.load(third / "manifest.json") == shuffled
        save(a / "run.json", run_a)
        unsafe_sheet = projects[0] / "out/check/final-sheet-235959.png"   # a contact sheet carrying a label in its data
        unsafe_sheet.write_bytes(PNG + run_a["label"].encode("utf-8"))
        collision = cli("blind-pack", a, b, "--out", third, "--seed", 42, "--force", rc=1)
        assert "contains an arm identifier" in collision.stderr and schemalite.load(third / "manifest.json") == shuffled
        unsafe_sheet.unlink()
        # Both items of a pair answer one prompt: a prompt that changed between the arms' catalogues is refused.
        changed = deepcopy(run_b)
        changed["tasks"][1]["prompt"] += "（改）"
        save(b / "run.json", changed)
        refused = cli("blind-pack", a, b, "--out", third, "--seed", 42, "--force", rc=2)
        assert "task P has a different prompt" in refused.stderr and schemalite.load(third / "manifest.json") == shuffled
        save(b / "run.json", run_b)

        compare_runs(a, b, second, template)
        check_rebuilt_pack(a, b, second, root)
        subset = record("measure", a, "--tasks", "H")
        assert subset["aggregates"]["total_tasks"] == 1 and [t["id"] for t in subset["tasks"]] == ["H"]
        assert record("compare", a, b)["aggregates"]["floor_pass_rate"]["delta"] == -1.0
        check_stale_film(a, projects[0])
        check_review_identity(a, b, root, projects[0])
        check_unreadable(a, b, root)
        check_briefs_and_paths(root, extended_dir)
    print("benchmark catalog, offline measurements, blind packet isolation and unblinding passed")


if __name__ == "__main__":
    main()
