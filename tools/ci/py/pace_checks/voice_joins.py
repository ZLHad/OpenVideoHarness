"""Synthetic narration. Same voice id, same fundamental, stronger upper harmonic; a recording dropped into a gap;
a real cast change. Check the playback page without network, microphones or synthesis providers."""
import json
import math
from pathlib import Path
import re
import struct
import sys
import wave

project = Path(sys.argv[1])
if len(sys.argv) > 2:
    page = (project / "out/check/voice-seams.en.html").read_text(encoding="utf-8")
    rows = re.findall(r"<button data-start=.*?</button>", page)
    assert len(rows) == 4 and "../../audio/voiceover.en.wav" in page
    assert "Tone or pitch" in rows[0] and "Level" in rows[0] and "Pace" in rows[0], rows[0]
    assert "Sound between lines" in rows[1] and "Long pause" not in rows[1], rows[1]
    assert "Long pause" in rows[2] and "Tone or pitch" not in rows[2], rows[2]
    assert 'data-flag="0"' in rows[3] and "Speaker change" in rows[3] and "Tone or pitch" not in rows[3], rows[3]
    assert "&lt;img" in page and "<img" not in page
    sys.exit()

audio = project / "audio"
audio.mkdir(parents=True)
sr = 16000
samples, segments = [], []


def tone(seconds, volume, harmonic):
    for i in range(round(sr * seconds)):
        phase = math.tau * 160 * i / sr
        samples.append(round(volume * (math.sin(phase) + harmonic * math.sin(9 * phase))))


def add(sid, seconds, volume, harmonic, speaker="A"):
    start = len(samples) / sr
    tone(seconds, volume, harmonic)
    segments.append(dict(id=sid, start=start, end=len(samples) / sr, speaker=speaker, text="one two three four five six"))


add("a", 1.8, 10000, 0.02)
tone(0.3, 0, 0)
add("b", 0.9, 1800, 2.0)
tone(0.6, 10000, 0.02)  # imported recording absent from the script
add("c", 0.9, 1800, 2.0)
tone(1.6, 0, 0)
add("d", 0.9, 1800, 2.0)
tone(0.1, 0, 0)
add("e", 1.8, 10000, 0.02, "B")
segments[-1]["text"] += " <img>"
with wave.open(str(audio / "voiceover.en.wav"), "wb") as w:
    w.setparams((1, 2, sr, 0, "NONE", ""))
    w.writeframes(struct.pack(f"<{len(samples)}h", *samples))
timeline = dict(lang="en", speakers={"A": "Sky", "B": "Pine"}, segments=segments)
(audio / "timeline.en.json").write_text(json.dumps(timeline), encoding="utf-8")
