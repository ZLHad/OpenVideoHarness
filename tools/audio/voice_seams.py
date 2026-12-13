"""Local listening aid for bin/vh pace --listen. Cue boundaries, never speaker identification or a pass/fail."""
from html import escape
import math
import os
from pathlib import Path
import tempfile
import numpy as np

from audio import listen, timeline_lint, voicefeat as vf


def line(s, x, lang, units):
    start, end = s["start"], s["end"]
    if not 0 <= start < end <= len(x) / vf.SR + timeline_lint.SLACK:
        raise ValueError(f"{s.get('id')}: check line times against the narration")
    sound = x[round(start * vf.SR):round(end * vf.SR)]
    voiced = np.flatnonzero(vf.voiced(sound))
    if len(voiced):
        start, end = start + voiced[0] * vf.HOP, start + (voiced[-1] + 1) * vf.HOP
    text = s.get("text") or s.get(lang) or ""
    count, seconds = units(text, lang), vf.speech_seconds(sound)
    rate = count / seconds if count >= 4 and seconds >= 0.5 else None
    return dict(start=start, end=end, speaker=s.get("speaker"), rate=rate, text=text, id=s.get("id", ""))


def edge(x):
    # Only compare the ends that meet. Otherwise a long chapter can mask a short pickup.
    voice = vf.voiced(x)
    if voice.sum() * vf.HOP < 0.4:
        return None
    samples = x[:len(voice) * int(vf.SR * vf.HOP)].reshape(len(voice), -1)[voice]
    return dict(vf.features(x), level=listen.db(listen.rms(samples)))


def hints(a, b, x):
    """Rough listening priorities. A different cast role is a planned change, regardless of voice id."""
    if a["speaker"] != b["speaker"]:
        return ["switch"]
    i, j = round(a["end"] * vf.SR), round(b["start"] * vf.SR)
    left = edge(x[max(round(a["start"] * vf.SR), i - 2 * vf.SR):i])
    right = edge(x[j:min(round(b["end"] * vf.SR), j + 2 * vf.SR)])
    notes = []
    if vf.speech_seconds(x[i:j]) >= 0.3:
        notes.append("between")
    elif j - i > 1.2 * vf.SR:
        notes.append("pause")
    if not left or not right:
        return notes + ["short"]
    # Compare colour as well as pitch: the same voice name and fundamental can still sound different.
    colour = np.linalg.norm(np.subtract(left["mfcc"], right["mfcc"]))
    if (abs(vf.st(left["pitch_hz"], right["pitch_hz"])) > 4 or
            (colour > 16 and abs(vf.st(left["centroid_hz"], right["centroid_hz"])) > 6)):
        notes.append("voice")
    if abs(left["level"] - right["level"]) >= 6:
        notes.append("level")
    if a["rate"] and b["rate"] and max(a["rate"], b["rate"]) > 1.4 * min(a["rate"], b["rate"]):
        notes.append("pace")
    return notes


LABEL = {
    "switch": ("换人讲述", "Speaker change"), "voice": ("音色或音高", "Tone or pitch"),
    "between": ("句间有声音", "Sound between lines"), "level": ("音量", "Level"),
    "pause": ("长停顿", "Long pause"), "pace": ("语速", "Pace"), "short": ("可比语音不足", "Too little speech to compare"),
}


def page(lines, sound, lang):
    zh = lang == "zh"
    title = "旁白接缝" if zh else "Narration joins"
    note = ("点一行听前后两句的交界。橙色标出值得先听的地方，音色和节奏是否自然请用耳朵判断。"
            "只播放当前旁白，混音中另加的原声请在成片里复听。换过旁白请重新生成此页。" if zh else
            "Play a row to hear the join. Start with the amber cues and judge continuity by ear. "
            "This plays the current narration only. Check added dialogue in the final mix. Regenerate after any change.")
    rows, flagged = [], 0
    for a, b in zip(lines, lines[1:]):
        start, end = max(a["start"], a["end"] - 2), min(b["end"], b["start"] + 2)
        time = round(b["start"], 2)
        keys = hints(a, b, sound)
        flag = bool(set(keys) - {"switch", "short"})
        label = " · ".join(LABEL[k][0 if zh else 1] for k in keys)
        if flag:
            flagged += 1
            print(f"  {time:.2f}s  {a['id']} → {b['id']}  {label}")
        before = escape(str(a["text"] or a["id"])[-40:])
        after = escape(str(b["text"] or b["id"])[:40])
        rows.append(f'<button data-start="{start:.3f}" data-end="{end:.3f}" data-flag="{int(flag)}">'
                    f'<b>▶ {int(time // 60)}:{time % 60:05.2f}</b> {before} → {after} <em>{label}</em></button>')
    play = "按顺序连听" if zh else "Play all"
    first = "只听提示处" if zh else "Play flagged"
    priority = f'<button id="flagged">▶ {first} ({flagged})</button>' if flagged else ""
    stop = "停止" if zh else "Stop"
    error = "无法播放，请检查旁白文件。" if zh else "Cannot play. Check the narration file."
    return f"""<!doctype html><html lang="{lang}"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>
body{{max-width:48rem;margin:auto;padding:1rem;background:#151a22;color:#e9edf4;font:16px/1.55 system-ui}}
header{{position:sticky;top:0;background:#151a22;padding:.8rem 0}}
button{{border:0;border-radius:.5rem;text-align:left;font:inherit;padding:.8rem;margin:.15rem 0;
background:#242c38;color:inherit;cursor:pointer;overflow-wrap:anywhere}}
main button{{display:block;width:100%}} button:hover,button[aria-current]{{background:#285666}}
b{{color:#97dfdb;margin-right:.5em;font-variant-numeric:tabular-nums}} em{{font-style:normal;color:#b9c6d6}}
[data-flag="1"] em{{color:#ffc080}} p{{color:#ccd3dc}}
</style>
<h1>{title}</h1><p>{note}</p>
<audio preload="metadata" src="../../audio/voiceover.{lang}.wav"></audio>
<header>{priority} <button id="all">▶ {play}</button> <button id="stop">■ {stop}</button> <span role="status"></span></header>
<main>{''.join(rows)}</main>""" + """
<script>
const audio = document.querySelector('audio'), rows = [...document.querySelectorAll('main button')];
const statusLine = document.querySelector('[role=status]');
let current = null, queue = [];
function stopClip() {
  audio.pause();
  if (current) current.removeAttribute('aria-current');
  current = null;
  statusLine.textContent = '';
}
function play(row, rest) {
  stopClip();
  if (!row) return;
  current = row;
  queue = rest;
  row.setAttribute('aria-current','true');
  statusLine.textContent = row.querySelector('b').textContent;
  audio.currentTime = Number(row.dataset.start);
  audio.play().catch(e => {
    if (current === row && e.name !== 'AbortError') { stopClip(); statusLine.textContent = '%s'; }
  });
}
audio.ontimeupdate = audio.onended = () => {
  if (current && !audio.seeking && (audio.ended || audio.currentTime >= Number(current.dataset.end)))
    play(queue[0], queue.slice(1));
};
rows.forEach(row => row.onclick = () => play(row, []));
document.querySelector('#all').onclick = () => play(rows[0], rows.slice(1));
const flagged = rows.filter(row => row.dataset.flag === '1');
if (flagged.length) document.querySelector('#flagged').onclick = () => play(flagged[0], flagged.slice(1));
document.querySelector('#stop').onclick = stopClip;
</script></html>""" % error


def write(project, wav, timeline, lang, units):
    if lang not in ("zh", "en"):
        raise ValueError("expected zh or en")
    tl, error = timeline_lint.load(timeline)
    if error or tl.get("lang", lang) != lang or not wav.is_file():
        raise ValueError(f"check {wav.name} and {timeline.name}: {error or 'missing audio or wrong language'}")
    if problems := timeline_lint.lint(tl, lang):
        raise ValueError(timeline_lint.report(problems))
    if len(tl["segments"]) < 2:
        raise ValueError("need two or more lines for a join")
    sound = vf.read(wav)
    duration = tl.get("duration", len(sound) / vf.SR)
    if not isinstance(duration, (int, float)) or not math.isfinite(duration) or abs(duration - len(sound) / vf.SR) > 0.1:
        raise ValueError("check the narration and timeline duration")
    lines = [line(s, sound, lang, units) for s in tl["segments"]]
    html = page(lines, sound, lang)
    dest = project / "out/check" / f"voice-seams.{lang}.html"
    if not dest.parent.resolve().is_relative_to(project):
        raise ValueError("out/check must be inside the project")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        part = Path(tmp) / dest.name
        part.write_text(html, encoding="utf-8")
        os.replace(part, dest)
    print(f"{len(lines) - 1} joins · listen to the narration by ear, then check the final mix separately → {dest}")
