import hashlib, json, sys
from pathlib import Path
e = Path(sys.argv[1]); sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()   # noqa: E731
ins = [{"path": "../assets/music/loop.wav", "sha256": sha(e / "assets/music/loop.wav")}, {"path": "voiceover.zh.wav", "sha256": sha(e / "audio/voiceover.zh.wav")},
       {"path": "../assets/sfx/door.wav", "sha256": None}]   # a lookup that found nothing, as bin/vh mix records one
(e / "audio/mix.wav.mix.json").write_text(json.dumps({"version": 1, "status": "complete", "inputs": ins}), encoding="utf-8")
