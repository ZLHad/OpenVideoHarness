import json, sys
docs, dec, i = [], json.JSONDecoder(), 0
s = sys.argv[1]
while i < len(s):
    while i < len(s) and s[i].isspace():
        i += 1
    if i < len(s):
        o, i = dec.raw_decode(s, i)
        docs.append(o)
a, b, c = docs
ok = a["hits"][0]["kind"] == "recipe" and a["hits"][0]["id"] == "black-card" and not a["hits"][0]["partial"]
ok = ok and {h["kind"] for h in a["hits"]} >= {"recipe", "style", "doc", "case"}
ok = ok and [h["kind"] for h in b["hits"]] and all(h["kind"] == "style" for h in b["hits"]) and b["hits"][0]["id"] == "risograph"
ok = ok and c["hits"][0]["file"] == "playbook/07-reverse-engineer.md" and c["hits"][0]["title"].endswith("› 1. 拿到帧")
sys.exit(0 if ok else 1)
