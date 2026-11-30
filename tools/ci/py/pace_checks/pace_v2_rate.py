import json, re, sys
from onsets import onsets
t, dry = sys.argv[1], sys.argv[2]; bad = []
m = re.search(r"^  q2 +8 +([0-9.]+)", dry, re.M)
true = 8 / (8 * 0.16 - 0.032 - 0.032)                 # syllables over the voice, the 0.5 s pause and the gap in front of it left out
if not m or abs(float(m.group(1)) / true - 1) > 0.06: bad.append(f"q2's speech rate {m and m.group(1)}, true {true:.2f}")
if "with pauses" not in dry or "speech rate" not in dry: bad.append("the dry run does not print both rates")
tl = json.load(open(f"{t}/q/audio/timeline.zh.json", encoding="utf-8")); S = {s["id"]: s for s in tl["segments"]}
ons0, _, on0 = onsets(f"{t}/q.orig/voiceover.zh.wav"); ons1, quiet, on1 = onsets(f"{t}/q/audio/voiceover.zh.wav")
runs = lambda on: [len(r) for r in "".join("x" if v else " " for v in on).split()]   # each syllable's voiced frames
if len(ons1) != len(ons0) or max(abs(p - q) for p, q in zip(runs(on0), runs(on1))) > 1: bad.append(f"voice changed: {len(ons0)} → {len(ons1)} syllables, {runs(on0)} → {runs(on1)} frames")
else:
    if quiet[3] < 0.28: bad.append(f"q1's comma: {quiet[3]:.2f} s of quiet (floor 0.3)")
    O = {s["id"]: s for s in json.load(open(f"{t}/q.orig/timeline.zh.json", encoding="utf-8"))["segments"]}
    if abs((S["q3"]["end"] - S["q3"]["start"]) - (O["q3"]["end"] - O["q3"]["start"])) > 0.02:   # its comma has no silence: nothing to lengthen
        bad.append(f"q3, whose voice runs through its comma, changed length: {O['q3']['end'] - O['q3']['start']:.2f} → {S['q3']['end'] - S['q3']['start']:.2f} s")
    if quiet[16] < 0.48: bad.append(f"q2 → q3 after a full stop: {quiet[16]:.2f} s (floor 0.5)")
if tl["pace"]["lengthened"][0] != 1: bad.append(f"pauses lengthened: {tl['pace']['lengthened']}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
