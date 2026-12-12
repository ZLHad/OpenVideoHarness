# table does not have: cost not known), and bin/vh voices audition outside a film. usage: python3 p1_cli.py <repo> <tmp> [vh]
import io, json, math, os, re, struct, subprocess, sys, threading, wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

repo, t = Path(sys.argv[1]).resolve(), Path(sys.argv[2]); vh = [sys.executable, str(repo / "tools/audio/tts.py")]
hits = []
def tone():
    b = io.BytesIO(); w = wave.open(b, "wb"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
    w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 220 * i / 48000))) for i in range(24000))); w.close()
    return b.getvalue()
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        hits.append(body["text"]); txt = re.sub(r"<#[\d.]+#>", "", body["text"])
        words = [{"word": ch, "time_begin": 20 * i, "time_end": 20 * i + 18} for i, ch in enumerate(txt) if not ch.isspace()]
        ans = {"base_resp": {"status_code": 0}, "data": {"audio": tone().hex(), "subtitle_file": f"http://127.0.0.1:{srv.server_port}/subs.json"},
               "extra_info": {"usage_characters": len(txt)}}
        self._send(ans, words)
    def do_GET(self):
        txt = hits[-1] if hits else ""
        self._send([{"text": txt, "time_begin": 0, "time_end": 500,
                     "timestamped_words": [{"word": ch, "time_begin": 20 * i, "time_end": 20 * i + 18} for i, ch in enumerate(re.sub(r"<#[\d.]+#>", "", txt)) if not ch.isspace()]}])
    def _send(self, obj, _=None):
        b = json.dumps(obj).encode(); self.send_response(200); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
srv = ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
env = {k: v for k, v in os.environ.items() if k not in ("MINIMAX_TOKEN_PLAN_KEY", "NO_PROXY", "no_proxy", "HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy")}
env.update(OVH_KEYSTORE="none", OVH_LOCAL_MD=str(t / "no-LOCAL.md"), MINIMAX_API_KEY="ci-pay-as-you-go", MINIMAX_BASE_URL=f"http://127.0.0.1:{srv.server_port}")
p = t / "film"; (p / "audio").mkdir(parents=True, exist_ok=True)
(p / "BRIEF.md").write_text("# BRIEF\n\n## Spec\n\n", encoding="utf-8")
(p / "audio/script.txt").write_text("卫星飞过去了。\n\n夏天你也在呼气。\n", encoding="utf-8")
bad = []
def tts(*args):
    return subprocess.run(vh + [str(p), "--provider", "minimax", *args], capture_output=True, text=True, env=env)
r = tts()
if r.returncode != 1 or "not known here" not in r.stderr + r.stdout or hits:
    bad.append(f"unknown cost, no budget: rc {r.returncode}, {len(hits)} request(s): {(r.stderr + r.stdout)[-300:]}")
with open(p / "BRIEF.md", "a", encoding="utf-8") as f:
    f.write("- Budget: 不限\n")
r = tts("--join", "none")   # two paid requests; --resume without --join must preserve that choice
spend = [json.loads(l) for l in (p / "assets/spend.jsonl").read_text().splitlines()] if (p / "assets/spend.jsonl").exists() else []
if r.returncode != 0 or len(hits) != 2 or [x["kind"] for x in spend] != ["payment", "payment"] \
        or not all("cost not known, maybe billed" in x["what"] and x["tool"] == "bin/vh tts" for x in spend) \
        or "2 request(s), cost not known, maybe billed" not in r.stdout or not (p / "audio/voiceover.zh.wav").exists():
    bad.append(f"unknown cost, 不限: rc {r.returncode}, {len(hits)} request(s), spend {spend}: {(r.stderr + r.stdout)[-400:]}")
n = len(hits); r = tts("--resume")
if r.returncode != 0 or len(hits) != n:
    bad.append(f"--resume with every line voiced made a request or failed: {len(hits) - n} {(r.stderr + r.stdout)[-300:]}")
# voices audition: a text outside any film is refused before a request
(t / "loose.txt").write_text("卫星飞过去了。\n", encoding="utf-8")
n = len(hits)
a = subprocess.run(vh + ["voices", "audition", "--provider", "minimax", "--voices", "a,b", "--text", str(t / "loose.txt")], capture_output=True, text=True, env=env)
if a.returncode != 1 or "in no film's folder" not in a.stderr + a.stdout or len(hits) != n:
    bad.append(f"audition outside a film: rc {a.returncode}: {(a.stderr + a.stdout)[-300:]}")
srv.shutdown()
print("ok" if not bad else "BAD " + " | ".join(bad))
