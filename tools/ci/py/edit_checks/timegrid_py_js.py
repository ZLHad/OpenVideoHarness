import json, subprocess, sys
sys.path.insert(0, sys.argv[1] + "/tools")
from timegrid import frame_at, frame_from
cases = []
for fps in (24, 25, 30, 50, 60):
    for k in range(0, 400, 7):
        for d in (0, 1e-7, -1e-7):
            cases.append((k / fps + d / fps, fps))
cases += [(6.85, 30), (4.1, 30), (10.04, 30), (57.21333333333333, 30), (1.0, "24000/1001"), (12.2, "24000/1001"), (0.5, [30000, 1001])]
py = [[frame_from(t, r), frame_at(t, r)] for t, r in cases]
js = json.loads(subprocess.run(["node", "--input-type=module", "-e",
    "import { frameFrom, frameAt } from './tools/film/timegrid.mjs'; const c = JSON.parse(process.argv[1]); console.log(JSON.stringify(c.map(([t, r]) => [frameFrom(t, r), frameAt(t, r)])));",
    json.dumps(cases)], capture_output=True, text=True, cwd=sys.argv[1]).stdout)
ok = py == js and frame_from(6.85, 30) == 206 and frame_from(4.1, 30) == 123 and frame_from(10.04, 30) == 302 and frame_at(4.1, 30) == 123 \
    and frame_from(205 / 30 + 1e-7 / 30, 30) == 205 and frame_from(205 / 30 - 1e-7 / 30, 30) == 205
sys.exit(0 if ok else 1)
