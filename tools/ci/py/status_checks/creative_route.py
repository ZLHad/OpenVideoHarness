"""What a new or resumed film starts from: its type's workflow and limits, with examples available later; a creative short's own page."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, "tools")
import know

doc = "video-types/03-product-promo.md"
cli = [os.getenv("VH_BASH", "bash"), "bin/vh"]


def vh(*args, command=cli):
    return subprocess.run([*command, *args], check=True, timeout=30, capture_output=True, encoding="utf-8").stdout


with tempfile.TemporaryDirectory() as tmp:
    for effort, page in (("quick", False), ("standard", False), ("studio", False), ("quick", True), ("standard", True)):
        slug = "page-" + effort if page else effort
        flags = ["--engine", "page"] if page else ["--no-install"]
        created = vh("new", "03", slug, "--effort", effort, "--dir", tmp, *flags)
        project = next(Path(tmp).glob(f"*-{slug}"))
        step = json.loads(vh("status", str(project), "--json"))["next_step"]
        refs = [ref for ref in step["read"] if ref.startswith(doc)]
        if page:
            assert not refs and "engines/page/README.md" in step["read"], step
            continue
        sections = ["工作流", "禁止"] if effort == "quick" else ["引擎", "工作流", "禁止"]
        assert refs == [f"{doc}#{section}" for section in sections], step
        assert all(f"#{section}" in created for section in sections), created
        assert step["do"].index("your own ideas") < step["do"].index("strategy near"), step
        assert "strategy near" not in " ".join(step["commands"]), step
        first = "".join(know.show(ref)[1]["text"] for ref in refs)
        assert all(word in first for word in ("占位 UI", "许可", "旁白", "多画幅", "假数据")), first
        assert not any(word in first for word in ("Apple", "Linear", "三个功能拍", "3 个功能拍", "logo 定版", "默认速度的一半")), first

    # A continuation inherits the prior design, and a concept supplied by the user stays settled.
    origin = next(p for p in Path(tmp).glob("*-standard") if "-page-" not in p.name)
    (origin / "STYLE.md").write_text("Use the brand typeface.", encoding="utf-8")
    native = vh("new", "promo", "next", "--from", str(origin), "--no-install", "--dir", tmp,
                command=["bin/ovh"])
    assert all(word in native for word in ("#引擎", "#工作流", "#禁止")), native
    sequel = next(Path(tmp).glob("*-next"))
    assert "brand typeface" in (sequel / "STYLE.md").read_text(encoding="utf-8")
    review = sequel / "REVIEW.md"
    text = review.read_text(encoding="utf-8").replace('- 原话："……"', '- 原话："按我给的脚本做"', 1)
    review.write_text(text.replace("- 定了：{…}　改了：{…}", "- 定了：照脚本做　改了：无", 1), encoding="utf-8")
    status = json.loads(vh("status", str(sequel), "--json"))
    assert status["stations"][0]["state"] == "done", status["stations"][0]
    assert "strategy near" not in status["next_step"]["do"], status["next_step"]

    # every built-in type starts from how it is made and what it must not do; the creative short's own doc is short and read whole
    import video_types
    for kind in video_types.core_types():
        for quick in (True, False):
            for section in video_types.opening_sections(kind["doc"], quick):
                assert know.show(f"{kind['doc']}#{section}")[1], (kind["doc"], section)
    short = "video-types/13-creative-short.md"
    for command, name in ((cli, "shell"), (["bin/ovh"], "native")):
        made = vh("new", "creative", name, "--three", "--dir", tmp, command=command)
        film = next(Path(tmp).glob(f"*-{name}"))
        assert "three.js : r186" in made and (film / "three/addons/postprocessing/EffectComposer.js").is_file(), made
        assert not (film / "three/layer.js").exists() and "WebGLRenderer" in (film / "film.html").read_text(encoding="utf-8")
        step = json.loads(vh("status", str(film), "--json"))["next_step"]
        assert step["read"][:2] == [short, "engines/page/README.md"], step
    again = vh("new", "creative", "again", "--from", str(film), "--dir", tmp)
    assert "three.js : r186" in again, again   # the next one of a 3D film stays 3D
    refused = subprocess.run([*cli, "new", "short", "no", "--three", "--no-install", "--dir", tmp], capture_output=True, encoding="utf-8", timeout=30)
    assert refused.returncode == 2 and "--engine page" in refused.stderr, refused

later = know.show(doc + "#常见做法")[1]["text"]
assert all(word in later for word in ("Apple", "Linear", "logo 定版")), later
print("new and status: films start from their workflow and limits, a creative short gets its 3D page on both command paths, and examples, series style and the user's chosen direction keep their place")
