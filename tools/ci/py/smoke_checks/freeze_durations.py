import sys; sys.path.insert(0, "tools"); import checkrec as C
f = C.detect_findings("\n".join("lavfi.freezedetect.freeze_%s: %s" % x for x in [("start", 1), ("duration", 4), ("end", 5), ("start", 10), ("duration", 3.5), ("end", 13.5)]))
print([x["evidence"]["duration"] for x in f])
