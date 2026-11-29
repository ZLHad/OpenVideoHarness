import json, sys
d = sys.argv[1]   # two lines that meet at 1.0 s; the new take puts 0.8 s between them
L = lambda i, a, b, t: {"id": i, "text": t, "start": a, "end": b}
json.dump({"segments": [L("a", 0, 1, "风"), L("b", 1, 2, "纸")]}, open(f"{d}/old2.json", "w"))
json.dump({"segments": [L("a", 0, 1, "风"), L("b", 1.8, 2.8, "纸")]}, open(f"{d}/new2.json", "w"))
json.dump([{"t": 0.9}, {"t": 1.1}, {"t": 1.6}], open(f"{d}/ev2.json", "w"))
