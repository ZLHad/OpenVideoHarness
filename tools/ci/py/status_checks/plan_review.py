"""A change request is never an approval. Exercise the published files, both status views and both gates."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]


def run(*args, rc=0):
    r = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=30)
    assert r.returncode == rc, (args, r.returncode, r.stdout[:800], r.stderr[:800])
    return r.stdout


def vh(*args, rc=0):
    return json.loads(run(os.environ.get("VH_BASH") or "bash", ROOT / "bin/vh", *args, "--json", rc=rc))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def check(p):
    out = p / "out/review"
    notes = out / "feedback"
    notes.mkdir(parents=True)
    review = p / "REVIEW.md"
    br = p / "BRIEF.md"
    body = ("# BRIEF — A tide\n## Spec\n- Effort: standard\n- Stops: 1, 3\n- Review language: en\n\n"
            "## Outline\n| # | Segment | Time | What the viewer sees | Key visual |\n|---|---|---|---|---|\n| 1 | Moon | 0–4 s | Look up | Sea |\n")
    br.write_text(body, encoding="utf-8")
    old = "## Gate 1\n- Verbatim: Earlier idea\n- Decided: Keep A\n"
    review.write_text(old, encoding="utf-8")
    frame = out / "moon.svg"
    frame.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="36"/>', encoding="utf-8")
    card = {"decisions": [{"id": "opening", "question": "How to open?", "options": [
        {"id": "A", "label": "Moon", "frame": "out/review/moon.svg"}, {"id": "B", "label": "Pier"}], "recommend": "A"}]}
    write(out / "cards.json", card)
    gate = {"plan_review": True, "summary": "A tide", "include": "out/review/cards.json",
            "references": ["Borrow the pacing"], "cost_note": "No new assets"}
    write(out / "gate-3.json", {"summary": "The film", "decisions": []})

    def verify(state, waiting, *, render=1, reason=None):
        results = []
        for opts in [[], ["--light"]]:
            s = vh("status", p, *opts)
            assert s["waiting_on"] == s["next_step"]["who"] == s["now"]["who"] == waiting, (state, s["now"], s["next_step"], s["next"])
            assert s["review"]["plan"]["state"] == state, (state, s["review"], s["stations"])
            if reason:
                assert s["review"]["plan"]["reason"] == reason, s["review"]["plan"]
            if state == "revise":
                assert "Handled:" in s["next_step"]["do"], s["next_step"]
            results.append(s["review"]["plan"])
        assert results[0] == results[1]
        for mode in ("render", "check"):
            run(sys.executable, ROOT / "tools/gatecheck.py", p, "--for", mode, rc=render)
        return results[0]["version"]

    def reply(rid, version, action, choices=None, *, defaulted=None):
        path = notes / f"{rid}-20261213-1100{len(list(notes.glob('*.json'))):02d}.json"
        write(path, {"round": rid, "submitted_at": "2026-12-13T11:00:00", "plan": {"action": action, "version": version},
                     "items": [{"status": "change", "text": "Start at the pier", "target": "seg:1"}] if action == "revise" else [],
                     "decisions": choices or {}, "defaulted": defaulted or []})
        return path.name

    vh("gate", p, "2", "--init", "--plan", rc=2)
    vh("gate", p, "1", "--init", "--plan")
    assert json.loads((out / "gate-1.json").read_text(encoding="utf-8"))["plan_review"] is True
    verify("draft", "agent")
    write(out / "gate-1.json", gate)
    verify("draft", "agent")
    page = vh("gate", p, "1", "--page")
    assert "Studio" in page["message"] and "take every recommendation" not in page["message"]
    first = verify("waiting", "person")
    assert len(first) == 64
    write(out / "gate-2.json", {"summary": "Storyboard", "decisions": []})
    vh("gate", p, "2", "--page", rc=2)
    run("bash", ROOT / "bin/vh", "review", p, "3", rc=2)
    vh("gate", p, "3", "--page", rc=2)
    assert (out / ".current").read_text().strip() == "1"
    # A missing receipt must not let an old decision override an included plan marker.
    receipt = out / ".plan.json"
    saved = receipt.read_bytes()
    receipt.unlink()
    write(out / "cards.json", dict(card, plan_review=True))
    write(out / "gate-1.json", {k: v for k, v in gate.items() if k != "plan_review"})
    verify("draft", "agent")
    receipt.write_bytes(saved)
    write(out / "gate-1.json", gate)
    write(out / "cards.json", card)
    note = reply("1", first, "revise")
    old += f"## Review desk feedback · Gate 1 · now\n- Page: out/review/feedback/{note}\n- Verbatim: Replace the opening\n"
    review.write_text(old, encoding="utf-8")
    verify("revise", "agent")
    write(notes / ".consumed", {"files": [note]})
    review.write_text(old + "- Decided: Revised, needs approval.\n", encoding="utf-8")
    verify("revise", "agent")
    old += "- Handled: Revised the opening.\n"
    review.write_text(old, encoding="utf-8")
    br.write_text(body.replace("Moon", "Pier"), encoding="utf-8")
    vh("gate", p, "1b", "--init", "--plan")
    new_frame = out / "pier.svg"
    new_frame.write_bytes(frame.read_bytes())
    card = json.loads(json.dumps(card).replace("moon.svg", "pier.svg"))
    write(out / "revised.json", card)
    write(out / "gate-1b.json", dict(gate, include="out/review/revised.json", revision_note="Only the first shot"))
    vh("gate", p, "1b", "--page")
    latest = verify("waiting", "person")
    assert latest != first
    rounds = {x["id"]: x for x in vh("artifacts", "read", p)["rounds"]}
    assert rounds["1"]["plan_version"] == first and rounds["1"]["plan_outline"][0]["title"] == "Moon"
    assert rounds["1b"]["plan_version"] == latest and rounds["1b"]["plan_outline"][0]["title"] == "Pier"
    frame.unlink()
    rounds = {x["id"]: x for x in vh("artifacts", "read", p)["rounds"]}
    assert "plan_version" not in rounds["1"] and rounds["1b"]["plan_version"] == latest
    frame = new_frame
    # A stale tab, an incomplete decision, and a silently defaulted choice cannot decide this publication.
    for token, choices, auto in [(first, {"opening": "A"}, []), (latest, {}, []), (latest, {"opening": "A"}, ["opening"])]:
        name = reply("1b", token, "approve", choices, defaulted=auto)
        verify("waiting", "agent")
        (notes / name).unlink()
    frame.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="42" height="36"/>', encoding="utf-8")
    verify("stale", "agent", reason="media")
    assert "plan_version" not in vh("artifacts", "read", p)["rounds"][-1]
    vh("gate", p, "1b", "--page")
    changed = verify("waiting", "person")
    assert changed != latest
    write(out / "revised.json", dict(card, title="A new direction"))
    verify("stale", "agent", reason="page")
    # Every local file on the page is part of the decision. External URLs are never fetched.
    files = [p / name for name in ("pitch.mp4", "poster.jpg", "music.wav", "still.png", "notes.pdf", "cut.mov", "board.webm")]
    for path in files:
        path.write_bytes(b"first")
    assets = [{"path": "pitch.mp4", "poster": "poster.jpg"}, {"path": "music.wav"}, {"path": " still.png "},
              {"path": "https://example.invalid/reference.jpg"}]
    write(out / "revised.json", dict(card, title="A new direction", film="cut.mov", animatic="board.webm",
                                     assets=assets, appendix=[{"path": "notes.pdf"}]))
    vh("gate", p, "1b", "--page")
    accepted = verify("waiting", "person")
    name = reply("1b", accepted, "approve", {"opening": "B"})
    verify("stale", "agent", reason="reply")
    review.write_text(old + f"## Gate 1b\n- See out/review/feedback/{name}\n- Verbatim: B\n- Decided: B\n", encoding="utf-8")
    verify("stale", "agent", reason="reply")
    review.write_text(old + f"## Review desk feedback · Gate 1b · now\n- Page: out/review/feedback/{name}\n"
                      "- Verbatim: B\n- Decided: Approved this plan.\n", encoding="utf-8")
    verify("approved", "agent", render=0)
    import hashlib
    item = json.loads((notes / name).read_text(encoding="utf-8"))
    reply_text = f"Approve this plan\nPlan version {accepted}\n- Decision opening: B"
    item["approval_sha256"] = hashlib.sha256(json.dumps([accepted, item["decisions"], reply_text],
                                                        ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    write(notes / name, item)
    recorded = review.read_text(encoding="utf-8").replace("Verbatim: B\n", f"Verbatim:\n```text\n{reply_text}\n```\n")
    review.write_text(recorded.replace(reply_text, "Header only"), encoding="utf-8")
    verify("stale", "agent", reason="reply")
    review.write_text(recorded, encoding="utf-8")
    write(notes / name, dict(item, decisions={"opening": "A"}))
    verify("stale", "agent", reason="reply")
    write(notes / name, item)
    verify("approved", "agent", render=0)
    assert vh("status", p)["review"]["unread"][0]["file"].endswith(name)
    write(notes / ".consumed", {"files": [note, name]})
    assert not vh("status", p)["review"]["unread"]
    for path in files:
        st = path.stat()
        path.write_bytes(b"other")
        os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns))
        result = vh("status", p, "--light")["review"]["plan"]
        assert (result["state"], result.get("reason")) == ("stale", "media"), (path, result)
        path.write_bytes(b"first")
    files[1].unlink()
    verify("stale", "agent", reason="media")
    files[1].write_bytes(b"first")
    # Administrative edits never retroactively change the title/concept on the signed-off page.
    updated = (body.replace("Moon", "Pier").replace("A tide", "By the pier").replace("## Spec", "## Spec\n- Budget: $5")
               + "\n## Content\n- Concept: The choice we just made\n")
    br.write_text(updated, encoding="utf-8")
    assert verify("approved", "agent", render=0) == accepted
    vh("gate", p, "1b", "--page")
    assert verify("approved", "agent", render=0) == accepted
    snapshot = next(r for r in vh("artifacts", "read", p)["rounds"] if r["id"] == "1b")
    assert snapshot["plan_title"] == "A tide" and snapshot["plan_concept"] == "", snapshot
    for changed, reason in [(updated.replace("0–4 s", "0–5 s"), "outline"),
                            (updated.replace("## Spec", "## Spec\n- Output: portrait"), "spec")]:
        br.write_text(changed, encoding="utf-8")
        verify("stale", "agent", reason=reason)
    br.write_text(body.replace("Moon", "Pier"), encoding="utf-8")
    vh("gate", p, "3", "--page")
    verify("approved", "person", render=0)
    br.write_text(body, encoding="utf-8")
    verify("stale", "agent")
    br.write_text(body.replace("Moon", "Pier"), encoding="utf-8")
    other = notes / "3-20261213-111111.json"
    write(other, {"round": "3", "submitted_at": "2026-12-13T11:11:11", "items": []})
    before = review.read_text(encoding="utf-8")
    review.write_text(before + f"## Gate 3\n- Page: out/review/feedback/{other.name}\n- Handled: Done\n", encoding="utf-8")
    assert any(r["file"].endswith(other.name) for r in vh("status", p)["review"]["unread"])
    review.write_text(before, encoding="utf-8")
    other.unlink()
    # A new, outline-only version is not the version accepted above.
    write(out / "gate-1c.json", {"plan_review": True, "summary": "One proposal", "decisions": []})
    vh("gate", p, "1c", "--page")
    verify("waiting", "person")
    write(out / "gate-1c.json", {"plan_review": True, "summary": "Overwritten", "decisions": []})
    verify("stale", "agent")
    (out / ".plan.json").write_text("{", encoding="utf-8")
    verify("stale", "agent")
    br.write_text(body.replace("standard", "quick"), encoding="utf-8")
    vh("gate", p, "1d", "--init", "--plan", rc=2)
    run(sys.executable, ROOT / "tools/gatecheck.py", p, "--for", "render")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="ovh-plan-") as tmp:
        os.environ.update(OVH_ACTIVITY_AGENT="0", OVH_LOCAL_MD=str(Path(tmp) / "LOCAL.md"), OVH_PACKS_DIR=str(Path(tmp) / "packs"))
        check(Path(tmp).resolve())
