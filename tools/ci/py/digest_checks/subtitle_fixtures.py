import sys
ts = lambda t, sep: f"{int(t // 3600):02d}:{int(t // 60 % 60):02d}:{int(t % 60):02d}{sep}{int(round(t % 1 * 1000)):03d}"
said = ["我们先从一个问题开始。", "为什么天空是蓝的？", "光在大气里会散射。", "短波长的蓝光散得更多。", "所以白天看上去是蓝色。", "傍晚光走的路更长。"]
open(sys.argv[1], "w", encoding="utf-8").write("\n".join(f"{i + 1}\n{ts(i * 5 + 0.5, ',')} --> {ts(i * 5 + 3.7, ',')}\n{said[i % 6]}\n" for i in range(30)))
# a rolling automatic caption as YouTube writes one: each cue repeats the line before it, with word timings in tags
cues, prev = ["WEBVTT", "Kind: captions", "Language: en", ""], " "
for i in range(30):
    new = f"line {i} of the talk"
    tagged = new.replace(" ", f"<{ts(i * 5 + 1, '.')}><c> ", 1) + "</c>"
    cues += [f"{ts(i * 5, '.')} --> {ts(i * 5 + 4.99, '.')} align:start position:0%", prev, tagged, "",
             f"{ts(i * 5 + 4.99, '.')} --> {ts(i * 5 + 5, '.')} align:start position:0%", new, " ", ""]
    prev = new
open(sys.argv[2], "w", encoding="utf-8").write("\n".join(cues))
