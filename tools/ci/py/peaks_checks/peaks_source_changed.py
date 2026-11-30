import json, sys
t = sys.argv[1]
sys.exit(0 if json.load(open(f"{t}/o1"))["error"]["code"] == "not_found" and json.load(open(f"{t}/o2"))["error"]["code"] == "no_project" else 1)
