import hashlib, json, sys
a, b, p = json.loads(sys.argv[1]), json.loads(sys.argv[2]), sys.argv[3]
sha = lambda f: hashlib.sha256(open(f, "rb").read()).hexdigest()   # noqa: E731
ok = a["version"] == 1 and a["fps"] == 30 and a["fps_from"] == "edit.json" and a["frames"] == 91 and a["duration_from"] == "edit.json" and a["shots_from"] == "edit.json" and a["size"] == [320, 180]
s = a["shots"]
ok = ok and [x["id"] for x in s] == ["S01", "S02", "S03"] and s[0]["end_frame"] == s[1]["start_frame"] == 31 and s[1]["end_frame"] == 76 and s[0]["start"] == 0 and s[0]["segment"] == "一" and s[2]["kind"] == "slate"
n = a["narration"]
ok = ok and [x["id"] for x in n] == ["l1", "l2"] and n[0]["end_frame"] == 31 and n[0]["word_count"] == 2 and "words" not in n[0] and n[1]["start_frame"] == 45 and n[1]["end_frame"] == 87 and n[0]["text"] == "第一句"
c = a["captions"]
ok = ok and [x["id"] for x in c] == ["c1", "c2"] and c[1]["start_frame"] == 45 and c[1]["en"] == ["two"] and "words" not in c[0]
bt = a["beats"]
ok = ok and [x["frame"] for x in bt] == [0, 15, 30, 45, 60] and [x["downbeat"] for x in bt] == [True, False, False, False, True] and a["bpm"] == 120
ok = ok and a["chapters"] == [{"t": 0, "frame": 0, "title": "开头"}, {"t": s[1]["start"], "frame": 31, "title": "后面"}]
want = {"shots": "edit.json", "narration": "audio/timeline.zh.json", "captions": "audio/captions.json", "beats": "audio/song.beats.json"}
ok = ok and {k: v["path"] for k, v in a["sources"].items()} == want and all(v["sha256"] == sha(f"{p}/{v['path']}") for v in a["sources"].values()) and a["missing"] == []
ok = ok and b["shots"][0].get("label") == "from the record" and b["narration"][0]["words"] == [{"w": "第一", "start": 0, "end": 0.5}, {"w": "句", "start": 0.5, "end": 1.0}]
sys.exit(0 if ok else 1)
