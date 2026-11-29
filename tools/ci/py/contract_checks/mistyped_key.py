import json, sys
t, log = sys.argv[1:]
codes = [json.load(open(f"{t}/k{i}"))["error"]["code"] for i in (1, 2, 3)]
notes = [r for r in map(json.loads, open(log, encoding="utf-8")) if r.get("level") == "error"]
want = ["--api-key …", "--token=…", "--key=…"]
print("ok" if codes == ["usage"] * 3 and len(notes) == 3 and all(w in n["summary"] for w, n in zip(want, notes)) and all(w in json.load(open(f"{t}/k{i}"))["error"]["message"] for w, i in zip(want, (1, 2, 3))) else [codes, notes])
