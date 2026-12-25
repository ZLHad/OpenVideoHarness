"""What the person's own films give the next one: bin/vh know --lessons and --kind lesson, the copy bin/vh strategy add keeps,
the line bin/vh status prints, and a type started from a film (bin/vh pack init --from), registered and used by bin/vh new."""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
bash = sys.argv[1]

BRIEF = """# BRIEF: {title}

## Spec
- Output: 1080x1920, 24 fps, 40 s
- Resolution: 4K
- Watch on: phone
- Pace: relaxed
- Engine: page (ENGINE_README.md), three.js

## Content
- Concept: {concept}

## Outline
| # | 时间 | 标签 | 内容 |
|---|---|---|---|
| 1 | 0–10 s | 夜路 | 只属于这支的内容甲 |
| 2 | 10–40 s | 灯亮了 | 只属于这支的内容乙 |

## Style
- Palette: 墨蓝和一点暖黄
- Refs: {{没填的一行}}

## Acceptance
- [ ] 静音看得懂是谁在找谁

## TYPE
- Type doc: video-types/13-creative-short.md
"""
LESSONS = """# LESSONS

## 好用的做法（M+）
- **灯笼的光用暖色补光**：场景：夜里的 three.js 街道，效果：人脸不死黑
- {填一条}

## 踩过的坑（M−）
- 雾太浓，灯笼看不见
  解决：雾只放在远处

## 可用命令
- bin/vh render .
"""


def kinds_of(text):
    sys.path.insert(0, str(ROOT / "tools"))
    import lessons
    return [x["kind"] for x in lessons.items(text)]


def main(tmp):
    for kind, heads in {"works": ("Things that work", "好用的做法", "M+ what worked after two failures", "M+ 没用配方也成立的做法", "M+ 好用的做法（别用在竖屏）", "特别用心、好用的做法", "VLM-critic 好用的做法", "What worked: LLM-written captions"),
                        "pitfall": ("What didn't work", "What won't work", "What can't work", "不好用的做法", "不太好用的", "不是很有效的", "踩过的坑", "M− 好用但太慢"),
                        "note": ("其他",)}.items():
        for h in heads:
            assert kinds_of(f"## {h}\n- a\n") == [kind], (h, kinds_of(f"## {h}\n- a\n"))
    films = tmp / "films 夜"
    env = {**os.environ, "OVH_PROJECTS": str(films), "OVH_STRATEGY": str(tmp / "ledger"), "OVH_PACKS_DIR": str(tmp / "packs"), "OVH_ACTIVITY": "0"}

    def vh(*args, rc=0):
        r = subprocess.run([bash, str(ROOT / "bin/vh"), *map(str, args)], env=env, capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL)
        assert r.returncode == rc, f"bin/vh {args}: exit {r.returncode}, wanted {rc}: {r.stdout[-300:]} {r.stderr[-300:]}"
        return r.stdout

    def film(name, title, concept, lessons=None):
        d = films / name
        d.mkdir(parents=True)
        (d / "BRIEF.md").write_text(BRIEF.format(title=title, concept=concept), encoding="utf-8")
        if lessons is not None:
            (d / "LESSONS.md").write_text(lessons, encoding="utf-8")
        return d
    new = film("2026-02-01-new", "新片", "一盏灯笼在夜里的街道等人")
    # nothing yet: said so, exit 0, and status does not name the command
    assert "nothing from earlier films yet" in vh("know", "--lessons", new)
    assert json.loads(vh("know", "--lessons", new, "--json"))["lessons"] == []
    (films / "2026-02-01-new" / "LESSONS.md").write_text((ROOT / "templates" / "LESSONS.md").read_text(encoding="utf-8"), encoding="utf-8")
    assert "nothing from earlier films yet" in vh("know", "--lessons", new), "the template or the film's own lessons count"
    old = film("2026-01-01-old", "旧片", "灯笼", LESSONS)
    got = json.loads(vh("know", "--lessons", new, "--json"))
    kinds = {x["title"]: x["kind"] for x in got["lessons"]}
    assert (got["films"], got["items"]) == (1, 2) and kinds == {"灯笼的光用暖色补光": "works", "雾太浓，灯笼看不见 解决：雾只放在远处": "pitfall"}, got
    assert all(x["film"] == "旧片" and "engine" in x["why"] and "type" in x["why"] for x in got["lessons"]), got
    assert "《旧片》" in vh("know", "--lessons", new)
    hits = json.loads(vh("know", "灯笼", "--kind", "lesson", "--json"))["hits"]
    assert len(hits) == 2 and {h["kind"] for h in hits} == {"lesson"}, hits
    assert "lesson" not in {h["kind"] for h in json.loads(vh("know", "翻页", "--json"))["hits"]}, "a lesson on something else is an answer"
    vh("know", "灯笼", "--lessons", new, rc=2)
    vh("know", "--lessons", tmp / "nowhere", rc=2)
    # strategy add keeps a copy, which still answers once the film's folder is gone, and is not counted twice before
    r = json.loads(vh("strategy", "add", old, "--json"))
    kept = tmp / "ledger" / "lessons" / "2026-01-01-old.md"
    assert r["lessons"] == 2 and kept.is_file(), r
    assert json.loads(vh("know", "--lessons", new, "--json"))["items"] == 2, "the film and its copy are both counted"
    # another film of the same folder name keeps its own copy; a film with nothing for the ledger still keeps its lessons
    twin = tmp / "elsewhere" / "2026-01-01-old"
    twin.mkdir(parents=True)
    (twin / "BRIEF.md").write_text("# BRIEF: 同名\n", encoding="utf-8")
    (twin / "LESSONS.md").write_text("# LESSONS\n\n- 只属于同名那支的一条\n", encoding="utf-8")
    vh("strategy", "add", twin, rc=1)   # neither has an id yet: told apart by the title
    assert sorted(f.name for f in kept.parent.glob("*.md")) == ["2026-01-01-old-2.md", "2026-01-01-old.md"], list(kept.parent.iterdir())
    (twin / ".ovh").mkdir()
    (old / ".ovh").mkdir(exist_ok=True)
    for d, rid in ((old, "aaaaaaaa-1"), (twin, "bbbbbbbb-2")):
        (d / ".ovh/project.json").write_text(json.dumps({"version": 1, "id": rid, "created": "2026-01-01T00:00:00"}), encoding="utf-8")
    assert json.loads(vh("know", "--lessons", new, "--json"))["items"] == 3, "a film that got an id since its copy was made is counted twice"
    vh("strategy", "add", old, "--json")
    vh("strategy", "add", twin, rc=1)
    assert len(list(kept.parent.glob("*.md"))) == 2, list(kept.parent.iterdir())
    renamed = twin.rename(twin.with_name("2026-01-02-renamed"))
    vh("strategy", "add", renamed, rc=1)   # its own copy again, not one more
    twin = renamed
    assert len(list(kept.parent.glob("*.md"))) == 2, list(kept.parent.iterdir())
    assert json.loads(vh("know", "--lessons", new, "--json"))["items"] == 3, "the two films' copies are not told apart"
    # a film begun as a copy of another's folder has that one's id: it keeps a copy of its own, and the first one's stays
    begun = tmp / "elsewhere" / "2026-03-01-begun-from-old"
    shutil.copytree(old, begun)
    (begun / "BRIEF.md").write_text("# BRIEF: 从旧片抄来的新片\n", encoding="utf-8")
    (begun / "LESSONS.md").write_text("# LESSONS\n\n- 只属于抄来那支的一条\n", encoding="utf-8")
    was = kept.read_bytes()
    vh("strategy", "add", begun, rc=1)
    assert kept.read_bytes() == was and "只属于抄来那支的一条" in (kept.parent / "2026-03-01-begun-from-old.md").read_text(encoding="utf-8"), list(kept.parent.iterdir())
    (kept.parent / "2026-03-01-begun-from-old.md").unlink()
    shutil.rmtree(begun)
    shutil.rmtree(twin)
    (kept.parent / "2026-01-01-old-2.md").unlink()
    # a type from the film: its settings, its skeleton without its content, what it taught; a valid pack bin/vh new starts from
    pack = tmp / "my types"
    before = {p: p.read_bytes() for p in old.rglob("*") if p.is_file()}
    vh("pack", "init", pack, "--id", "@me/night-story", "--kind", "types", "--name", "夜晚小故事", "--from", old)
    assert before == {p: p.read_bytes() for p in old.rglob("*") if p.is_file()}, "the film was changed"
    kind = json.loads((pack / "types/night-story/type.json").read_text(encoding="utf-8"))
    want = {"default_engine": "page", "default_aspect": "9:16", "frame_size": "1080x1920", "fps": 24, "default_watch": "phone",
            "default_pace": "relaxed", "default_resolution": "4k", "label": "夜晚小故事"}
    assert {k: kind.get(k) for k in want} == want, kind
    doc = (pack / "types/night-story/TYPE.md").read_text(encoding="utf-8")
    for word in ("| 1 | 夜路 | 约 25% |", "| 2 | 灯亮了 | 约 75% |", "灯笼的光用暖色补光", "雾太浓", "墨蓝和一点暖黄", "静音看得懂", "video-types/13-creative-short.md"):
        assert word in doc, f"TYPE.md lacks {word!r}:\n{doc}"
    for word in ("只属于这支的内容", "没填的一行", "bin/vh render"):
        assert word not in doc, f"TYPE.md has {word!r}"
    assert "--three" in doc and "雾只放在远处" in doc.split("## 禁止")[1], "a 3D film's type does not say how to start one, or a pitfall is not under 禁止"
    vh("pack", "check", pack)
    vh("pack", "add", pack, "--link")
    vh("new", "night-story", "again")
    made = next(films.glob("*-again"))
    assert "1080x1920, 24 fps" in (made / "BRIEF.md").read_text(encoding="utf-8"), "the type's frame and rate are not in the new BRIEF"
    vh("pack", "init", tmp / "x", "--id", "@me/x", "--kind", "types,taste", "--from", old, rc=2)
    vh("pack", "init", tmp / "x", "--id", "@me/x", "--kind", "types", "--from", tmp / "nowhere", rc=2)
    assert not (tmp / "x").exists()
    shutil.rmtree(old)
    got = json.loads(vh("know", "--lessons", new, "--json"))
    assert got["items"] == 2 and got["lessons"][0]["film"] == "旧片" and got["lessons"][0]["file"] == kept.as_posix(), got


with tempfile.TemporaryDirectory(prefix="ovh-own-films-") as d:
    main(Path(d).resolve())
print("know --lessons and --kind lesson: earlier films' lessons by engine, type and words, not this film's or the template's; strategy add keeps a copy "
      "that outlives the folder; pack init --from makes a type of a film (settings, skeleton without its content, lessons), the film untouched")
