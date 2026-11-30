import contextlib, io, json, os, sys, threading
from http.server import BaseHTTPRequestHandler
from pathlib import Path
sys.path.insert(0, "tools")
from audio import lyria
from assets.fetch import LocalServer   # (lyria's import of tools/assets/fetch.py; http.server's own bind stalled 35 s on GitHub's macOS runners)
t, fx, mode = Path(sys.argv[1]), Path("tools/audio/fixtures/lyria/responses"), {"m": "ok"}
class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        if mode["m"] == "cut":
            return
        body, code = {"ok": ((fx / "answer.json").read_bytes(), 200), "clip": ((fx / "answer-clip.json").read_bytes(), 200),
                      "blocked": ((fx / "answer-blocked.json").read_bytes(), 200), "http400": (b'{"error": {"code": 400, "message": "bad"}}', 400)}[mode["m"]]
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
srv = LocalServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
lyria.API = f"http://127.0.0.1:{srv.server_address[1]}/v1beta/interactions"
os.environ["GEMINI_API_KEY"] = "test-not-a-key"
p = t / "paid"
p.mkdir()
(p / "BRIEF.md").write_text("# BRIEF\n\n## Spec\n- Budget: $1\n", encoding="utf-8")
codes, said = {}, {}
for m in ("ok", "clip", "blocked", "http400", "cut"):
    mode["m"] = m
    err = io.StringIO()
    with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
        codes[m] = lyria.main(["--provider", "lyria", str(p), "--prompt", "x", "--id", f"m-{m}", "--as", f"m{m}", "--no-beats"]
                              + (["--model", "lyria-3-clip-preview"] if m == "clip" else []))
    said[m] = err.getvalue()
srv.shutdown()
srv.server_close()
spend = [json.loads(x) for x in open(p / "assets/spend.jsonl", encoding="utf-8")]
settled = {x["asset"]: x["amount"] for x in spend if x["kind"] == "settle"}
bad = []
if codes != {"ok": 0, "clip": 0, "blocked": 1, "http400": 1, "cut": 1}:
    bad.append(f"exits {codes}")
if settled != {"m-ok": 0.08, "m-clip": 0.04, "m-blocked": 0.0, "m-http400": 0.0, "m-cut": 0.08}:
    bad.append(f"settled {settled}")
if "may have been billed" not in said["cut"]:
    bad.append(f"cut said: {said['cut'][-200:]}")
rec = {x["id"]: x for x in json.load(open(p / "assets/ledger.json", encoding="utf-8"))["assets"]}
if rec["m-ok"]["cost"] != {"amount": 0.08, "currency": "USD"} or rec["m-clip"]["cost"] != {"amount": 0.04, "currency": "USD"}:
    bad.append(f"the records' costs: {rec['m-ok'].get('cost')} {rec['m-clip'].get('cost')}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
