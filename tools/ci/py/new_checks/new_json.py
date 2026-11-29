import json, subprocess, sys
from pathlib import Path
d, f, p, vh = sys.argv[1:5]
d, f = json.loads(d), json.loads(f)
st = json.loads(subprocess.run([*vh.split("|"), "status", p, "--json"], capture_output=True, text=True).stdout)
ok = d["version"] == 1 and Path(d["project"]).resolve() == Path(p).resolve() and d["type"] == "short" and d["doc"] == "video-types/02-knowledge-short.md" and d["effort"] == "quick" and d["engine"] == "hyperframes"
ok = ok and d["frame"] == "1080x1920" and d["watch"] == "phone" and d["scaffold"] == {"ok": True, "finish": None, "skipped": False}
ok = ok and d["next"] == st["next_step"] and d["next"]["who"] == "agent" and "BRIEF.md (" in d["next"]["do"] and "playbook/quick.md" in d["next"]["read"]
ok = ok and f["scaffold"]["ok"] is False and f["scaffold"]["skipped"] is False and "hf-init" in f["scaffold"]["finish"] and any("hf-init" in c for c in f["next"]["commands"])
sys.exit(0 if ok else 1)
