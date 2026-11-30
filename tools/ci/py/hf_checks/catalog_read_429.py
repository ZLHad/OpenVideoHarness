import json, os, sys
sys.path.insert(0, "tools"); sys.path.insert(0, "tools/assets")
import fetch, hf
hf.time.sleep = lambda s: None
os.environ["XDG_CACHE_HOME"] = sys.argv[1]
class R:
    def __init__(self, body): self.body = body.encode()
    def read(self, n=-1): return self.body
    def close(self): pass
class Opener:
    def __init__(self, bad=()): self.bad, self.calls = set(bad), []
    def open(self, url, headers=None, timeout=60):
        self.calls.append(url)
        if url.endswith("/registry.json"):
            return R(json.dumps({"items": [{"name": n, "type": "hyperframes:block"} for n in ("a-one", "b-two", "c-three")]}))
        name = url.rsplit("/", 2)[-2]
        if name in self.bad:
            raise fetch.FetchError(f"{url}: HTTP 429 Too Many Requests")
        return R(json.dumps({"name": name, "type": "hyperframes:block", "title": name}))
v, bad, good = "9.9.9-ci", Opener({"b-two"}), Opener()
try:
    hf.load_registry(v, bad)
    sys.exit("a 429 that stays did not stop the read")
except fetch.FetchError as e:
    msg = str(e)
part = sorted(i["name"] for i in json.load(open(hf.partial_file(v)))["items"])
items = [i["name"] for i in hf.load_registry(v, good)]
again = [u.rsplit("/", 2)[-2] for u in good.calls if u.endswith("registry-item.json")]
tried = sum(u.endswith("/b-two/registry-item.json") for u in bad.calls)
ok = ("1 of 3 items" in msg and "kept" in msg and tried == 2 and part == ["a-one", "c-three"] and again == ["b-two"]
      and items == ["a-one", "b-two", "c-three"] and not hf.partial_file(v).exists() and hf.cache_file(v).exists())
print(msg if ok else f"{msg} | partial {part} | read again {again} | tried b-two {tried} | {items}")
sys.exit(0 if ok else 1)
