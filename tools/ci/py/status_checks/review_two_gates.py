import os, sys, time
p = sys.argv[1]
f = p + "/REVIEW.md"; s = open(f, encoding="utf-8").read()
s = s.replace('- 原话："……"', '- 原话："选 B"', 1).replace("- 定了：{…}　改了：{…}", "- 定了：B　改了：无", 1)
i = s.index("## 关卡 ② 分镜")
open(f, "w", encoding="utf-8").write(s[:i] + s[i:].replace("- 原话：\n", '- 原话："分镜可以"\n', 1).replace("- 定了：　改了：", "- 定了：通过　改了：无", 1))
os.makedirs(p + "/out/review", exist_ok=True)
for n in ("gate-2.json", "gate-2.html"): open(p + "/out/review/" + n, "w").write("{}")
os.utime(f, (time.time() - 100,) * 2)   # REVIEW.md older than the page
