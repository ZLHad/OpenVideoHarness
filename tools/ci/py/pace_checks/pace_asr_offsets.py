import json, sys
from onsets import onsets
t = sys.argv[1]; bad = []
for v, want in (("f", 42), ("m", 42), ("s", 35)):
    ons, quiet, _ = onsets(f"{t}/{v}/audio/voiceover.zh.wav")
    if len(ons) != want: bad.append(f"{v}: {len(ons)} syllables, want {want}")
    elif v == "m" and quiet[15] > 0.1: bad.append(f"m: a2's last syllable moved behind a {quiet[15]:.2f} s pause")
L = {l["id"]: l for l in json.load(open(f"{t}/s/audio/timeline.zh.json", encoding="utf-8"))["pace"]["lines"]}
if L["b4"].get("note") != "nothing heard": bad.append(f"s: b4 {L['b4']}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
