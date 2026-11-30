import json, subprocess, sys
vh, p = sys.argv[1:3]
try:
    n = json.loads(subprocess.run([*vh.split("|"), "status", p, "--json"], capture_output=True, text=True).stdout)["next_step"]
    env = {"n": n, "c": " | ".join(n["commands"]), "r": " | ".join(n["read"])}
    for k in sys.argv[3:]:
        if not eval(k, env):
            print(f"not {k}: {json.dumps(n, ensure_ascii=False)[:600]}")
except Exception as e:
    print(f"could not check {sys.argv[3:]} on {p}: {type(e).__name__}: {e}")
