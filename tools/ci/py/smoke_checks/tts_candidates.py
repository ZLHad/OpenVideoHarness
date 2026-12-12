import base64, contextlib, hashlib, importlib.util, io, json, os, re, shutil, sys, tempfile, threading, wave
import numpy as np
os.environ["no_proxy"] = "127.0.0.1"; os.environ["GEMINI_API_KEY"] = "ci-stub"
from pathlib import Path
from http.server import BaseHTTPRequestHandler
sys.path.insert(0, "tools")
from assets.fetch import LocalServer   # (http.server's own bind, which asks socket.getfqdn, stalled 35 s on GitHub's macOS runners)
spec = importlib.util.spec_from_file_location("tts", "tools/audio/tts.py"); tts = importlib.util.module_from_spec(spec); spec.loader.exec_module(tts)
SR, PITCH = 24000, {"Kore": 200.0, "Puck": 130.0, "Charon": 110.0}
st = {"n": 0, "vary": False, "takes": []}                  # takes: (duration, [(unit, start, end)]) of every synthesis
def speak(items, f0):                                      # a burst per CJK character, 0.35 s between the items
    x, words, t = [np.zeros(int(0.05 * SR))], [], 0.05
    for k, text in enumerate(items):
        if k:
            x.append(np.zeros(int(0.35 * SR))); t += 0.35
        for c in re.findall(r"[一-鿿]", text):
            b = 0.4 if c == "慢" else 0.15; m = int(b * SR); tt = np.arange(m) / SR
            x.append(0.3 * np.sin(np.pi * np.arange(m) / m) ** 0.5 * sum(np.sin(2 * np.pi * f0 * h * tt) / h for h in (1, 2, 3)))
            words.append((c, t, t + b)); t += b
            x.append(np.zeros(int(0.05 * SR))); t += 0.05
    x.append(np.zeros(int(0.1 * SR))); y = np.concatenate(x)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue(), len(y) / SR, words
def heard(words, voice):                                   # the transcript: the words, 讲一讲 said twice, 那 heard as 哪 for Charon
    out, k = [], 0
    while k < len(words):
        c, a, b = words[k]; out.append((("哪" if c == "那" and voice == "Charon" else c), a, b))
        if "".join(w[0] for w in words[k - 2:k + 1]) == "讲一讲":
            out += [(w[0], b + 0.01 * j, b + 0.01 * (j + 1)) for j, w in enumerate(words[k - 2:k + 1])]
        k += 1
    return out
class Stub(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "response_format" in body:                      # synthesis
            voice = body["generation_config"]["speech_config"][0]["voice"]
            f0 = PITCH.get(voice, 160.0) * ((1.0, 1.25, 0.98)[st["n"] % 3] if st["vary"] else 1.0); st["n"] += 1
            data, dur, words = speak([c["text"] for c in body["input"][0]["content"]], f0); st["takes"].append((dur, words, voice))
            r = {"steps": [{"type": "model_output", "content": [{"type": "audio", "data": base64.b64encode(data).decode()}]}]}
        else:                                              # transcription: the take whose length matches (trimmed by ~0.04 s)
            st["asr"] = st.get("asr", 0) + 1
            with wave.open(io.BytesIO(base64.b64decode(body["input"][0]["data"]))) as w:
                dur = w.getnframes() / w.getframerate()
            _, words, voice = min(reversed(st["takes"]), key=lambda tk: abs(tk[0] - 0.04 - dur))   # the latest of equal ones
            ws = heard(words, voice)
            r = {"steps": [{"content": [{"type": "text", "text": "".join(w[0] for w in ws), "annotations": [
                {"type": "word_info", "text": w[0], "start_offset": f"{max(0, w[1] - 0.02):.2f}s", "end_offset": f"{max(0, w[2] - 0.02):.2f}s"} for w in ws]}]}]}
        b = json.dumps(r).encode(); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
srv = LocalServer(("127.0.0.1", 0), Stub); threading.Thread(target=srv.serve_forever, daemon=True).start()
tts.GEMINI_API = f"http://127.0.0.1:{srv.server_address[1]}"
def run(argv):
    out = io.StringIO(); rc = 0
    with contextlib.redirect_stdout(out):
        sys.argv = ["tts.py", *argv]
        try:
            tts.main()
        except SystemExit as e:
            rc = e.code if isinstance(e.code, int) else (1 if e.code else 0); print(e.code if not isinstance(e.code, int) else "")
    return rc, out.getvalue()
bad = []
with tempfile.TemporaryDirectory() as d:
    p = Path(d) / "p"; (p / "audio").mkdir(parents=True)
    (p / "audio/script.txt").write_text("@a1 我们今天讲一讲声音的来历。\n@a2 先从一根琴弦说起吧。\n@a3 它振动时推着空气走。\n\n"
                                        "@b1 空气把推挤传到耳朵里。\n@b2 慢慢慢慢慢慢慢慢。\n@b3 耳朵把它变成声音。\n", encoding="utf-8")
    st["vary"] = True
    rc, out = run([str(p), "--provider", "gemini", "--voice", "Kore", "--join", "block", "--candidates", "3"])
    st["vary"] = False
    pick = json.loads((p / "audio/vo/zh/_pick.json").read_text(encoding="utf-8")) if (p / "audio/vo/zh/_pick.json").exists() else {}
    tl = json.loads((p / "audio/timeline.zh.json").read_text(encoding="utf-8")) if rc == 0 else {}
    if rc != 0: bad.append(f"tts --candidates exited {rc}: {out[-600:]}")
    elif [pick["blocks"][b]["chosen"] for b in ("1", "2")] != [1, 1] or len(list((p / "audio/vo/zh").glob("_block0?.c?.wav"))) != 6:
        bad.append(f"picked {pick}")
    elif sum(1 for s in tl["segments"] if s.get("words")) != 6: bad.append("not every line has words")
    for want in ("warning: @b2 takes", "“讲一讲” twice"):
        if want not in out: bad.append(f"no '{want}' in: {out[-900:]}")
    if "warning: @a2" in out or "warning: @b1" in out: bad.append(f"a false warning: {out[-900:]}")
    # --resume reuses a block's transcription only while it is of the same file: nothing changed, none; a cache from before
    # the key (no sha256) beside other takes of its block, each block once (a copy that kept the date would pass for the
    # old take), then none; another candidate copied over _block01.wav by hand, that block
    vo, again = p / "audio/vo/zh", [str(p), "--provider", "gemini", "--voice", "Kore", "--join", "block", "--candidates", "3", "--resume"]
    calls = lambda out: int((re.search(r"align: (\d+) transcribe call", out) or [0, -1])[1])   # noqa: E731
    rc, out = run(again)
    if rc != 0 or calls(out) != 0: bad.append(f"--resume with nothing changed: exit {rc}, {calls(out)} transcribe call(s): {out[-300:]}")
    for f in vo.glob("_block0?.asr.json"):
        c = json.loads(f.read_text(encoding="utf-8")); c.pop("sha256", None); f.write_text(json.dumps(c, ensure_ascii=False), encoding="utf-8")
    rc, out = run(again); rc2, out2 = run(again); kept = (vo / "_block02.asr.json").stat().st_mtime_ns
    if rc != 0 or calls(out) != 2 or calls(out2) != 0: bad.append(f"--resume on caches without a key beside other takes: exit {rc}, {calls(out)} then {calls(out2)} transcribe call(s): {out[-300:]}")
    shutil.copyfile(vo / "_block01.c2.wav", vo / "_block01.wav")
    rc, out = run(again); side = json.loads((vo / "_block01.asr.json").read_text(encoding="utf-8"))
    if rc != 0 or calls(out) < 1 or side.get("sha256") != hashlib.sha256((vo / "_block01.wav").read_bytes()).hexdigest() \
            or (vo / "_block02.asr.json").stat().st_mtime_ns != kept:
        bad.append(f"--resume after _block01.wav was swapped by hand: exit {rc}, {calls(out)} call(s), cache key {side.get('sha256')}: {out[-300:]}")
    # minimax gives its own word times (a stand-in for its API: a burst per character, 0.15 s, or 0.24 s every other take, and
    # its subtitles): with --candidates, the other take copied over _block01.wav is cut by that take's own words file, and
    # a take that is no candidate of the block stops the run (no --align gemini to cut it by), saying so
    os.environ["MINIMAX_TOKEN_PLAN_KEY"] = "ci-stub"; mm = {"n": 0}   # the Token Plan key: not billed per use, so no budget asked
    def fake_mm(text, voice, lang, emotion, **kw):
        b = 0.24 if mm["n"] % 2 else 0.15; mm["n"] += 1
        x, subs, t = [np.zeros(int(0.05 * SR))], [], 0.05
        for part in re.split(r"(<#[\d.]+#>)", text):
            m = re.fullmatch(r"<#([\d.]+)#>", part)
            if m:
                x.append(np.zeros(int(float(m[1]) * SR))); t += float(m[1]); continue
            for c in part.strip():
                if not re.match(r"[一-鿿]", c):
                    subs.append({"text": c, "time_begin": round(t * 1000), "time_end": round(t * 1000)}); continue
                n = int(b * SR); x.append(0.3 * np.sin(2 * np.pi * 180 * np.arange(n) / SR) * np.sin(np.pi * np.arange(n) / n))
                subs.append({"text": c, "time_begin": round(t * 1000), "time_end": round((t + b) * 1000)}); t += b
                x.append(np.zeros(int(0.05 * SR))); t += 0.05
        x.append(np.zeros(int(0.1 * SR))); y = np.concatenate(x); buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes())
        return buf.getvalue(), subs
    tts.minimax_tts = fake_mm
    # Auto joins even across blank lines, without an ASR request. A line-level emotion or a beat
    # grid needs individual takes, and a dialogue must still switch voices.
    auto = Path(d) / "auto"; (auto / "audio").mkdir(parents=True)
    script = auto / "audio/script.txt"; manifest = auto / "audio/vo/zh/_run.json"
    args = [str(auto), "--provider", "minimax", "--voice", "narrator"]
    calls_mm, asr_before = [], st.get("asr", 0)
    def track(text, voice, lang, emotion, **kw):
        calls_mm.append((text, voice, emotion))
        return fake_mm(text, voice, lang, emotion, **kw)
    tts.minimax_tts = track
    script.write_text("天晴了。<#0.1#>\n\n<#0.2#>打开窗。\n", encoding="utf-8")
    rc, out = run(args)
    tl = json.loads((auto / "audio/timeline.zh.json").read_text()) if not rc else {}
    if (rc or calls_mm != [("天晴了。<#0.55#>打开窗。", "narrator", None)] or st.get("asr", 0) != asr_before
            or tl.get("join") != "all" or len([s for s in tl["segments"] if s.get("words")]) != 2):
        bad.append(f"MiniMax auto one take with word times: {calls_mm}, {out[-300:]}")
    beats = auto / "beats.json"; beats.write_text('{"beats":[0,2,4]}')
    for text, options, voices, emotions in (
            ("[calm] 天晴了。\n[happy] 打开窗。", [], ["narrator"] * 2, ["calm", "happy"]),
            ("天晴了。\n打开窗。", ["--beats", str(beats)], ["narrator"] * 2, [None] * 2),
            ("天晴了。\n打开窗。", ["--gap", "0.125"], ["narrator"] * 2, [None] * 2),
            ("@speakers A=one B=two\nA: 天晴了。\nB: 打开窗。", [], ["one", "two"], [None] * 2)):
        calls_mm.clear(); script.write_text(text, encoding="utf-8")
        rc, out = run(args + options)
        if rc or [v for _, v, _ in calls_mm] != voices or [e for _, _, e in calls_mm] != emotions:
            bad.append(f"MiniMax per-line overrides: {calls_mm}, {out[-300:]}")
    # At 27 chars the first three lines would fit. Prefer the blank before line 3. The next
    # paragraph alone is too long, so split it at a line. Only the last take needs a retry.
    script.write_text("天晴。\n打开窗。\n\n满天星。\n月亮出来了。\n一束光。", encoding="utf-8")
    calls_mm.clear(); limit = tts.MINIMAX_MAX_CHARS; tts.MINIMAX_MAX_CHARS = 27
    def stop_third(*a, **kw):
        if len(calls_mm) == 2:
            raise tts.MinimaxError("offline")
        return track(*a, **kw)
    tts.minimax_tts = stop_third
    rc, out = run(args + ["--instruct", "calm"])
    if not rc or "offline" not in out or json.loads(manifest.read_text()).get("auto_ends") != [2, 4, 5]:
        bad.append(f"MiniMax auto splitting: {calls_mm}, {out[-300:]}")
    tts.minimax_tts = track
    rc, out = run(args + ["--resume", "--join", "block"])
    if not rc or "recorded takes differ" not in out or len(calls_mm) != 2:
        bad.append(f"MiniMax auto resume with different boundaries: {out[-300:]}")
    rc, out = run(args + ["--join", "all"])
    if not rc or "over the limit" not in out or len(calls_mm) != 2:
        bad.append(f"MiniMax explicit all over limit: {out[-300:]}")
    tts.MINIMAX_MAX_CHARS = limit
    rc, out = run([str(auto), "--resume"])
    expected = ["天晴。<#0.25#>打开窗。", "满天星。<#0.25#>月亮出来了。", "一束光。"]
    if rc or calls_mm != [(s, "narrator", "calm") for s in expected]:
        bad.append(f"MiniMax auto resume: {calls_mm}, {out[-300:]}")
    tts.minimax_tts = fake_mm
    q = Path(d) / "m"; (q / "audio").mkdir(parents=True); mvo = q / "audio/vo/zh"
    (q / "audio/script.txt").write_text("@m1 我们今天讲声音。\n@m2 先从琴弦说起。\n\n@n1 空气把它传走。\n", encoding="utf-8")
    mcmd = [str(q), "--provider", "minimax", "--voice", "x", "--join", "block", "--candidates", "2"]
    spans = lambda: [round(s["end"] - s["start"], 2) for s in json.loads((q / "audio/timeline.zh.json").read_text(encoding="utf-8"))["segments"]][:2]   # noqa: E731
    rc, out = run(mcmd)
    if rc != 0: bad.append(f"minimax --candidates exited {rc}: {out[-500:]}")
    else:
        other = 3 - json.loads((mvo / "_pick.json").read_text(encoding="utf-8"))["blocks"]["1"]["chosen"]; before = spans()
        shutil.copyfile(mvo / f"_block01.c{other}.wav", mvo / "_block01.wav")
        rc, out = run(mcmd + ["--resume"]); after = spans()
        own = tts.load_words(mvo / f"_block01.c{other}.words.json")[1]
        if rc != 0 or tts.load_words(mvo / "_block01.words.json")[1] != own or not all(abs(q2 / p2 - (0.29 if other == 2 else 0.2) / (0.2 if other == 2 else 0.29)) < 0.1 for p2, q2 in zip(before, after)):
            bad.append(f"minimax: the other take copied in by hand (exit {rc}): line spans {before} → {after}: {out[-300:]}")
        shutil.copyfile(mvo / "_block02.wav", mvo / "_block01.wav")
        rc, out = run(mcmd + ["--resume"])
        if rc == 0 or "is not the take its word times (_block01.words.json) are of" not in out:
            bad.append(f"minimax: a take that is no candidate of the block, copied in (exit {rc}): {out[-300:]}")
    (Path(d) / "t.txt").write_text("我们那儿的声音从一根琴弦说起。\n", encoding="utf-8")
    rc, out = run(["voices", "audition", "--provider", "gemini", "--voices", "Kore,Puck,Charon", "--text", f"{d}/t.txt", "--out", f"{d}/au", "--align", "gemini"])
    au = json.loads(Path(f"{d}/au/audition.json").read_text(encoding="utf-8")) if Path(f"{d}/au/audition.json").exists() else {"voices": []}
    R = {r["voice"]: r for r in au["voices"]}
    true = 14 / (14 * 0.2 - 0.05)                          # characters over the voice, no pause in it
    if rc != 0 or sorted(R) != ["Charon", "Kore", "Puck"] or not all((Path(d) / "au" / R[v]["file"]).exists() for v in R): bad.append(f"audition exited {rc}: {out[-500:]}")
    else:
        if not all(abs(R[v]["pitch_hz"] / PITCH[v] - 1) < 0.03 for v in R): bad.append(f"pitch {[(v, R[v]['pitch_hz']) for v in R]}")
        if not all(abs(R[v]["speech_rate"] / true - 1) < 0.08 for v in R): bad.append(f"speech rate {[(v, R[v]['speech_rate']) for v in R]} (true {true:.2f})")
        if R["Kore"]["misread"] != [] or not any("那" in m for m in R["Charon"]["misread"]): bad.append(f"misread {[(v, R[v]['misread']) for v in R]}")
    # --align local: a stand-in mlx_whisper (the real one runs on Apple Silicon only) hears each take as the stub's
    # transcriber does; no transcription goes to Gemini, and the lines are heard one at a time (MLX keeps to one thread).
    # The stand-in finds a file's take by its length, so no two lines have as many characters
    import importlib.machinery, types
    seen = {"n": 0, "threads": set()}
    fake = types.ModuleType("mlx_whisper"); fake.__spec__ = importlib.machinery.ModuleSpec("mlx_whisper", None)
    def fake_transcribe(path, **kw):
        seen["n"] += 1; seen["threads"].add(threading.get_ident())
        with wave.open(path) as w:
            dur = w.getnframes() / w.getframerate()
        _, words, voice = min(reversed(st["takes"]), key=lambda tk: abs(tk[0] - 0.04 - dur))
        ws = heard(words, voice)
        i = "".join(w[0] for w in ws).find("一九五三")       # Whisper writes the year as digits
        if i >= 0:
            ws = ws[:i] + [("1953", ws[i][1], ws[i + 3][2])] + ws[i + 4:]
        return {"text": "".join(w[0] for w in ws), "segments": [{"words": [{"word": w[0], "start": max(0, w[1] - 0.02), "end": max(0, w[2] - 0.02)} for w in ws]}]}
    fake.transcribe = fake_transcribe
    sys.modules["mlx_whisper"] = fake
    p2 = Path(d) / "p2"; (p2 / "audio").mkdir(parents=True)
    (p2 / "audio/script.txt").write_text("@l1 声音从一根琴弦说起。\n@l2 它振动时推空气。\n@l3 耳朵把它变成声音。\n@l4 一九五三年的冬天特别冷。\n", encoding="utf-8")
    before = st.get("asr", 0)
    rc, out = run([str(p2), "--provider", "gemini", "--voice", "Kore", "--join", "none", "--align", "local"])
    tl = json.loads((p2 / "audio/timeline.zh.json").read_text(encoding="utf-8")) if (p2 / "audio/timeline.zh.json").exists() else {"segments": []}
    l4 = next((s for s in tl["segments"] if s.get("id") == "l4"), {})
    if rc != 0 or seen["n"] < 4 or seen["threads"] != {threading.get_ident()} or st.get("asr", 0) != before or not all(s.get("words") and s.get("asr", {}).get("similarity") for s in tl["segments"]):
        bad.append(f"--align local: exit {rc}, {seen['n']} local transcription(s) on {len(seen['threads'])} thread(s), {st.get('asr', 0) - before} sent to Gemini: {out[-300:]}")
    elif l4.get("asr", {}).get("similarity", 0) < 0.95 or l4["asr"].get("flag") or not l4["words"][0]["w"].startswith("一") or abs(l4["words"][0]["start"] - l4["start"]) > 0.15:
        bad.append(f"--align local: 1953 heard for 一九五三 is not taken as the script's reading: {l4.get('asr')}, first word {(l4.get('words') or [None])[0]}, line start {l4.get('start')}")
    n = st["n"]; seen["n"] = 0
    rc, out = run([str(p2), "--provider", "gemini", "--voice", "Kore", "--align", "local"])
    tl = json.loads((p2 / "audio/timeline.zh.json").read_text(encoding="utf-8")) if not rc else {}
    if (rc or st["n"] != n + 1 or seen["n"] != 1 or st.get("asr", 0) != before
            or tl.get("join") != "all" or len([s for s in tl["segments"] if s.get("words")]) != 4):
        bad.append(f"Gemini auto with local alignment: {out[-300:]}")
    rc, out = run([str(p2), "--resume"])
    if not rc or "repeat --align" not in out or st.get("asr", 0) != before:
        bad.append(f"Gemini auto: missing --align local on resume must not enable cloud ASR: {out[-300:]}")
    del sys.modules["mlx_whisper"]; tts.ASR["engine"] = "gemini"
    n = st["n"]
    rc, out = run([str(p2), "--provider", "gemini"])
    if rc or st["n"] != n + 4 or st.get("asr", 0) != before or "needs --align" not in out:
        bad.append(f"Gemini auto without ASR: {out[-300:]}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
