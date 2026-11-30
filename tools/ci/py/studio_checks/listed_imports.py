import importlib, re, sys
sys.path.insert(0, "tools")
s = open("docs/project-format.md", encoding="utf-8").read()
rows = re.findall(r"^\| `([a-z_.]+)` \| (.+?) \| [^|]+ \|$", s[s.index("## 过渡期"):], re.M)
gone = [f"{m}.{n}" for m, names in rows for n in re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", names) if not hasattr(importlib.import_module(m), n)]
print(f"{len(rows)} modules, {sum(len(re.findall('`', x)) // 2 for _, x in rows)} names" if len(rows) >= 10 and not gone else f"rows {len(rows)}; gone: {gone}")
sys.exit(0 if len(rows) >= 10 and not gone else 1)
