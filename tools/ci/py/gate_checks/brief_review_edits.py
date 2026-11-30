import re, sys
from pathlib import Path
p = Path(sys.argv[1])
def sub(name, old, new):
    f = p / name; s = f.read_text(encoding="utf-8")
    if old not in s: sys.exit(f"{name} has no {old!r}")
    f.write_text(s.replace(old, new, 1), encoding="utf-8")
def line(key, value):
    f = p / "BRIEF.md"; s = f.read_text(encoding="utf-8"); f.write_text(re.sub(rf"(?m)^- {key}: .*$", f"- {key}: {value}", s, count=1), encoding="utf-8")
for w in sys.argv[2:]:
    if w.startswith("len="): sub("BRIEF.md", "exactly {N}s ({frames} frames)", f"exactly {w[4:]}s ({int(w[4:]) * 30} frames)")
    elif w == "g1":
        sub("REVIEW.md", '- 原话："……"', '- 原话："选 A"'); sub("REVIEW.md", "- 定了：{…}　改了：{…}", "- 定了：立意卡 A　改了：无")
    elif w == "g2": sub("REVIEW.md", "## 关卡 ② 分镜\n", '## 关卡 ② 分镜\n- 原话："通过"\n- 定了：照分镜做\n')
    elif w == "g2-decided-only": sub("REVIEW.md", "## 关卡 ② 分镜\n", "## 关卡 ② 分镜\n- 定了：照分镜做\n")
    elif w == "g2-words": sub("REVIEW.md", "## 关卡 ② 分镜\n- 定了：照分镜做\n", '## 关卡 ② 分镜\n- 原话："可以，照这个做"\n- 定了：照分镜做\n')
    elif w == "waive1": sub("REVIEW.md", "## 关卡 ① 立意和大纲\n", "## 关卡 ① 立意和大纲\n- 用户授权跳过（2026-11-10）。原话：“立意你定”\n")
    elif w == "waive1-scope": sub("REVIEW.md", "## 关卡 ① 立意和大纲\n", "## 关卡 ① 立意和大纲\n- 用户授权跳过（2026-11-10）。原话：“立意你定”\n- 范围：只跳过关卡 ①\n")
    elif w == "g3": sub("REVIEW.md", "## 关卡 ③ 初版\n", '## 关卡 ③ 初版\n- 原话："可以发"\n- 定了：放行\n')
    elif w == "waive2": sub("REVIEW.md", "## 关卡 ② 分镜\n", "## 关卡 ② 分镜\n- 用户授权跳过（2026-11-10）。原话：“分镜不用给我看，直接做初版”\n- 范围：跳过关卡 ②\n")
    elif w == "nostops": f = p / "BRIEF.md"; f.write_text(re.sub(r"(?m)^- Stops:.*\n", "", f.read_text(encoding="utf-8"), count=1), encoding="utf-8")
    elif "=" in w: line(*w.split("=", 1))
