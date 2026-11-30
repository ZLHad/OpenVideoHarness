import json, sys
recs = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
text = open(sys.argv[1], encoding="utf-8").read()
runs = {}
for r in recs:
    runs.setdefault(r.get("run"), []).append(r)
seq = [[r["event"] for r in rs] for rs in runs.values()]
want = [["start", "note", "end"], ["start", "end"], ["start", "end"], ["start", "end"]]
review = list(runs.values())[0]
bad = []
if seq != want: bad.append(f"events {seq}")
if review[0]["cmd"] != "review" or review[0]["args"][-1] != "1" or review[2]["exit"] != 0 or not review[1]["outputs"] == ["out/review/gate-1.html"]: bad.append(f"review run {review}")
if list(runs.values())[1][-1]["exit"] != 2: bad.append("review 9 should end with exit 2")
for s in ("abc123", "sk-123456", "xyz", "AIzaFAKE", "a" * 40, "topsecret", "OVH_CI_SECRET", "hunter2pw", "s3cr3tsig", "fragval1", "shortflagval",
          "bearertok1", "authval1", "envval1", "credval1", "Ab3dEf6", "0123456789abcdef0123"):
    if s in text: bad.append(f"{s} is in the log")
shown = list(runs.values())[3][0]["args"][1:]
if shown != ["https://…@example.com/x?sig=…&v=…#…", "-k", "…", "Authorization: …", "--auth=…", "MY_VAR=…", "cred=…", "…", "…", "--out=keynote.wav", "keepme.wav"]:
    bad.append(f"shown as {shown}")
print("; ".join(bad)); sys.exit(1 if bad else 0)
