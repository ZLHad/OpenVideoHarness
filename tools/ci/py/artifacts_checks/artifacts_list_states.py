import hashlib, json, os, struct, subprocess, sys, zlib
from pathlib import Path
sys.path.insert(0, "tools"); sys.path.insert(0, "tools/audio")
import mixstate
P = Path(sys.argv[1])
def put(rel, body):
    f = P / rel; f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(body if isinstance(body, str) else json.dumps(body, ensure_ascii=False), encoding="utf-8"); return f
sha = lambda f: hashlib.sha256(Path(f).read_bytes()).hexdigest()   # noqa: E731
def listed(*more):
    return json.loads(subprocess.run([sys.executable, "tools/artifacts.py", "list", str(P), "--json", *more], capture_output=True, text=True).stdout)
def states(d):
    return {f["path"]: (f["stale"] or {}).get("state") for x in d["artifacts"] for f in x["files"]}
bad = []
# gate ② sent with a wrong shape and no gate ① JSON
put("out/review/gate-2.json", {"summary": "s", "decisions": [{"question": "no recommend"}]}); put("out/review/gate-2.html", "<html>"); put("out/review/.current", "2\n")
d = listed()
if not (d["reached"]["gate-2"] and d["reached"]["gate-1"]) or "gate-1" not in [m["id"] for m in d["missing"]]:
    bad.append(f"a page out at gate ②: {d['reached']} {d['missing']}")
sch = [f["schema"] for x in d["artifacts"] for f in x["files"] if f["path"] == "out/review/gate-2.json"][0]
if sch["ok"] or "recommend" not in " ".join(sch["problems"]) or d["counts"]["schema_problems"] != 1:
    bad.append(f"a gate JSON of the wrong shape: {sch}")
if not [b for b in d["blanks"] if b["key"] == "Output" and b["required"]] or d["counts"]["missing"] < 2:
    bad.append(f"the BRIEF's blank once gate ① is reached: {d['blanks']}")
# a stop with a page and no gate JSON (a project from before bin/vh gate wrote one) is passed: its file is not missing
put("out/review/gate-1.html", "<html>")
d = listed()
if "gate-1" in [m["id"] for m in d["missing"]]:
    bad.append(f"gate-1.json listed missing for a stop with a page: {d['missing']}")
os.remove(P / "out/review/gate-1.html")
# narration: a script and no take; the template's example timeline alone is no narration
os.makedirs(P / "audio", exist_ok=True)
put("audio/timeline.zh.json", {"provider": "example", "segments": []})
if listed()["reached"]["narration"]:
    bad.append("the template's example timeline counted as narration")
put("audio/script.txt", "一句话\n")
d = listed()
if not d["reached"]["narration"] or not {"voiceover"} <= {m["id"] for m in d["missing"]}:
    bad.append(f"a script and no take: {d['reached']} {d['missing']}")
# every rule, up to date and then out of date
put("out/film.mp4", "film"); put("src/a.js", "one"); put("film.html", "<html>")
put("out/film.mp4.render.json", {"version": 1, "page": "../film.html", "fps": 30, "frames": 1, "first_frame": 0, "encoder": {"gop": 1}, "files": {"src/a.js": sha(P / "src/a.js")}})
st = (P / "out/film.mp4").stat()
put("out/check/film.check.json", {"version": 1, "video": "out/film.mp4", "t": 1.0, "at": "x", "size": st.st_size, "mtime_ns": st.st_mtime_ns, "verdict": "pass", "exit": 0})
put("audio/mix.wav", "mix"); put("audio/v.wav", "voice")
inputs = [{"path": "v.wav", "sha256": sha(P / "audio/v.wav")}]; args = ["voice=v.wav"]
put("audio/mix.wav.mix.json", {"version": 1, "status": "complete", "args": args, "args_sha256": mixstate.json_hash(args), "inputs": inputs, "inputs_sha256": mixstate.json_hash(inputs), "output_sha256": sha(P / "audio/mix.wav")})
put("out/av.mp4", "av"); put("out/av.mp4.mux.json", {"version": 1, "video": "film.mp4", "audio": "../audio/mix.wav", "subtitles": [], "film": {"size": 2, "duration": 1}})
os.utime(P / "out/av.mp4", (st.st_mtime + 10, st.st_mtime + 10))
put("edit.json", "{}"); put("out/edit.resolved.json", {"v": 1, "edit": {"path": "edit.json", "sha256": sha(P / "edit.json")}})
put("assets/a.txt", "a file"); subprocess.run([sys.executable, "tools/assets/assets.py", "add", str(P), str(P / "assets/a.txt"), "--class", "own", "--origin", "self"], capture_output=True, check=True)
chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)   # noqa: E731
png = lambda f, c: Path(f).write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress((b"\x00" + c * 2) * 2)) + chunk(b"IEND", b""))   # noqa: E731
png(P / "assets/p.png", b"\xc8\x3c\x3c"); subprocess.run([sys.executable, "tools/cast.py", "add", str(P), "fox", "--kind", "prop", "--name", "a fox", "--ref", "assets/p.png=front"], capture_output=True, check=True)
put("out/cues.json", {"timeline": "../audio/timeline.zh.json", "timeline_sha256": sha(P / "audio/timeline.zh.json"), "cues": []})
put("out/final.upload.mp4", "copy"); put("out/final.mp4", "final"); s1, s2 = (P / "out/final.upload.mp4").stat(), (P / "out/final.mp4").stat()
put("out/final.upload.mp4.deliver.json", {"version": 1, "output": "final.upload.mp4", "size": s1.st_size, "mtime": round(s1.st_mtime, 3), "master": "final.mp4", "master_size": s2.st_size, "master_mtime": round(s2.st_mtime, 3)})
import proxy as PX
put("out/proxy/film.mp4", "p"); put("out/proxy/film.mp4.json", {"version": 1, "source": "out/film.mp4", "source_ident": PX.ident(P / "out/film.mp4")})
put("out/proxy/film.thumbs/thumbs.json", {"version": 1, "source": "out/film.mp4", "source_ident": PX.ident(P / "out/film.mp4")})
put("out/versions/versions.json", {"version": 1, "next": 1, "versions": [], "events": []})
FRESH = ["out/film.mp4", "out/check/film.check.json", "audio/mix.wav", "audio/mix.wav.mix.json", "out/av.mp4.mux.json", "out/cues.json", "out/final.upload.mp4.deliver.json", "out/final.upload.mp4", "out/proxy/film.mp4", "out/proxy/film.thumbs/", "out/versions/versions.json",
         "out/edit.resolved.json", "assets/ledger.json", "cast/fox/cast.json"]
s = states(listed())
for rel in FRESH:
    if s.get(rel) != "fresh":
        bad.append(f"{rel}: {s.get(rel)}, not fresh")
put("src/a.js", "two"); put("audio/v.wav", "another take"); put("audio/timeline.zh.json", {"provider": "example", "segments": [], "x": 1}); put("out/final.mp4", "the final, again")
put("out/film.mp4", "another film"); put("edit.json", "{ }"); put("assets/a.txt", "another file"); png(P / "cast/fox/front.png", b"\x00\x00\x00")
os.utime(P / "out/av.mp4", (st.st_mtime - 100, st.st_mtime - 100))
d = listed(); s = states(d)
STALE = ["out/film.mp4", "out/check/film.check.json", "audio/mix.wav", "audio/mix.wav.mix.json", "out/av.mp4.mux.json", "out/cues.json", "out/final.upload.mp4.deliver.json", "out/proxy/film.mp4", "out/proxy/film.thumbs/",
         "out/edit.resolved.json", "assets/ledger.json", "cast/fox/cast.json"]
for rel in STALE:
    if s.get(rel) != "stale":
        bad.append(f"{rel}: {s.get(rel)}, not out of date")
why = {f["path"]: f["stale"]["why"] for x in d["artifacts"] for f in x["files"] if f["stale"]}
if "src/a.js changed since" not in why["out/film.mp4"] or "audio/v.wav" not in why["audio/mix.wav"] or str(P) in " ".join(why.values()):
    bad.append(f"the reasons: {why['out/film.mp4']} | {why['audio/mix.wav']}")
# a film with no record of what it was made from is not checked; a delivery asks for a check of the film
put("out/hand.mp4", "by hand")
if states(listed()).get("out/hand.mp4") != "not_checked":
    bad.append("a film with no record is not 'not checked'")
d = listed()
if not d["reached"]["delivery"] or "check-record" not in [m["id"] for m in d["missing"]]:
    bad.append(f"a delivery with no check of its film: {d['missing']}")
# a video in a folder of the review pages is theirs, at any depth; its record is a render's
put("out/review/sub/cut.mp4", "x"); put("out/review/sub/cut.mp4.render.json", "{}")
s = states(listed())
if "out/review/sub/cut.mp4" in s or "out/review/sub/cut.mp4.render.json" not in s:
    bad.append(f"a video under out/review: {sorted(k for k in s if 'cut' in k)}")
# --stage: only the kinds of that stage
d = listed("--stage", "9")
if not all(x["id"] not in ("timeline", "shots") for x in d["artifacts"]) or "deliver-record" not in [x["id"] for x in d["artifacts"]] or d["stage"] != "9":
    bad.append("--stage 9")
# past what one list may read: not checked, not a wait
import artifacts as A
A.MAX_READ = 1
s = states(A.report(P, A.table()["artifacts"], None))
if s.get("audio/mix.wav.mix.json") != "not_checked" or s.get("assets/ledger.json") != "not_checked" or s.get("out/cues.json") != "not_checked":
    bad.append(f"past the budget: {s.get('audio/mix.wav.mix.json')}, {s.get('assets/ledger.json')}, {s.get('out/cues.json')}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
