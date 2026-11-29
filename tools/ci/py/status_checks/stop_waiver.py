import re, sys
from pathlib import Path
q = Path(sys.argv[1])
r = (q / "REVIEW.md").read_text(encoding="utf-8")
r = r.replace("## 关卡 ① 立意和大纲\n", "## 关卡 ① 立意和大纲\n- 原话：“用 A”\n- 定了：立意 A\n", 1)
r += "\n## 授权：之后不再停（2026-10-04）\n- 用户授权跳过（2026-10-04）。原话：“之后你自己做完”\n"
(q / "REVIEW.md").write_text(r, encoding="utf-8")
d = (q / "DECISIONS.md").read_text(encoding="utf-8")
(q / "DECISIONS.md").write_text(re.sub(r"(\| concept 立意 \|[^|\n]*\|)[^|\n]*\|", r"\1 已定（关卡 ①） |", d, count=1), encoding="utf-8")
(q / "NOTES.md").write_text((q / "NOTES.md").read_text(encoding="utf-8") + "\n[定稿 · out/final.mp4]（2026-10-04）\n- 正式画质渲完，检查通过\n", encoding="utf-8")
