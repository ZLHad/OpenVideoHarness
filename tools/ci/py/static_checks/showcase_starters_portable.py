"""Exercise the showcase catalog and fresh projects offline through the portable CLI."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[4]
SAMPLES = {
    "short": ("short", None, 24.8),
    "math": ("math", "dark-math", 25),
    "handdrawn": ("handdrawn", "watercolor-pastoral", 12),
    "launch": ("promo", "product-keynote", 20),
}


def run(env, *args, rc=0):
    result = subprocess.run([sys.executable, str(ROOT / "tools/cli.py"), *map(str, args), "--json"],
                            cwd=ROOT, env=env, stdin=subprocess.DEVNULL, capture_output=True, encoding="utf-8", timeout=45)
    assert result.returncode == rc, f"{args}: exit {result.returncode}, wanted {rc}\n{result.stdout}\n{result.stderr}"
    return json.loads(result.stdout)


def check_starter(env, sample, ids, *, override=False):
    sid = sample["id"]
    kind, style, duration = SAMPLES[sid]
    assert (sample["type"], sample["style"], sample["duration"]) == (kind, style, duration), sample
    assert all(sample["title"][lang].strip() for lang in ("zh", "en")), sample
    for key in ("source", "poster", "video"):
        if key == "video" and sample[key] is None:
            continue
        path = Path(sample[key])
        assert not path.is_absolute() and ".." not in path.parts and (ROOT / path).exists(), path

    opts = ["--lang", "en", "--style", "blueprint", "--engine", "page", "--aspect", "9:16", "--effort", "studio"] if override else []
    result = run(env, "new", "--sample", sid, sid + ("-en" if override else ""), "--no-install", *opts)
    project = Path(result["project"])
    assert project.parent == Path(env["OVH_PROJECTS"]) and result["sample"] == sid and result["type"] == kind, result
    identity = json.loads((project / ".ovh/project.json").read_text(encoding="utf-8"))
    assert result["id"] and result["id"] not in ids and result["id"] == identity["id"], identity
    ids.add(result["id"])
    assert (project / "REVIEW.md").read_bytes() == (ROOT / "templates/REVIEW.md").read_bytes()
    for name in ("audio", "assets", "out", "media", "node_modules"):
        assert not any(p.is_file() for p in (project / name).rglob("*")), (sid, name)
    brief = (project / "BRIEF.md").read_text(encoding="utf-8")
    assert "\n- Budget: default " in brief and f"\n- Effort: {result['effort']} " in brief
    if override:
        assert (result["lang"], result["engine"], result["frame"], result["effort"]) == ("en", "page", "1080x1920", "studio"), result
        assert (project / "film.html").is_file() and "\n- Review language: en " in brief
        style = "blueprint"
    else:
        assert result["lang"] == "zh" and result["effort"] == "standard", result
        assert result["frame"] == f"{sample['width']}x{sample['height']}", result
    assert f"\n- Output: {result['frame']}, {sample['fps']} fps," in brief
    assert {p.parent.name for p in project.glob("style-refs/*/STYLE.md")} == ({style} if style else set())

    table = json.loads((project / "shots.json").read_text(encoding="utf-8"))
    board = (project / "STORYBOARD.md").read_text(encoding="utf-8")
    assert "shots.json" in board and "### A 的 reads" not in board and "## 对照检查" in board
    assert sample["source"] in table["note"]
    assert bool(re.search(r"[\u4e00-\u9fff]", table["note"])) == (not override), table["note"]
    shots = table["shots"]
    assert len(shots) == len({s["id"] for s in shots}) == sample["shot_count"] > 0, shots
    end = 0
    for shot in shots:
        assert shot["start"] == end < shot["end"] and shot["id"] and shot["label"].strip(), shot
        reads = shot["reads"]
        assert isinstance(reads, list) and reads and all(isinstance(r, str) and r.strip() for r in reads), shot
        if override:
            assert not re.search(r"[\u4e00-\u9fff]", shot["label"] + "".join(reads)), shot
        end = shot["end"]
    assert end == duration, shots
    if sid == "short":
        # The Studio reader and resolved timeline must agree, even at a sub-frame cut.
        desk = run(env, "artifacts", "read", project)["shots"]["items"]
        timeline = run(env, "timeline", project, "--resolved")
        assert timeline["shots_from"] == "shots.json" and timeline["frames"] == 744, timeline
        for rows in (desk, timeline["shots"]):
            assert [{k: r[k] for k in shots[0]} for r in rows] == shots, rows
        rows = timeline["shots"]
        assert all(a["end_frame"] == b["start_frame"] for a, b in zip(rows, rows[1:])), rows
    return project


def main():
    with tempfile.TemporaryDirectory(prefix="ovh-showcase-") as td:
        tmp = Path(td).resolve()
        projects = tmp / "new films 空格"
        env = dict(os.environ, PYTHONUTF8="1", OVH_ACTIVITY_AGENT="0", OVH_PACKS_DIR=str(tmp / "packs"),
                   OVH_PROJECTS=str(projects), OVH_LOCAL_MD=str(tmp / "LOCAL.md"))
        catalog = run(env, "new", "--samples")
        assert catalog["version"] == 1 and catalog["tool"] == "new" and not projects.exists()
        samples = catalog["samples"]
        assert [s["id"] for s in samples] == list(SAMPLES), samples
        ids = set()
        for sample in samples:
            check_starter(env, sample, ids)
        prior = check_starter(env, samples[-1], ids, override=True)
        before = set(projects.rglob("*"))
        for args in (("--samples", "extra"), ("--sample", "../short", "bad"), ("--sample", "short"),
                     ("--sample", "short", "sub/film"), ("--sample", "short", "bad", "--from", prior)):
            error = run(env, "new", *args, "--no-install", rc=2)["error"]
            assert error["code"] == "usage" and set(projects.rglob("*")) == before, error
    print("showcase catalog, clean starters, shot timings, explicit options and invalid input pass")


if __name__ == "__main__":
    main()
