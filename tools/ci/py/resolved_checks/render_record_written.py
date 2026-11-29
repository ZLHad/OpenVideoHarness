import hashlib, json, sys
p = sys.argv[1]; sha = hashlib.sha256(open(f"{p}/edit.json", "rb").read()).hexdigest()
shots = [{"id": "S01", "start": 0, "end": 1.0333, "kind": "color"}, {"id": "S01.A", "start": 0, "end": 0.4, "kind": "shot"}, {"id": "S01.B", "start": 0.4, "end": 1.5, "kind": "shot"},
         {"id": "S02", "start": 1.0333, "end": 2.5333, "kind": "color"}]
json.dump({"fps": 30, "frames": 91, "edit": {"path": "edit.json", "sha256": sha}, "shots": shots}, open(f"{p}/out/final.mp4.render.json", "w"))
