import glob, json, subprocess, sys
sys.path.insert(0, "tools/assets")
import budget, ledger
p, bad = sys.argv[1], []
sys.path.insert(0, "tools/audio")
import lyria
if lyria.body_of("lyria-3-clip-preview", "x")["response_format"] != {"type": "audio"} or lyria.body_of("lyria-3.5", "x")["response_format"] != {"type": "audio", "mime_type": "audio/wav"}:
    bad.append("the response format: WAV asked of lyria-3.5 only")
R = {x["id"]: x for x in json.load(open(f"{p}/assets/ledger.json", encoding="utf-8"))["assets"]}
tr, wav = R.get("music-calm-piano-for-an") or {}, R.get("music-calm-piano-for-an-wav") or {}
if ledger.validate(tr) or ledger.validate(wav) or (tr.get("aigc"), tr.get("model"), tr.get("seed"), tr.get("cost"), tr["path"]) \
        != (True, "gemini/lyria-3.5", None, None, "assets/genmusic/music-calm-piano-for-an/track.wav") or "a call: $0.08" not in tr.get("offline", "") \
        or wav.get("derived_from") != tr.get("id") or wav.get("path") != "audio/music.wav" or wav.get("used_by") != ["bgm"]:
    bad.append(f"the records: {tr} {wav}")
ask = open(f"{p}/assets/genmusic/music-calm-piano-for-an/prompt.txt", encoding="utf-8").read()
req = json.load(open(f"{p}/assets/genmusic/music-calm-piano-for-an/request.json", encoding="utf-8"))
if "Length: about 30 seconds." not in ask or "Instrumental only, no vocals." not in ask or req["store"] is not False or "generation_config" in req:
    bad.append(f"what was asked: {ask!r} {req}")
st = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,channels", "-of", "json", f"{p}/audio/music.wav"], capture_output=True, text=True).stdout)["streams"][0]
if (int(st["sample_rate"]), st["channels"]) != (48000, 2):
    bad.append(f"audio/music.wav: {st}")
if budget.spent(p).get("USD", 0):   # replays: nothing held or spent
    bad.append(f"the spend of replays: {budget.spent(p)}")
cl, cw = R.get("clip") or {}, R.get("clip-wav") or {}
if (cl.get("model"), cl.get("cost"), cl.get("path"), cw.get("path"), cw.get("derived_from")) != ("gemini/lyria-3-clip-preview", None,
        "assets/genmusic/clip/track.mp3", "audio/clip.wav", "clip") or open(f"{p}/assets/genmusic/clip/lyrics.txt", encoding="utf-8").read().strip() != "<instrumental>":
    bad.append(f"the recorded clip: {cl} {cw}")
if sorted(glob.glob(f"{p}/assets/genmusic/*/track.*")) != [f"{p}/assets/genmusic/clip/track.mp3", f"{p}/assets/genmusic/music-calm-piano-for-an/track.wav"]:
    bad.append(f"tracks: {glob.glob(p + '/assets/genmusic/*/track.*')}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
