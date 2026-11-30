import json, subprocess, sys
sys.path.insert(0, "tools")
from assets import ledger
p, lib = sys.argv[1:]
bad = []
def info(f):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate,channels:format=duration", "-of", "json", f], capture_output=True, text=True).stdout)
    return int(j["streams"][0]["sample_rate"]), float(j["format"]["duration"])
R = {x["id"]: x for x in json.load(open(f"{p}/assets/ledger.json", encoding="utf-8"))["assets"]}
if sorted(R) != ["bed", "door", "music", "whoosh", "whoosh_a"] or any(ledger.validate(r) for r in R.values()):
    bad.append(f"the records: {sorted(R)}")
else:
    w, wa, d, m = R["whoosh"], R["whoosh_a"], R["door"], R["music"]
    if (w["path"], wa["path"], w["source"]["origin"], w["source"]["provider"], w["license"]["class"], wa["license"]["class"]) \
            != ("audio/sfx/whoosh.wav", "audio/sfx/whoosh_a.wav", "library", "freesound", "cc0", "cc-by") or "attribution" in w \
            or not wa.get("attribution", "").startswith('"whoosh motron very low.wav" by melissapons') or w["library_id"] != "ov-eab8a6e2-0ac8-4615-9e0d-ebde30523783":
        bad.append(f"the sfx picks: {w} {wa}")
    if d["used_by"] != ["S03"] or d["source"]["provider"] != "kenney" or d["license"]["class"] != "cc0":
        bad.append(f"the library pick: {d}")
    if m["used_by"] != ["bgm"] or m["source"]["provider"] != "jamendo":
        bad.append(f"the bgm pick: {m}")
for f, want in (("audio/sfx/whoosh.wav", None), ("audio/music.wav", 8.0), ("audio/bed.wav", 7.3)):
    sr, dur = info(f"{p}/{f}")
    if sr != 48000 or (want is not None and abs(dur - want) > 0.002):
        bad.append(f"{f}: {sr} Hz, {dur:.3f} s (want {want})")
g = json.load(open(f"{p}/audio/music.beats.json", encoding="utf-8"))
if g["duration"] != 8.0 or g["downbeats"] != [0.0, 2.0, 4.0, 6.0] or max(g["beats"]) >= 8.0 or "grid.beats.json" not in g["note"]:
    bad.append(f"music.beats.json: {g}")
lr = ledger.read_jsonl(f"{lib}/ledger.jsonl")
if not any(r["id"] == "ov-5f7af4b0-3629-4345-83ae-9ca5bca2e9d9" and r["sound"]["kind"] == "bgm" and r["path"].startswith("bgm/openverse/") for r in lr):
    bad.append("the library has no record of the bgm it downloaded")
print("\n".join(bad)); sys.exit(1 if bad else 0)
