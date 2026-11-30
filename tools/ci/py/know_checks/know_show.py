import json, sys
c, q = (json.loads(x) for x in sys.argv[1:3])
sys.exit(0 if c["version"] == 1 and c["file"] == "playbook/03-motion-design.md" and c["section"].startswith("4.") and c["level"] == 2 and c["text"].startswith("## 4.")
         and c["chars"] == len(c["text"]) and [x for x in q["sections"] if x["section"] == "审阅页"][0]["level"] == 3 else 1)
