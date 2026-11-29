import json, re, sys
fx = sys.argv[1]; p = f"{fx}/styles/fx-one/tokens.json"
t = json.load(open("styles/ink-wash/tokens.json", encoding="utf-8")); t["slug"] = "fx-one"
json.dump(t, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
md = f"{fx}/styles/fx-one/STYLE.md"; s = open(md, encoding="utf-8").read().split("\n", 1)
open(md, "w", encoding="utf-8").write(f"# {t['name']['zh']} · fx-one\n" + s[1])
