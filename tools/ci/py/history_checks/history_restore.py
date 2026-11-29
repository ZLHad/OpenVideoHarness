import json, sys
a, e = map(json.loads, sys.argv[1:])
sys.exit(0 if a["restored"] is True and a["file"] == "BRIEF.md" and a["from"] == "s3" and a["saved_first"] == "s4" and e["restored"] is False else 1)
