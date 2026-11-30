import json, sys
sys.path.insert(0, "tools")
import projects, status
base, real = sys.argv[1], status.collect
def broken(project, **kw):
    if project.name == "moved-one":
        raise OSError("made up")
    return real(project, **kw)
status.collect = broken
import os
os.environ["OVH_PROJECTS"] = base
rec = projects.listing()
rows = {r["name"]: r for r in rec["projects"]}
print("ok" if rows["moved-one"]["error"] == "OSError: made up" and rows["moved-one"]["state"] is None and rows["moved-one"]["id"] and rows["group/docs"]["error"] is None and rec["count"] == 3 else json.dumps(rec)[:600])
