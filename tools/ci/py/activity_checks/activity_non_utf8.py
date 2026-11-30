import json, sys
ls = open(sys.argv[1], "rb").read().splitlines(); bad = []
for n, l in enumerate(ls[:-1], 1):   # the last: the older bin/vh's own line
    try: json.loads(l.decode("utf-8"))
    except ValueError as e: bad.append(f"line {n} is not UTF-8 JSON: {e}")
r = [json.loads(l.decode("utf-8")) for l in ls[:3]] if not bad else []
if r and (r[0]["args"][1:] != ["caf\\xe9.wav", "片子", "\\xed\\xa0\\x80", "a\\xe7\\x89"] or r[2]["outputs"] != ["out/x\\xff.wav"]): bad.append(f"written as {r[0]['args'][1:]} {r[2]['outputs']}")
print("; ".join(bad))
