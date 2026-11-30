import re, sys
m = re.search(r"drawn in a fallback: (.*) \(film\.html", sys.stdin.read()); L = m.group(1).split(" · ") if m else []
sys.exit(0 if len(L) == len(set(L)) == 8 and {"Film Serif 900", "Film Serif 900 for U+2013, U+2212"} <= set(L) else 1)
