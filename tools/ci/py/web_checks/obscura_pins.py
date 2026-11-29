import hashlib, json, os, sys
d = sys.argv[1]; b = open(f"{d}/o.tar.gz", "rb").read(); h = hashlib.sha256(b).hexdigest()
def pins(size, sha): return {"version": 1, "repo": "example/obscura", "tag": "v0.2.5", "files": ["obscura", "obscura-worker"],
    "assets": {k: {"name": "o.tar.gz", "size": size, "sha256": sha} for k in ("linux-x86_64", "linux-aarch64", "darwin-arm64", "darwin-x86_64")}}
for n, s, sha in (("good", len(b), h), ("size", len(b) + 1, h), ("sha", len(b), "0" * 64), ("unpinned", len(b), None)):
    json.dump(pins(s, sha), open(f"{d}/{n}.json", "w"))
json.dump({**pins(len(b), h), "tag": "v0.2.6"}, open(f"{d}/newer.json", "w"))
os.makedirs(f"{d}/rec", exist_ok=True); os.link(f"{d}/o.tar.gz", f"{d}/rec/o.tar.gz")
json.dump({"v": 1, "responses": [{"url": "https://github.com/example/obscura/releases/download/v0.2.5/o.tar.gz", "status": 200, "headers": {}, "body": "o.tar.gz"}]}, open(f"{d}/rec/responses.json", "w"))
