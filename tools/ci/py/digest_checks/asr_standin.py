import json, os, sys
from pathlib import Path
wav = Path(sys.argv[1]); log = Path(os.environ["FAKE_ASR_LOG"])
with log.open("a") as f:
    f.write(wav.name + "\n")
if wav.name == "002.wav" and os.environ.get("FAKE_KILL"):   # the run killed while it transcribes chunk 2
    os.kill(os.getppid(), 9)
if wav.name == "002.wav" and not log.with_suffix(".failed").exists():
    log.with_suffix(".failed").write_text("x"); print("the model ran out of memory", file=sys.stderr); sys.exit(3)
print(json.dumps({"segments": [{"start": 1.0, "end": 4.0, "text": f"chunk {wav.stem} begins."}] + [{"start": 20.0 + k, "end": 20.9 + k, "text": "Thank you."} for k in range(3)]}))
