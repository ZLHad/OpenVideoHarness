import json, sys; f = sys.argv[1]; d = json.load(open(f)); E = d["tracks"][0]["entries"]; E[1]["in"] = {"sync": -1.0}
d["sources"]["wind"] = {"sound": "assets/footage/cam/audio.wav", "role": "ambience"}
d["tracks"].append({"id": "A1", "entries": [{"id": "K01", "src": "wind", "start": 1.0, "dur": 0.3}, {"id": "K02", "src": "wind", "start": 0.0, "dur": 0.5},
                                           {"id": "K03", "src": "wind", "start": 1.5, "end": 1.7, "dur": 0.2}, {"id": "K04", "src": "wind", "start": 0.6, "dur": "1"}]})
json.dump(d, open(f, "w"))
