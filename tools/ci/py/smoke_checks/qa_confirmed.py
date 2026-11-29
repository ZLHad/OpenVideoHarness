import json, sys
d = json.load(open(sys.argv[1])); d["items"].append({"tool": "qa.silence", "at": "7-7.1", "key": "env:V", "why": "a stop", "evidence": "STORYBOARD.md"}); json.dump(d, open(sys.argv[1], "w"))
