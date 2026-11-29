import json, os, sys
for i in range(30):
    d = f"{sys.argv[1]}/p{i:02d}"
    os.makedirs(d + "/.ovh"); os.makedirs(d + "/out/review")
    open(d + "/BRIEF.md", "w").write("# BRIEF：第 %d 支\n- Effort: standard\n" % i)
    open(d + "/REVIEW.md", "w").write("# REVIEW\n")
    with open(d + "/.ovh/activity.jsonl", "w") as f:
        for k in range(200):
            f.write(json.dumps({"v": 1, "event": "start", "run": f"{k}-1", "t": 1790000000 + k, "cmd": "render", "args": ["a"], "cwd": "/x", "pid": 1}) + "\n")
            f.write(json.dumps({"v": 1, "event": "end", "run": f"{k}-1", "t": 1790000000.5 + k, "cmd": "render", "exit": 0, "duration": 0.5}) + "\n")
