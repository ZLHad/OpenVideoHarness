import json, sys
weak, good = (json.loads(x) for x in sys.argv[1:3])
sys.exit(0 if weak["strong"] is False and weak["hits"] and not any(h["strong"] for h in weak["hits"]) and good["strong"] is True and good["hits"]
         and all(isinstance(h["strong"], bool) for h in good["hits"]) else 1)
