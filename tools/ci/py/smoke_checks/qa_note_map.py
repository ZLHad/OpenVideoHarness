import json, sys
d = sys.argv[1]; n = lambda t, e: {"t": t, "end": e, "midi": 62, "vel": 0.8, "part": "guqin#0"}
base = {"bpm": 60, "offset": 0, "beats": [], "downbeats": [], "sections": [{"name": "a", "start": 0, "end": 10, "bars": 3}], "hits": [],
        "duration": 10, "bars": [[1, 0, 4], [2, 4, 4], [3, 8, 4]], "bars_note": "[bar, start, beats]"}
notes = [n(1.0, 3.0), n(5.0, 5.9), n(6.0, 6.2), n(6.3, 6.5), n(6.6, 6.9), n(7.2, 9.5)]
json.dump({**base, "notes": notes, "unmapped": []}, open(d + "/score.json", "w"))
json.dump({**base, "notes": notes, "unmapped": ["pad#0"]}, open(d + "/partial.json", "w"))
json.dump({**base, "bpm": 480, "bars": [[k + 1, k * 0.5, 4] for k in range(20)], "unmapped": [],
           "notes": [n(k * 0.5 + o, k * 0.5 + o + 0.1) for k in range(20) for o in (0, 0.125)]}, open(d + "/rhythm.json", "w"))
