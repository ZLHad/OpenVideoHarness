import json, sys
import numpy as np
from onsets import onsets
A, O = sys.argv[1], sys.argv[2]; bad = []
tl = json.load(open(f"{A}/timeline.zh.json", encoding="utf-8")); P = tl["pace"]; S = {s["id"]: s for s in tl["segments"]}
if open(f"{A}/voiceover.zh.raw.wav", "rb").read() != open(f"{O}/voiceover.zh.wav", "rb").read() or \
   open(f"{A}/timeline.zh.raw.json", "rb").read() != open(f"{O}/timeline.zh.json", "rb").read(): bad.append("the .raw files are not the original")
if open(f"{A}/voiceover.wav", "rb").read() != open(f"{A}/voiceover.zh.wav", "rb").read(): bad.append("voiceover.wav is not the paced copy")
ons, quiet, on = onsets(f"{A}/voiceover.zh.wav")
words = [w for s in tl["segments"] for w in s.get("words", [])]
if len(ons) != 42 or len(words) != 42: bad.append(f"{len(ons)} syllables in the paced take, {len(words)} words (42 each)")
else:
    err = np.abs(ons - [w["start"] for w in words])
    if err.max() > 0.035: bad.append(f"a mapped word {err.max():.3f} s from its syllable ({words[int(err.argmax())]['w']})")
L = {l["id"]: l for l in P["lines"]}
paced = [l for l in P["lines"] if l.get("note") not in ("short", "no words")]
sd = lambda k: float(np.std([l[k] for l in paced]))
if not sd("after") < 0.8 * sd("pace"): bad.append(f"spread of paces {sd('pace'):.2f} → {sd('after'):.2f}")
if not all(0.92 - 1e-9 <= l["tempo"] <= 1.18 + 1e-9 for l in P["lines"] if "tempo" in l) or L["b2"]["tempo"] != 1.0 or L["a1"]["tempo"] <= 1 \
   or L["a2"]["tempo"] >= 1 or L["b3x"].get("note") != "no words":
    bad.append(f"tempos {[(l['id'], l.get('tempo'), l.get('note')) for l in P['lines']]}")
def longest_quiet(s):
    q = on[int(s["start"] / 0.01): int(s["end"] / 0.01)]; best = cur = 0
    for v in q:
        cur = 0 if v else cur + 1; best = max(best, cur)
    return best * 0.01
if longest_quiet(S["b1"]) > 0.3 or longest_quiet(S["b3"]) < 0.5: bad.append(f"inner pauses: b1 {longest_quiet(S['b1']):.2f} (cap 0.26), b3 {longest_quiet(S['b3']):.2f} (asked for)")
gap = lambda i, j: S[j]["start"] - S[i]["end"]
if not (0.1 <= gap("a1", "a2") <= 0.2 and 1.1 <= gap("a2", "b1") <= 1.25 and 0.35 <= gap("b1", "b2") <= 0.45 and 0.45 <= gap("b3", "b4") <= 0.56):
    bad.append(f"gaps a1-a2 {gap('a1', 'a2'):.2f} (0.12), a2-b1 {gap('a2', 'b1'):.2f} (1.2), b1-b2 {gap('b1', 'b2'):.2f} (the take's 0.4),"
               f" b3-b4 {gap('b3', 'b4'):.2f} (the 0.5 a \"……\" line stands for)")
if not S["b3"]["end"] - 0.005 <= S["b3x"]["start"] <= S["b3x"]["end"] <= S["b4"]["start"] + 0.005: bad.append(f"the \"……\" line is not between b3 and b4: {S['b3x']}")
caps = json.load(open(f"{A}/captions.json", encoding="utf-8"))
if [c["start"] for c in caps] != [s["start"] for s in tl["segments"]]: bad.append("captions.json is not from the paced timeline")
print("\n".join(bad)); sys.exit(1 if bad else 0)
