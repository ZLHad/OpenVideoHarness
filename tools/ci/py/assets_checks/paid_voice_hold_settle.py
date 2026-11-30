import io, json, os, sys, types, urllib.error, urllib.request
from pathlib import Path

repo, t = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
os.environ.update(OVH_KEYSTORE="none", OVH_LOCAL_MD=str(t / "no-LOCAL.md"), MINIMAX_API_KEY="ci-pay-as-you-go", ELEVENLABS_API_KEY="ci-el", DASHSCOPE_API_KEY="ci-ds")
for k in ("MINIMAX_TOKEN_PLAN_KEY", "MINIMAX_BASE_URL", "DASHSCOPE_BASE_URL", "MINIMAX_TTS_MODEL", "ELEVENLABS_MODEL", "DASHSCOPE_TTS_MODEL"):
    os.environ.pop(k, None)
sys.path.insert(0, str(repo / "tools"))
from audio import tts, speechcost   # noqa: E402
bad = []
def want(c, what):
    if not c: bad.append(what)
def film(name, budget=None):
    p = t / name; (p / "audio").mkdir(parents=True, exist_ok=True)
    (p / "BRIEF.md").write_text("# BRIEF\n\n## Spec\n\n" + (f"- Budget: {budget}\n" if budget else ""), encoding="utf-8")
    return p
def spend(p):
    f = p / "assets/spend.jsonl"
    return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []
class Ans(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False
calls = []
def answer(seq):   # urlopen stand-in: each call takes the next item (a dict → JSON, bytes, or an exception)
    def urlopen(req, timeout=None):
        calls.append(getattr(req, "full_url", req))
        x = seq.pop(0)
        if isinstance(x, BaseException): raise x
        return Ans(x if isinstance(x, bytes) else json.dumps(x).encode())
    urllib.request.urlopen = urlopen
tts.time.sleep = lambda s: None
text = "卫星飞过去了。Satellites pass."          # 7 characters not ASCII (2 each, 。 too) + 16 others = 30 characters billed
want(speechcost.chars(text, 2) == 30 and speechcost.chars(text, 1) == 23, f"chars: {speechcost.chars(text, 2)} {speechcost.chars(text, 1)}")
ok_mm = {"base_resp": {"status_code": 0}, "data": {"audio": "00", "subtitle_file": "https://x/s.json"}, "extra_info": {"usage_characters": 26}}

# 1 no budget: refused before anything, saying what to write
p = film("none")
tts.METER = tts.metered(p, "minimax", "bin/vh tts")
try:
    tts.METER.check([text]); bad.append("no budget did not refuse")
except speechcost.Refused as e:
    want("no budget" in str(e) and "Budget:" in str(e) and "MiniMax pay-as-you-go" in str(e), f"no budget said: {e}")
want(spend(p) == [], "a refusal wrote to the spend log")

# 2 the Token Plan key: not per use, no meter
os.environ["MINIMAX_TOKEN_PLAN_KEY"] = "ci-plan"
want(tts.metered(p, "minimax", "bin/vh tts") is None, "the Token Plan key was metered")
os.environ["MINIMAX_TOKEN_PLAN_KEY"] = ""   # empty: not set (tools/keys.py)
want(all(tts.metered(p, x, "t") is None for x in ("qwen", "say", "edge", "gemini", "gemini-lite")), "a free provider was metered")

# 3 a budget: held, settled at usage_characters × $100 per million
p = film("ok", "$1")
tts.METER = tts.metered(p, "minimax", "bin/vh tts"); tts.METER.check([text])
answer([ok_mm, b"[]"])
tts.minimax_tts(text, "v", "zh", out=Path(".01.part.wav"))
s = spend(p)
want([x["kind"] for x in s] == ["hold", "settle"] and abs(s[0]["amount"] - 0.003) < 1e-9 and abs(s[1]["amount"] - 0.0026) < 1e-9
     and "01.wav" in s[1]["what"] and s[1]["tool"] == "bin/vh tts", f"held and settled: {s}")
# 4 an error status: settled at 0, the error raised
answer([{"base_resp": {"status_code": 1004, "status_msg": "auth"}}])
try:
    tts.minimax_tts(text, "v", "zh", out=Path(".02.part.wav")); bad.append("1004 did not raise")
except tts.MinimaxError:
    pass
want(spend(p)[-1]["kind"] == "settle" and spend(p)[-1]["amount"] == 0, f"an error status not settled at 0: {spend(p)[-1]}")
# 5 a timeout, then the retry answers: the timed-out attempt keeps its estimate, the retry settles at what was billed
answer([TimeoutError("timed out"), ok_mm, b"[]"])
tts.minimax_tts(text, "v", "zh", out=Path(".03.part.wav"))
st = [x for x in spend(p) if x["kind"] == "settle"][-2:]
want([round(x["amount"], 6) for x in st] == [0.003, 0.0026] and st[0]["hold"] != st[1]["hold"], f"timeout then retry: {st}")
# 6 a request that never left: 0
answer([urllib.error.URLError(ConnectionRefusedError(61, "refused"))] * 3)
try:
    tts.minimax_tts(text, "v", "zh", out=Path(".04.part.wav"), tries=1); bad.append("refused did not raise")
except tts.MinimaxError:
    pass
want(spend(p)[-1]["amount"] == 0, f"never sent not 0: {spend(p)[-1]}")
# 7 over the budget: refused, saying by how much
p2 = film("small", "$0.001")
m = tts.metered(p2, "minimax", "bin/vh tts")
try:
    m.check([text]); bad.append("over the budget did not refuse")
except speechcost.Refused as e:
    want("short" in str(e) and "$0.002" in str(e), f"over said: {e}")
# 8 a China-platform key: yuan, ¥3.5 per 10,000
os.environ["MINIMAX_BASE_URL"] = "https://api.minimaxi.com"
m = tts.metered(p, "minimax", "bin/vh tts")
want(m.rate["currency"] == "CNY" and abs(m.cost(text) - 0.0105) < 1e-9, f"China platform: {m.rate}")
try:
    m.check([text]); bad.append("a USD budget took a CNY call")
except speechcost.Refused as e:
    want("no CNY" in str(e), f"currency: {e}")
# 9 an address the table does not know: cost not known, needs a Budget line, recorded so
os.environ["MINIMAX_BASE_URL"] = "http://127.0.0.1:9"
tts.METER = tts.metered(p, "minimax", "bin/vh tts")
tts.METER.check([text])
answer([ok_mm, b"[]"]); tts.minimax_tts(text, "v", "zh", out=Path(".05.part.wav"))
want("cost not known, maybe billed" in spend(p)[-1]["what"] and spend(p)[-1]["amount"] == 0, f"unknown: {spend(p)[-1]}")
try:
    tts.metered(film("none2"), "minimax", "t").check([text]); bad.append("unknown cost with no budget was allowed")
except speechcost.Refused as e:
    want("not known" in str(e), f"unknown refused: {e}")
del os.environ["MINIMAX_BASE_URL"]

# 9b a model the table lacks, on an endpoint it has: priced as its most expensive model, said, and a budget still holds;
# a model's name in another case is the same model; every character that is not ASCII counts 2; the body is what is sent
os.environ["MINIMAX_TTS_MODEL"] = "speech-2.9-hd"
m = tts.metered(film("assumed", "$0.0001"), "minimax", "bin/vh tts")
want(m.rate.get("assumed") and abs(m.rate["each"] - 100 / 1e6) < 1e-12 and "(assumed)" in m.rate["price"], f"an unlisted model: {m.rate}")
try:
    m.check([text, text]); bad.append("an unlisted model went past a $0.0001 budget")
except speechcost.Refused as e:
    want("short" in str(e) and "(assumed)" in str(e), f"an unlisted model refused: {e}")
os.environ["MINIMAX_TTS_MODEL"] = "Speech-2.8-TURBO"
m = tts.metered(p, "minimax", "bin/vh tts")
want(not m.rate.get("assumed") and abs(m.rate["each"] - 60 / 1e6) < 1e-12, f"a model's name in another case: {m.rate}")
del os.environ["MINIMAX_TTS_MODEL"]
os.environ["ELEVENLABS_MODEL"] = "eleven_monolingual_v1"
m = tts.metered(p, "elevenlabs", "bin/vh tts")
want(m.rate.get("assumed") and abs(m.rate["each"] - 0.08 / 1000) < 1e-12, f"an older ElevenLabs model: {m.rate}")
del os.environ["ELEVENLABS_MODEL"]
want(speechcost.chars("〇かな，", 2) == 8 and speechcost.chars("〇かな，", 1) == 4, f"not ASCII: {speechcost.chars('〇かな，', 2)}")
want(tts.body_of("minimax", "<#0.3#>前面<#0.5#>后面") == "前面<#0.50#>后面" and tts.body_of("elevenlabs", "a<#0.5#>b") == "a<#0.5#>b",
     f"the body: {tts.body_of('minimax', '<#0.3#>前面<#0.5#>后面')!r}")

# 10 ElevenLabs: settled at the estimate (an upper bound, said); an HTTP error at 0
tts.to_wav = lambda src, dst: Path(dst).write_bytes(b"")
p = film("el", "$1")
tts.METER = tts.metered(p, "elevenlabs", "bin/vh tts"); tts.METER.check([text])
answer([{"audio_base64": "", "alignment": {}}])
tts.p_elevenlabs(text, "voice", Path(t / ".01.part.wav"), t, "zh")
s = spend(p)
want(abs(s[-1]["amount"] - 23 * 0.08 / 1000) < 1e-9, f"elevenlabs at the estimate: {s[-1]}")
want("upper bound" in tts.METER.line() and "1 request(s)" in tts.METER.line(), f"elevenlabs line: {tts.METER.line()}")
answer([urllib.error.HTTPError("u", 401, "no", {}, io.BytesIO(b"{}"))])
try:
    tts.p_elevenlabs(text, "voice", Path(t / ".02.part.wav"), t, "zh"); bad.append("401 did not raise")
except urllib.error.HTTPError:
    pass
want(spend(p)[-1]["amount"] == 0, f"elevenlabs 401 not 0: {spend(p)[-1]}")

# 11 DashScope (Beijing, yuan): settled at usage.characters × ¥0.8 per 10,000 (26 billed, 30 estimated); an error answer at 0
fake = types.ModuleType("dashscope")
class MMC:
    nxt = None
    @staticmethod
    def call(**kw): return MMC.nxt
fake.MultiModalConversation = MMC; sys.modules["dashscope"] = fake
urllib.request.urlretrieve = lambda url, dst: Path(dst).write_bytes(b"")
p = film("ds", "¥1")
tts.METER = tts.metered(p, "dashscope", "bin/vh tts"); tts.METER.check([text])
MMC.nxt = types.SimpleNamespace(output=types.SimpleNamespace(audio=types.SimpleNamespace(url="https://x/a.wav")), usage={"characters": 26})
tts.p_dashscope(text, "Cherry", Path(t / ".01.part.wav"), t, "zh")
want(abs(spend(p)[-1]["amount"] - 26 * 0.8 / 10000) < 1e-9 and spend(p)[-1]["currency"] == "CNY", f"dashscope: {spend(p)[-1]}")
MMC.nxt = types.SimpleNamespace(output=None, status_code=400, message="bad")
try:
    tts.p_dashscope(text, "Cherry", Path(t / ".02.part.wav"), t, "zh"); bad.append("a DashScope error did not exit")
except SystemExit:
    pass
want(spend(p)[-1]["amount"] == 0, f"dashscope error not 0: {spend(p)[-1]}")
tts.METER = None
print("ok" if not bad else "BAD " + " | ".join(bad))
