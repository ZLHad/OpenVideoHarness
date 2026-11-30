import json, sys; L = [s for s in json.load(open(sys.argv[1]))["segments"] if s["id"] == "S02_1"]
sys.exit(0 if L and L[0]["text"] == "one small step" and L[0]["en"] == "one small step" and L[0]["zh"] == "one small step" else 1)
