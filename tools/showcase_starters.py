"""The built-in showcase wall and its editable shot plans. Never import an old project's state."""
import json
from pathlib import Path

import pack_roots

ROOT = Path(__file__).resolve().parent.parent


def samples():
    catalog = json.loads((ROOT / "tools/showcase_starters.json").read_text(encoding="utf-8"))
    if catalog["version"] != 1:
        raise ValueError("unsupported showcase catalog version")
    return catalog["samples"]


def find(name):
    return next((s for s in samples() if s["id"] == name), None)


def summary(sample):
    row = {k: sample[k] for k in ("id", "type", "title", "style", "width", "height", "fps", "source", "poster")}
    video = sample["source"] + "/media/final.mp4"
    local = pack_roots.relative_file(ROOT, video)
    return dict(row, duration=sample["shots"][-1]["end"], shot_count=len(sample["shots"]),
                video=video if local and local.stat().st_size else None)


def print_list(as_json):
    rows = [summary(s) for s in samples()]
    if as_json:
        print(json.dumps({"version": 1, "tool": "new", "samples": rows}, ensure_ascii=False, indent=1))
        return
    for row in rows:
        print(f"  {row['id']:<10} {row['width']}x{row['height']} · {row['duration']:g}s · "
              f"{row['shot_count']} shots · {row['title']['zh']} / {row['title']['en']}")
    print("Start with an editable shot plan: bin/vh new --sample <id> <slug> [--no-install]")


def seed(project, sample, lang):
    """Keep a single shot table. Only the editorial prompts and reference timings carry over."""
    source = sample["source"]
    if lang == "en":
        note = (f"Shot plan adapted from {source}. Replace the suggested reads and adjust the timing "
                "to your subject and audio before drawing the scenes.")
        pointer = f"> The editable shot plan is in `shots.json`. {note}"
    else:
        note = f"分镜节奏参考 {source}。画场景前，按新片的主题和声音改写每镜要读懂的内容，调整起止时间。"
        pointer = f"> 在 `shots.json` 里改分镜。{note}"

    rows = []
    start = 0
    for shot in sample["shots"]:
        label, read = shot[lang]
        rows.append({"id": shot["id"], "start": start, "end": shot["end"], "label": label, "reads": [read]})
        start = shot["end"]
    with (project / "shots.json").open("x", encoding="utf-8") as f:
        json.dump({"note": note, "shots": rows}, f, ensure_ascii=False, indent=2)
        f.write("\n")

    board = project / "STORYBOARD.md"
    before, heading, rest = board.read_text(encoding="utf-8").partition("\n## Shots\n")
    _, checks, after = rest.partition("\n## 对照检查\n")
    if not heading or not checks:
        raise ValueError("cannot locate the shot section of STORYBOARD.md")
    board.write_text(before + heading + "\n" + pointer + "\n" + checks + after, encoding="utf-8")
