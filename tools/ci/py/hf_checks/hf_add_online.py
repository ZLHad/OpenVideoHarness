import sys
import hf
from assets import fetch
p, F = hf.Path(sys.argv[1]), sys.argv[2]
res, v = hf.install_online(p, "grain-test", "0.0.0-ci", False, None)
plan = hf.resolve("grain-test", hf.registry_of("0.0.0-ci"), fetch.Replay(F))
recs = hf.record(p, res["written"], plan, hf.registry_of("0.0.0-ci"), "0.0.0-ci")
ok = res["warnings"] == ["a warning of its own"] and [r["path"] for r in recs] == ["compositions/components/stand-in.html"] and v is None
print(res, recs); sys.exit(0 if ok else 1)
