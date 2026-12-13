"""New and resumed product films start from constraints, with examples available later."""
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

later = know.show(doc + "#常见做法")[1]["text"]
assert all(word in later for word in ("Apple", "Linear", "logo 定版")), later
print("new and status: product films defer examples, keep page routing, series style and the user's chosen direction")
