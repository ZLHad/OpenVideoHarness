import sys; sys.path.insert(0, "tools"); import packcheck as P
cases = {"example.com/path": 23, "看这里：example.com，很好": 37, "x.com": 23, "packcheck.py": 23, "www.github.com/a/b": 23,
         "b23.tv/BV1x": 23, "example.co.uk": 23, "bit.ly/abc?x=1": 23, "example.com?x=1": 27, "example.com:8080/x": 23,
         "两个 https://a.io 和 b.io": 55, "https://example.com，后面": 29, "https://ex.com/a_(b).": 24, "ex.com/a.": 24,
         "foo_bar.com": 11, "Node.js": 7, "tools/x.py": 10, "-x.com": 6, "a@example.com": 13, "$example.com": 12, "ex.comm": 7,
         "https://localhost:3000/x": 24, "v1.2.3": 6, "a" * 63 + ".com": 23, "x" * 70 + ".com": 74, "看" * 70 + "example.com": 151,
         "a." * 3000 + " example.com": 6024}   # a label over 63 characters (in punycode) is no link, as on X; a long dotted run
bad = [f"{k!r}: {P.x_length(k)} (want {v})" for k, v in cases.items() if P.x_length(k) != v]
print("; ".join(bad)); sys.exit(1 if bad else 0)
