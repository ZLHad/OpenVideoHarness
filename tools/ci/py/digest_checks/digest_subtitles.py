import sys, tempfile; from pathlib import Path; sys.path.insert(0, "tools"); from scout import digest
T = lambda s: [c["text"] for c in digest.parse_subs(s)]
cue = lambda i, a, b, *lines: f"{i}\n00:00:0{a},000 --> 00:00:0{b},000\n" + "\n".join(lines) + "\n"
bad = []
if T("\n".join([cue(1, 1, 3, "A"), cue(2, 3, 5, "A", "B"), cue(3, 5, 7, "B", "C")])) != ["A", "B", "C"]: bad.append("two-line rolling SRT")
if T("\n".join([cue(1, 1, 2, "Yes."), cue(2, 2, 3, "Yes.")])) != ["Yes.", "Yes."]: bad.append("a line said twice")
if T("\n".join([cue(1, 1, 2, "the arrow --> points right", "and on"), cue(2, 3, 4, "next")])) != ["the arrow --> points right", "and on", "next"]: bad.append("--> in the words")
if [digest.stamp(x, frac=True) for x in (750.95, 750.04, 3600.96)] != ["12:31", "12:30", "1:00:01"]: bad.append("stamps")
c = lambda i, s: {"start": i * 2.0, "end": i * 2 + 1.9, "text": s}
j = digest.paragraphs([c(0, "第1个问题"), c(1, "今天我们来聊一聊"), c(2, "好。"), c(3, "下一句"), c(4, "「引号」")])[0]["text"]
if j != "第1个问题 今天我们来聊一聊 好。下一句「引号」": bad.append(f"unpunctuated Chinese cues joined: {j}")
d = Path(tempfile.mkdtemp()); r = digest.silences(d / "nothing.wav", d, "k")
if r[0] != [] or not r[1] or (d / "silences.json").exists(): bad.append(f"a failed silence search cached: {r}")
print("; ".join(bad)); sys.exit(1 if bad else 0)
