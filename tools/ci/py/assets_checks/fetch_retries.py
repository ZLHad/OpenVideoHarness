import io, json, os, re, sys, time
sys.path.insert(0, "tools")
from assets import fetch
d, bad, waits = sys.argv[1], [], []
os.makedirs(d, exist_ok=True)
time.sleep = waits.append   # fetch's waits between tries, counted
def answer(status, body, h=None):
    return fetch.Response(status, {"Content-Length": str(len(body)), **(h or {})}, io.BytesIO(body).read)
class Flaky:   # fails first as told (no answer, or an HTTP status), then answers
    def __init__(self, *fails): self.fails, self.n = list(fails), 0
    def open(self, url, headers=None, timeout=60):
        self.n += 1
        if self.fails:
            f = self.fails.pop(0)
            if f == "drop": raise ConnectionError(f"{url}: connection reset")
            e = fetch.FetchError(f"{url}: HTTP {f}"); e.status = f; raise e
        return answer(200, b'{"ok": true}')
for fails, want_waits in ((["drop"], [1]), ([503, 429], [1, 2])):
    waits.clear(); o = Flaky(*fails)
    if fetch.get_json("https://example.org/api", opener=o) != {"ok": True} or waits != want_waits or o.n != len(fails) + 1:
        bad.append(f"get_json after {fails}: waits {waits}, {o.n} asks")
waits.clear(); o = Flaky(404)
try:
    fetch.get_json("https://example.org/api", opener=o); bad.append("a 404 answered")
except fetch.FetchError as e:
    if waits or o.n != 1 or e.status != 404: bad.append(f"a 404 tried again: {waits} {o.n}")
waits.clear(); o = Flaky("drop", "drop", "drop", "drop")
try:
    fetch.get_json("https://example.org/api", opener=o); bad.append("no answer, and yet JSON")
except ConnectionError as e:
    if waits != [1, 2, 4] or "after 4 tries" not in str(e): bad.append(f"four drops: {waits} {e}")
class Site:   # serves bodies[k] at the k-th request (the last from then on), ranges honoured; cut: bytes the first answer stops after
    def __init__(self, bodies, cut=None): self.bodies, self.n, self.cut = bodies, 0, cut
    def open(self, url, headers=None, timeout=60):
        body = self.bodies[min(self.n, len(self.bodies) - 1)]; self.n += 1
        m = re.match(r"bytes=(\d+)-$", (headers or {}).get("Range", ""))
        if m:
            a = int(m.group(1))
            return answer(206, body[a:], {"Content-Range": f"bytes {a}-{len(body) - 1}/{len(body)}"})
        r = answer(200, body)
        if self.cut and self.n == 1:   # the connection drops after cut bytes
            src = io.BytesIO(body[:self.cut])
            def read(k=-1):
                b = src.read(k)
                if not b: raise ConnectionResetError("reset")
                return b
            r.read = read
        return r
old, new = bytes(range(256)) * 12, bytes(reversed(range(256))) * 10   # 3072 bytes, then 2560
r = fetch.download("https://example.org/f.bin", f"{d}/a.bin", opener=Site([old, new], cut=1000))
if open(f"{d}/a.bin", "rb").read() != new or not r["restarted"] or os.path.exists(f"{d}/.a.bin.part.json"):
    bad.append(f"changed while it came: {r}")
open(f"{d}/b.bin.part", "wb").write(old[:1000]); open(f"{d}/.b.bin.part.json", "w").write(json.dumps({"total": len(old)}))
r = fetch.download("https://example.org/f.bin", f"{d}/b.bin", opener=Site([new]))
if open(f"{d}/b.bin", "rb").read() != new or not r["restarted"] or r["resumed"]:
    bad.append(f"changed since the part: {r}")
open(f"{d}/c.bin.part", "wb").write(old[:1000]); open(f"{d}/.c.bin.part.json", "w").write(json.dumps({"total": len(old)}))
r = fetch.download("https://example.org/f.bin", f"{d}/c.bin", opener=Site([old]))
if open(f"{d}/c.bin", "rb").read() != old or r["restarted"] or not r["resumed"] or os.path.exists(f"{d}/.c.bin.part.json"):
    bad.append(f"the same file resumed: {r}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
