# shellcheck shell=bash

# bin/vh pace on a synthetic take (22.05 kHz): tone-burst "syllables" with known onsets, lines at 4 to 7 a second, a long
# pause inside a line and one the script asks for, gaps too short and too long, an ASR start placed 0.12 s late, one line's
# end and the next one's start put at the same instant inside the first one's last syllable (an aligner did that), and a
# "……" line. Then ASRs that are further off, a line with no audio, and the refusals. Checked against the known syllables,
# not against the tool's own numbers
pace_checks() {
  local t p v a rc
  if ! command -v uv >/dev/null || ! command -v ffmpeg >/dev/null; then skip "pace" "needs uv and ffmpeg"; return; fi
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); p="$t/p"
  python3 - "$p/audio" <<'PY'
import json, math, struct, sys, wave
from pathlib import Path
a = Path(sys.argv[1]); a.mkdir(parents=True); SR = 22050
lines = [("a1", "一二三四五六七八，", 4.0, None, 0.05), ("a2", "九十百千万亿兆京。", 7.0, None, 1.6),    # id, text, per second,
         ("b1", "甲乙丙丁戊己庚辛壬癸。", 5.5, (5, 0.7), 0.4), ("b2", "好。", 3.0, None, 0.3),         # (after unit k, pause),
         ("b3", "子丑寅卯辰巳午未。", 5.0, (4, 0.6), 0.5), ("b4", "东南西北中发白。", 5.6, None, 0.0)]   # gap after the line
(a / "script.txt").write_text("@a1 一二三四五六七八，\n@a2 九十百千万亿兆京。\n\n@b1 甲乙丙丁戊己庚辛壬癸。\n@b2 好。\n"
                              "@b3 子丑寅卯<long pause>辰巳午未。\n@b3x ……\n@b4 东南西北中发白。\n", encoding="utf-8")
x, segs = [0.0] * int(0.4 * SR), []
for k, (sid, text, rate, pause, gap) in enumerate(lines):
    chars = [c for c in text if c not in "，。"]; burst = 0.75 / rate; words = []
    for j, c in enumerate(chars):
        t0, n, f0 = len(x) / SR, int(burst * SR), 140 + 15 * ((j * 7 + k * 3) % 5)
        x += [0.25 * math.sin(math.pi * i / n) ** 0.5 * (math.sin(2 * math.pi * f0 * i / SR) + 0.5 * math.sin(4 * math.pi * f0 * i / SR)) for i in range(n)]
        words.append({"w": c + (text[-1] if j == len(chars) - 1 else ""), "start": round(t0, 3), "end": round(len(x) / SR, 3)})
        if j + 1 < len(chars):
            x += [0.0] * int((1 / rate - burst + (pause[1] if pause and j + 1 == pause[0] else 0)) * SR)
    if sid == "a1":
        words[0]["start"] += 0.12                     # the ASR heard the first syllable late
    if sid == "b2":                                   # b1 ends and b2 starts at the same instant, 20 ms before b1's voice ends
        segs[-1]["words"][-1]["end"] = words[0]["start"] = segs[-1]["end"] = round(segs[-1]["end"] - 0.02, 3)
    if sid == "b4":                                   # "……": no words, its span is the pause
        segs.append({"id": "b3x", "zh": "……", "en": "", "text": "……", "start": segs[-1]["end"], "end": words[0]["start"]})
    segs.append({"id": sid, "zh": text, "en": "", "text": text, "start": words[0]["start"], "end": words[-1]["end"], "words": words})
    x += [0.0] * int(gap * SR)
x += [0.0] * int(0.5 * SR)
with wave.open(str(a / "voiceover.zh.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(struct.pack(f"<{len(x)}h", *(int(round(v * 32767)) for v in x)))
tl = json.dumps({"provider": "say", "lang": "zh", "duration": round(len(x) / SR, 3), "segments": segs}, ensure_ascii=False)
for f in ("timeline.zh.json", "timeline.json"):
    (a / f).write_text(tl, encoding="utf-8")
(a / "voiceover.wav").write_bytes((a / "voiceover.zh.wav").read_bytes())
PY
  cp -R "$p/audio" "$t/orig"
  # the onsets of the syllables in a take (10 ms frames above −40 dBFS) and the quiet before each: what every check below counts
  cat > "$t/onsets.py" <<'PY'
import subprocess, numpy as np
def onsets(wav, sr=22050):
    y = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-f", "f32le", "-ac", "1", "-ar", str(sr), "-"],
                                     check=True, capture_output=True).stdout, "<f4")
    hop = sr // 100; n = len(y) // hop
    on = 10 * np.log10(np.mean(y[: n * hop].reshape(n, hop) ** 2, 1) + 1e-18) > -40
    up, down = (np.flatnonzero(np.diff(on.astype(int)) == 1) + 1) * 0.01, (np.flatnonzero(np.diff(on.astype(int)) == -1) + 1) * 0.01
    return up, np.array([up[0]] + [u - d for u, d in zip(up[1:], down)]), on
PY
  vh pace "$p" --dry-run >/dev/null && diff -r "$p/audio" "$t/orig" >/dev/null && ok "pace --dry-run writes nothing" || bad "pace --dry-run changed the project"
  if a=$(vh pace "$p" 2>&1) && a=$(PYTHONPATH="$t" uv run -q --no-project --with numpy python - "$p/audio" "$t/orig" 2>&1 <<'PY'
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
PY
  ); then ok "pace: every syllable kept and every mapped word on it, paces closer within the clamp, an inner pause capped and an asked-for one kept, gaps in range, a \"……\" line's pause kept, originals kept, captions redone"
  else bad "pace on a synthetic take: $a"; fi
  cp "$p/audio/voiceover.zh.wav" "$t/once.wav"
  vh pace "$p" >/dev/null && cmp -s "$t/once.wav" "$p/audio/voiceover.zh.wav" && ok "pace runs again from the original take: the same bytes" || bad "pace: a second run gave a different take"
  vh pace "$p" --restore --dry-run >/dev/null 2>&1; rc=$?
  [ $rc = 2 ] && cmp -s "$t/once.wav" "$p/audio/voiceover.zh.wav" && ok "pace --restore --dry-run is refused" || bad "pace --restore --dry-run: exit $rc"
  vh pace "$p" --restore >/dev/null && cmp -s "$p/audio/voiceover.zh.wav" "$t/orig/voiceover.zh.wav" && cmp -s "$p/audio/timeline.zh.json" "$t/orig/timeline.zh.json" \
    && cmp -s "$p/audio/voiceover.wav" "$t/orig/voiceover.zh.wav" && cmp -s "$p/audio/timeline.json" "$t/orig/timeline.json" \
    && [ ! -e "$p/audio/voiceover.zh.raw.wav" ] && ok "pace --restore puts the original back" || bad "pace --restore"
  # ASRs further off: every start 0.2 s late and end 0.3 s early (f), a line break placed 0.1 s inside a2's last syllable (m),
  # the last line with no audio at all (s): no syllable lost or moved behind a pause, no crash
  for v in f m s; do mkdir "$t/$v" && cp -R "$t/orig" "$t/$v/audio"; done
  python3 - "$t" <<'PY'
import json, subprocess, sys
t = sys.argv[1]; F = "audio/timeline.zh.json"
def edit(v, fn):
    tl = json.load(open(f"{t}/{v}/{F}", encoding="utf-8")); fn(tl["segments"]); json.dump(tl, open(f"{t}/{v}/{F}", "w", encoding="utf-8"), ensure_ascii=False)
def late(segs):
    for s in segs:
        if s.get("words"):
            s["start"] = s["words"][0]["start"] = round(min(s["start"] + 0.2, s["words"][0]["end"]), 3)
            s["end"] = s["words"][-1]["end"] = round(max(s["end"] - 0.3, s["words"][-1]["start"]), 3)
def inside(segs):
    p, q = segs[1], segs[2]                           # a2 | b1
    p["end"] = p["words"][-1]["end"] = q["start"] = q["words"][0]["start"] = round(p["end"] - 0.1, 3)
edit("f", late); edit("m", inside)
b4 = json.load(open(f"{t}/s/{F}", encoding="utf-8"))["segments"][-1]["start"]
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", f"{t}/orig/voiceover.zh.wav", "-t", f"{b4 - 0.05:.3f}", f"{t}/s/audio/voiceover.zh.wav"], check=True)
PY
  a=""; for v in f m s; do vh pace "$t/$v" >/dev/null 2>"$t/$v.err" || a="$a $v: $(tail -c 300 "$t/$v.err")"; done
  if [ -z "$a" ] && a=$(PYTHONPATH="$t" uv run -q --no-project --with numpy python - "$t" 2>&1 <<'PY'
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
PY
  ); then ok "pace: ASR starts 0.2 s late and ends 0.3 s early, a line break inside a syllable, a line with no audio: every syllable kept, none moved"
  else bad "pace with an ASR further off:$a"; fi
  # more cases, each on its own copy: b1 with no audio (u), b1 and b2 spans swapped (o), word times only in the cache (c, and c2
  # without it), no script.txt (n), and a take of its own (t): a quiet breath before one line, three short loud syllables
  # opening the next
  for v in u o c c2 n; do mkdir "$t/$v" && cp -R "$t/orig" "$t/$v/audio"; done
  python3 - "$t" <<'PY'
import hashlib, json, math, struct, sys, wave
from pathlib import Path
t = sys.argv[1]; F = "audio/timeline.zh.json"
tl = json.load(open(f"{t}/orig/timeline.zh.json", encoding="utf-8")); S = {s["id"]: s for s in tl["segments"]}
b1 = S["b1"]                                          # b1's syllables zeroed (its timeline end sits 0.02 s before its voice ends)
with wave.open(f"{t}/orig/voiceover.zh.wav") as r:
    sr, pcm = r.getframerate(), bytearray(r.readframes(r.getnframes()))
z0, z1 = int((b1["words"][0]["start"] - 0.005) * sr), int((b1["words"][-1]["end"] + 0.025) * sr)
pcm[2 * z0: 2 * z1] = bytes(2 * (z1 - z0))
with wave.open(f"{t}/u/audio/voiceover.zh.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr); w.writeframes(bytes(pcm))
o = json.loads(json.dumps(tl)); a, b = o["segments"][2], o["segments"][3]
a["start"], a["end"], b["start"], b["end"] = b["start"], b["end"], a["start"], a["end"]
json.dump(o, open(f"{t}/o/{F}", "w", encoding="utf-8"), ensure_ascii=False)
for v in ("c", "c2"):                                 # word times removed; for c they are in the cache under the take's sha256
    c = json.loads(json.dumps(tl))
    for s in c["segments"]:
        s.pop("words", None)
    Path(f"{t}/{v}/{F}").write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
sha = hashlib.sha256(open(f"{t}/orig/voiceover.zh.wav", "rb").read()).hexdigest()
Path(f"{t}/c/audio/pace.zh.asr.json").write_text(json.dumps({"sha256": sha, "engine": "whisper", "segments": [
    {"start": s["start"], "end": s["end"], **({"words": s["words"]} if s.get("words") else {})} for s in tl["segments"]]}), encoding="utf-8")
Path(f"{t}/n/audio/script.txt").unlink()
SR, x, segs, A = 22050, [0.0] * int(0.4 * 22050), [], Path(f"{t}/t/audio")
A.mkdir(parents=True)
def burst(dur, amp, f0):
    n = int(dur * SR); return [amp * math.sin(math.pi * i / n) ** 0.5 * (math.sin(2 * math.pi * f0 * i / SR) + 0.5 * math.sin(4 * math.pi * f0 * i / SR)) for i in range(n)]
for sid, text, plan in (("t1", "甲乙丙丁戊己庚辛。", [("breath",)] + [(0.15, 0.05)] * 8), ("t2", "子丑寅卯辰巳午未申酉戌亥。", [(0.09, 0.09)] * 3 + [(0.15, 0.05)] * 9),
                        ("t3", "东南西北中发白甲。", [(0.15, 0.05)] * 8)):
    words, chars = [], iter(text[:-1])
    for k, step in enumerate(plan):
        if step == ("breath",):
            x += burst(0.08, 0.0095, 300) + [0.0] * int(0.12 * SR); continue
        t0 = len(x) / SR; x += burst(step[0], 0.25, 150 + 10 * (k % 4))
        words.append({"w": next(chars), "start": round(t0, 3), "end": round(len(x) / SR, 3)}); x += [0.0] * int(step[1] * SR)
    words[-1]["w"] += "。"; segs.append({"id": sid, "zh": text, "en": "", "text": text, "start": words[0]["start"], "end": words[-1]["end"], "words": words})
    x += [0.0] * int(0.45 * SR)
with wave.open(str(A / "voiceover.zh.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(struct.pack(f"<{len(x)}h", *(int(round(v * 32767)) for v in x)))
(A / "timeline.zh.json").write_text(json.dumps({"provider": "say", "lang": "zh", "segments": segs}, ensure_ascii=False), encoding="utf-8")
(A / "script.txt").write_text("".join(f"@{s['id']} {s['text']}\n" for s in segs), encoding="utf-8")
PY
  cp -R "$t/c/audio" "$t/c.before"
  a=""; rc=0
  vh pace "$t/u" >"$t/u.out" 2>&1 || a="$a u: $(tail -c 300 "$t/u.out")"
  vh pace "$t/t" >"$t/t.out" 2>&1 || a="$a t: $(tail -c 300 "$t/t.out")"
  b=$(vh pace "$t/c" --dry-run 2>&1) && diff -r "$t/c/audio" "$t/c.before" >/dev/null || a="$a c --dry-run wrote or failed: $b"
  case "$b" in *"transcribed before"*) ;; *) a="$a c --dry-run did not use the cache: $b" ;; esac
  vh pace "$t/c" >/dev/null 2>&1 && cmp -s "$t/c/audio/timeline.zh.raw.json" "$t/c.before/timeline.zh.json" || a="$a c: the .raw timeline is not the original"
  b=$(vh pace "$t/c2" 2>&1); [ $? = 1 ] && case "$b" in *"no word times"*) ;; *) false ;; esac || a="$a c2 (no words, no cache): $b"
  b=$(vh pace "$t/o" 2>&1); [ $? = 1 ] && case "$b" in *"the timeline has"*"out of order"*) ;; *) false ;; esac || a="$a o (spans swapped, the lint): $b"
  b=$(vh pace "$t/o" --skip-lint 2>&1); [ $? = 1 ] && case "$b" in *"re-align the take"*) ;; *) false ;; esac || a="$a o (spans swapped, pace's own guard): $b"
  b=$(vh pace "$t/n" --dry-run 2>&1); case "$b" in *"no audio/script.txt"*) ;; *) a="$a n (no script.txt): $b" ;; esac
  b=$(PYTHONPATH="$t" uv run -q --no-project --with numpy python - "$t" 2>&1 <<'PY'
import json, sys
from onsets import onsets
t = sys.argv[1]; bad = []
raw = {s["id"]: s for s in json.load(open(f"{t}/orig/timeline.zh.json", encoding="utf-8"))["segments"]}
tl = json.load(open(f"{t}/u/audio/timeline.zh.json", encoding="utf-8")); S = {s["id"]: s for s in tl["segments"]}
L = {l["id"]: l for l in tl["pace"]["lines"]}
ons, _, _ = onsets(f"{t}/u/audio/voiceover.zh.wav")
g0 = raw["b1"]["end"] + 0.02 + 0.4 - raw["a2"]["end"]  # a2's voice to b2's, in the take (b2's timeline start is the shared one)
g1 = S["b2"]["start"] - S["a2"]["end"]
if len(ons) != 32 or L["b1"].get("note") != "nothing heard" or abs(g1 - g0) > 0.05 or S["b1"]["end"] - S["b1"]["start"] < 0.1 - 1e-9 \
   or S["b1"]["start"] < S["a2"]["end"]:
    bad.append(f"u: {len(ons)} syllables (32), b1 {L['b1']} at {S['b1']['start']}–{S['b1']['end']}, a2→b2 {g1:.2f} s (the take's {g0:.2f})")
P = {l["id"]: l for l in json.load(open(f"{t}/t/audio/timeline.zh.json", encoding="utf-8"))["pace"]["lines"]}
true = {"t1": 8 / 1.55, "t2": 12 / 2.29}            # syllables over first onset → last end; the breath is not speech
for k, v in true.items():
    if abs(P[k]["pace"] / v - 1) > 0.06: bad.append(f"t: {k} measured {P[k]['pace']:.2f}, true {v:.2f}")
c = json.load(open(f"{t}/c/audio/timeline.zh.json", encoding="utf-8"))
if sum(len(s.get("words", [])) for s in c["segments"]) != 42: bad.append("c: the cached word times did not reach the paced timeline")
print("\n".join(bad)); sys.exit(1 if bad else 0)
PY
  ) || a="$a $b"
  if [ -z "$a" ]; then ok "pace: a line with no audio keeps its stretch of the take, a quiet breath is not speech and short loud syllables are, cached word times are used and the .raw stays the original, swapped spans and a missing script.txt are said"
  else bad "pace on the other cases:$a"; fi
  mkdir "$t/k" && cp -R "$t/orig" "$t/k/audio"
  a=$(vh pace "$t/k" --dry-run --target 6 --extra b2=0.3 zh 2>&1); rc=$?
  case "$rc:$a" in 0:*"(--target 6)"*) printf '%s\n' "$a" | grep -q '^  b2 .*→ 0\.59 s' && ok "pace --target, --extra and the language after the flags" || bad "pace --extra b2=0.3: $a" ;;
    *) bad "pace --target 6 … zh: exit $rc: $a" ;; esac
  a=$(env -u GEMINI_API_KEY "$VH_BASH" "$ROOT/bin/vh" pace "$t/k" --align gemini 2>&1); rc=$?
  [ $rc = 1 ] && diff -r "$t/k/audio" "$t/orig" >/dev/null && ok "pace --align gemini without a key stops before writing" || bad "pace --align gemini without a key: exit $rc, $a"
  a=$(vh pace "$t/k" --ref b3x --dry-run 2>&1); rc=$?
  case "$rc:$a" in 1:*"--ref b3x"*) ok "pace --ref on a line without words is refused" ;; *) bad "pace --ref b3x: exit $rc: $a" ;; esac
  python3 -c "import json, sys; t = json.load(open(sys.argv[1])); t['grid'] = {'beats': 'm.json'}; json.dump(t, open(sys.argv[1], 'w'))" "$t/k/audio/timeline.zh.json"
  a=$(vh pace "$t/k" 2>&1); rc=$?
  case "$rc:$a" in 1:*"beat grid"*) ok "pace refuses a timeline on a beat grid" ;; *) bad "pace on a beat grid: exit $rc: $a" ;; esac
  # v2: the speech rate leaves pauses out (q2: a 0.5 s pause, no mark); pause floors lengthen only a silence already at a
  # comma or a full stop (q1's 0.04 s comma; q3 runs through its comma: nothing there) and never touch the voice;
  # --relative moves every line of the current take by one factor
  python3 - "$t/q/audio" <<'PY'
import json, math, struct, sys, wave
from pathlib import Path
a = Path(sys.argv[1]); a.mkdir(parents=True); SR = 22050
# id, text, syllable period (s), {after unit k: silence s}, gap after the line: p1 has a 0.04 s comma, p2 a 0.5 s pause
# (no mark), p3 runs straight through its comma (no silence there at all), then a full stop with 0.1 s to the next line
lines = [("q1", "一二三，四五六七八。", 0.2, {3: 0.04}, 0.5), ("q2", "甲乙丙丁戊己庚辛。", 0.16, {4: 0.5}, 0.1),
         ("q3", "东南西，北中发白。", 0.18, {}, 0.6)]
x, segs = [0.0] * int(0.4 * SR), []
for k, (sid, text, per, pauses, gap) in enumerate(lines):
    chars = [c for c in text if c not in "，。"]; words = []; burst = per * 0.8
    for j, c in enumerate(chars):
        t0, n, f0 = len(x) / SR, int(burst * SR), 150 + 12 * ((j * 5 + k) % 4)
        x += [0.25 * math.sin(math.pi * i / n) ** 0.5 * (math.sin(2 * math.pi * f0 * i / SR) + 0.5 * math.sin(4 * math.pi * f0 * i / SR)) for i in range(n)]
        mark = "，" if j + 1 == 3 and "，" in text else ""
        words.append({"w": c + mark + ("。" if j == len(chars) - 1 else ""), "start": round(t0, 3), "end": round(len(x) / SR, 3)})
        if j + 1 < len(chars):
            if sid == "q3" and j + 1 == 3:
                x += [0.0] * 0  # straight on into the next syllable
            else:
                x += [0.0] * int((per - burst) * SR)
            x += [0.0] * int(pauses.get(j + 1, 0) * SR)
    segs.append({"id": sid, "zh": text, "en": "", "text": text, "start": words[0]["start"], "end": words[-1]["end"], "words": words})
    x += [0.0] * int(gap * SR)
x += [0.0] * int(0.5 * SR)
with wave.open(str(a / "voiceover.zh.wav"), "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(struct.pack(f"<{len(x)}h", *(int(round(v * 32767)) for v in x)))
(a / "timeline.zh.json").write_text(json.dumps({"provider": "say", "lang": "zh", "duration": round(len(x) / SR, 3), "segments": segs}, ensure_ascii=False), encoding="utf-8")
(a / "script.txt").write_text("".join(f"@{s['id']} {s['text']}\n" for s in segs), encoding="utf-8")
PY
  cp -R "$t/q/audio" "$t/q.orig"
  a=$(vh pace "$t/q" --dry-run 2>&1); rc=$?
  b=$(vh pace "$t/q" --strength 0 --comma 0.3 --stop 0.5 2>&1) || a="$a floors: $b"
  if [ $rc = 0 ] && b=$(PYTHONPATH="$t" uv run -q --no-project --with numpy python - "$t" "$a" 2>&1 <<'PY'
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
PY
  ); then ok "pace v2: the speech rate leaves pauses out, the dry run prints it and the rate with pauses; pause floors lengthen a silence at a mark, not where the voice runs on, and the voice is untouched"
  else bad "pace v2 (speech rate, floors): exit $rc: $a $b"; fi
  rm -rf "$t/q" && mkdir "$t/q" && cp -R "$t/q.orig" "$t/q/audio"
  a=""
  vh pace "$t/q" --relative -5% >/dev/null 2>&1 || a="$a raw -5% failed"
  t1=$(python3 -c "import json,sys; print(' '.join(str(l['tempo']) for l in json.load(open(sys.argv[1]))['pace']['lines']))" "$t/q/audio/timeline.zh.json")
  [ "$t1" = "0.95 0.95 0.95" ] || a="$a on the original take: tempos $t1 (0.95 each)"
  vh pace "$t/q" >/dev/null 2>&1 || a="$a default run failed"
  last=$(python3 -c "import json,sys; print(' '.join(str(l['tempo']) for l in json.load(open(sys.argv[1]))['pace']['lines']))" "$t/q/audio/timeline.zh.json")
  vh pace "$t/q" --relative +10% >/dev/null 2>&1 || a="$a paced +10% failed"
  python3 - "$t/q/audio/timeline.zh.json" "$last" <<'PY' || a="$a on a paced take: not its tempos × 1.10 within the clamp"
import json, sys
now = [l["tempo"] for l in json.load(open(sys.argv[1]))["pace"]["lines"]]; last = [float(v) for v in sys.argv[2].split()]
sys.exit(0 if all(abs(n - min(1.18, l * 1.1)) < 1e-3 for n, l in zip(now, last)) else 1)
PY
  if [ -z "$a" ]; then ok "pace --relative: every line of the original take × 0.95; on a paced take, its own tempos × 1.10 within the clamp"
  else bad "pace --relative:$a"; fi
  rm -rf "$t"
}
