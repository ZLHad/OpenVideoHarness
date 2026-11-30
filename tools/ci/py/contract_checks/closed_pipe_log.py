import json, sys, time
with open(sys.argv[1], "w") as f:
    for i in range(3000):
        f.write(json.dumps({"v": 1, "event": "start", "run": f"1-{i}", "t": time.time() - 9000 + i, "cmd": "x" * 40, "args": ["y" * 30], "pid": 0}) + "\n")
        f.write(json.dumps({"v": 1, "event": "end", "run": f"1-{i}", "t": time.time() - 9000 + i, "cmd": "x" * 40, "exit": 0, "duration": 1}) + "\n")
