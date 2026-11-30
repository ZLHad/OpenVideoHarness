import json, os, sys, tempfile
sys.path.insert(0, "tools")
os.environ.update(OVH_ACTIVITY_RUN="1-1", OVH_ACTIVITY_CMD="x")
d = tempfile.mkdtemp(); log = os.environ["OVH_ACTIVITY_LOG"] = f"{d}/a.jsonl"
import activity
now = [0.0]
tick = activity.Progress(100, "frames", every=5, clock=lambda: now[0], **{"pass": 1})
said = []
for t, done in ((0, 0), (1, 1), (2, 2), (5.1, 3), (5.2, 3), (6, 4), (6.1, 100)):
    now[0] = t
    tick(done)
rows = [json.loads(x) for x in open(log)]
ok = [r["done"] for r in rows] == [0, 3, 100] and all(r["total"] == 100 and r["unit"] == "frames" and r["pass"] == 1 and len(json.dumps(r)) < 200 for r in rows)
print("ok" if ok else rows)
