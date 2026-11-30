import sys
from pathlib import Path
sys.path.insert(0, "tools")
from assets import fetch
d = Path(sys.argv[1])
class NoLength(fetch.Live):   # a server that says no Content-Length
    def open(self, url, headers=None, timeout=60):
        body, pos = b"x" * 5000, [0]
        def read(n=-1):
            part = body[pos[0]:] if n is None or n < 0 else body[pos[0]:pos[0] + n]
            pos[0] += len(part)
            return part
        return fetch.Response(200, {"Content-Type": "application/octet-stream"}, read)
try:
    fetch.download("https://example.org/big.bin", d / "big.bin", opener=NoLength(), max_bytes=1000)
    print("downloaded past the cap"); sys.exit(1)
except fetch.FetchError as e:
    left = [p.name for p in d.glob("big.bin*")]
    print(e, left); sys.exit(0 if "cap" in str(e) and not left else 1)
