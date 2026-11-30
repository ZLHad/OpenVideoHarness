import re, sys; s = open(sys.argv[1], encoding="utf-8").read().replace("id: close-up", "id: ci-empty")
sys.stdout.write(re.sub(r"(## 什么时候别用\n)(.*?)(?=\n## )", r"\1\n", s, flags=re.S))
