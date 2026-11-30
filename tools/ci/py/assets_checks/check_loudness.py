import json, sys
sys.path.insert(0, "tools")
import checkrec
t = sys.argv[1]
ok, quiet, silent = (json.load(open(f"{t}/{n}.json")) for n in ("ok", "quiet", "silent"))
f = checkrec.loud_findings(quiet)
good = (ok["ok"] and abs(ok["integrated"] + 14) < 0.3 and not quiet["ok"] and len(f) == 1 and f[0]["kind"] == "check.loudness" and f[0]["severity"] == "warn"
        and checkrec.loud_findings(silent) == [] and checkrec.loud_findings(ok)[0]["severity"] == "info")
sys.exit(0 if good else 1)
