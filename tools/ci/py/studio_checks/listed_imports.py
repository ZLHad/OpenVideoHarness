import importlib, re, sys
sys.path.insert(0, "tools")
s = open("docs/project-format.md", encoding="utf-8").read()
sec = s[s.index("## 过渡期"):]
end = sec.find("\n## ", 1)
sec = sec if end < 0 else sec[:end]   # the section alone, up to the next heading of its level
lines = [x for x in sec.splitlines() if x.startswith("| `")]   # the table's rows as written
rows = re.findall(r"^\| `([a-z_.]+)` \| (.+?) \| [^|]+ \|$", sec, re.M)   # and as read: a row this misreads is a row short
gone = [f"{m}.{n}" for m, names in rows for n in re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", names) if not hasattr(importlib.import_module(m), n)]
ok = bool(rows) and len(rows) == len(lines) and not gone
print(f"{len(rows)} modules, {sum(len(re.findall('`', x)) // 2 for _, x in rows)} names" if ok else f"rows read {len(rows)} of {len(lines)}; gone: {gone}")
sys.exit(0 if ok else 1)
