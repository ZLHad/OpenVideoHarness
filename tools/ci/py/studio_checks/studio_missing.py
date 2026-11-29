import json, sys
a, b = json.loads(sys.argv[1]), json.load(open(sys.argv[2]))
sys.exit(0 if a["state"] == "missing" and a["studio"] is None and "bin/vh studio --install" in a["note"] and b["error"]["code"] == "missing_tool" else 1)
