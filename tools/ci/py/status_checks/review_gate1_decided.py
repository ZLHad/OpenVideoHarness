import sys
p = sys.argv[1]
f = p + "/REVIEW.md"; s = open(f, encoding="utf-8").read()
s = s.replace('- 原话："……"', '- 原话："选 A"', 1).replace("- 定了：{…}　改了：{…}", "- 定了：A　改了：无", 1)
open(f, "w", encoding="utf-8").write(s)
