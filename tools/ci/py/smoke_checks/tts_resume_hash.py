import json, os, sys
sys.path.insert(0, os.path.join(os.environ["ROOT"], "tools/audio")); import tts
from pathlib import Path
vo, proj = Path("audio/vo/zh"), Path(".")
parts = [vo / "01.wav", vo / "02.wav"]
first = tts.joined_parts(parts, vo, proj, set(parts), set())          # made in this run: recorded
open(vo / "02.wav", "ab").write(b"\0\0")                             # changed after
again = tts.joined_parts(parts, vo, proj, set(), set())                # kept by --resume
print(bool(first[1]["sha256"]), again[0]["sha256"] == first[0]["sha256"], again[1]["sha256"])
