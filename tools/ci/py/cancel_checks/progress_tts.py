import importlib.util, json, os, signal, sys, wave
p = sys.argv[1]
sys.path.insert(0, "tools")
log = os.environ["OVH_ACTIVITY_LOG"] = f"{p}/.ovh/tts.jsonl"
os.environ.update(OVH_ACTIVITY_RUN="2-1", OVH_ACTIVITY_CMD="tts")
os.makedirs(f"{p}/.ovh", exist_ok=True)
with open(f"{p}/audio/script.txt", "w", encoding="utf-8") as f:
    f.write("@a 第一句话在这里。\n@b 第二句话也在。\n@c 第三句话。\n")
spec = importlib.util.spec_from_file_location("tts", "tools/audio/tts.py"); tts = importlib.util.module_from_spec(spec); spec.loader.exec_module(tts)
said = []
def fake(text, voice, out, tmp, lang, style):
    said.append(text)
    if len(said) == 3 and os.environ.get("STOP"):
        os.kill(os.getpid(), signal.SIGTERM)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"\1\0" * 4800)
    return None
tts.PROVIDERS["edge"] = fake
sys.argv = ["tts.py", p, "--provider", "edge", "--voice", "x", "--lang", "zh"]
try:
    tts.main()
except SystemExit as e:
    print("first run", e.code)
rows = [json.loads(x) for x in open(log, encoding="utf-8")]
done = [r["done"] for r in rows if r["event"] == "progress"]
os.environ["STOP"] = "1"; said.clear(); open(log, "w").close()
try:
    tts.entry()
except SystemExit as e:
    code = e.code
rows = [json.loads(x) for x in open(log, encoding="utf-8")]
kept = [r.get("kept") for r in rows if r["event"] == "note" and r.get("kept")]
# a stop in the middle of writing a line (a stand-in provider that leaves half a file): it does not pass for done, and --resume makes it again, whole
half = []
def half_then_stop(text, voice, out, tmp, lang, style):
    half.append(text)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"\1\0" * (480 if len(half) == 2 else 4800))
    if len(half) == 2 and os.environ.get("STOP2"):
        raise KeyboardInterrupt
    return None
tts.PROVIDERS["edge"] = half_then_stop
for f in os.listdir(f"{p}/audio/vo/zh"):
    os.remove(f"{p}/audio/vo/zh/{f}")
os.environ["STOP2"] = "1"; sys.argv = ["tts.py", p, "--provider", "edge", "--voice", "x", "--lang", "zh"]
try:
    tts.entry()
except SystemExit as e:
    code2 = e.code
line2 = os.path.exists(f"{p}/audio/vo/zh/02.wav")
left = [f for f in os.listdir(f"{p}/audio/vo/zh") if f.startswith(".")]
del os.environ["STOP2"]; half.clear(); sys.argv = ["tts.py", p, "--provider", "edge", "--voice", "x", "--lang", "zh", "--resume"]
try:
    tts.main()
except SystemExit as e:
    pass
resumed = list(half)
if code2 != 130 or line2 or left or len(resumed) != 2 or "第二句" not in resumed[0]:
    print("half a line:", code2, line2, left, resumed)
print("ok" if done and done[0] == 0 and done[-1] == 3 and code == 130 and kept and "2 of 3 line(s)" in kept[0] and "--resume" in kept[0] else [done, code, rows])
