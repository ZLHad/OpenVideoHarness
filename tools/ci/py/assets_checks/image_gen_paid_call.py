import contextlib, io, json, os, sys, threading
from http.server import BaseHTTPRequestHandler
from pathlib import Path
sys.path.insert(0, "tools")
from assets import image
from assets.fetch import LocalServer   # (http.server's own bind, which asks socket.getfqdn, stalled 35 s on GitHub's macOS runners)
t, fx, mode = Path(sys.argv[1]), Path("tools/assets/fixtures/image/responses"), {"m": "ok"}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if mode["m"] == "cut":   # the request arrived; no answer comes back
            return
        body, code = {"ok": ((fx / "answer-plain.json").read_bytes(), 200), "blocked": ((fx / "answer-blocked.json").read_bytes(), 200),
                      "http400": (b'{"error": {"code": 400, "message": "bad request"}}', 400)}[mode["m"]]
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
srv = LocalServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
image.API = f"http://127.0.0.1:{srv.server_address[1]}/v1beta/interactions"
os.environ["GEMINI_API_KEY"] = "test-not-a-key"
p = t / "paid"
p.mkdir()
(p / "BRIEF.md").write_text("# BRIEF\n\n## Spec\n- Output: 1920x1080, 30 fps\n- Budget: $1\n", encoding="utf-8")
codes, said = {}, {}
def gen(m):
    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        codes[m] = image.main(["gen", str(p), "--prompt", "x", "--id", f"p-{m}"])
    said[m] = err.getvalue()
for m in ("ok", "blocked", "http400", "cut"):
    mode["m"] = m
    gen(m)
srv.shutdown()
srv.server_close()   # nothing listens there now: a request that never leaves
gen("refused")
spend = [json.loads(x) for x in open(p / "assets/spend.jsonl", encoding="utf-8")]
held = {x["asset"]: x["amount"] for x in spend if x["kind"] == "hold"}
settled = {x["asset"]: x["amount"] for x in spend if x["kind"] == "settle"}
want = {"p-ok": 0.035454, "p-blocked": 0.000078, "p-http400": 0.0, "p-cut": held.get("p-cut"), "p-refused": 0.0}
bad = []
if codes != {"ok": 0, "blocked": 1, "http400": 1, "cut": 1, "refused": 1}:
    bad.append(f"exits {codes}")
if settled != want or not held.get("p-cut"):
    bad.append(f"settled {settled}, wanted {want}")
if "may have been billed" not in said["cut"] or "may have been billed" in said["http400"] + said["refused"]:
    bad.append(f"what was said: {said}")
rec = {x["id"]: x for x in json.load(open(p / "assets/ledger.json", encoding="utf-8"))["assets"]}
if list(rec) != ["p-ok"] or rec["p-ok"]["cost"] != {"amount": 0.035454, "currency": "USD"}:
    bad.append(f"the records: {list(rec)}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
