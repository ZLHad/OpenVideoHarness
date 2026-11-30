import os, sys, time
sys.path.insert(0, "tools")
from assets import fetch
d, tone = sys.argv[1:]
R, bad = fetch.Replay("tools/assets/fixtures/responses"), []
body = open("tools/assets/fixtures/responses/tone.bin", "rb").read()
r = fetch.download("https://example.org/files/tone.wav", f"{d}/a.wav", sha256=tone, opener=R)
if r["sha256"] != tone or r["resumed"] or open(f"{d}/a.wav", "rb").read() != body or os.path.exists(f"{d}/a.wav.part"):
    bad.append(f"whole: {r}")
open(f"{d}/b.wav.part", "wb").write(body[:1000])
r = fetch.download("https://example.org/files/tone.wav", f"{d}/b.wav", sha256=tone, opener=R)
if not r["resumed"] or r["status"] != 206 or r["sha256"] != tone:
    bad.append(f"resumed: {r}")
open(f"{d}/c.wav.part", "wb").write(b"junk" * 10)
r = fetch.download("https://example.org/files/noranges.wav", f"{d}/c.wav", sha256=tone, opener=R)
if r["resumed"] or r["status"] != 200 or r["sha256"] != tone:
    bad.append(f"no ranges: {r}")
open(f"{d}/e.wav.part", "wb").write(body)
r = fetch.download("https://example.org/files/tone.wav", f"{d}/e.wav", sha256=tone, opener=R)
if r["sha256"] != tone:
    bad.append(f"a complete .part (416): {r}")
for url, want in (("https://example.org/files/missing.wav", "HTTP 404"), ("https://example.org/files/nothing", "no recorded response")):
    try:
        fetch.download(url, f"{d}/x.wav", opener=R); bad.append(f"{url} downloaded")
    except fetch.FetchError as e:
        if want not in str(e):
            bad.append(f"{url}: {e}")
try:
    fetch.download("https://example.org/files/tone.wav", f"{d}/f.wav", sha256="0" * 64, opener=R); bad.append("a wrong sha256 passed")
except fetch.FetchError:
    if os.path.exists(f"{d}/f.wav") or os.path.exists(f"{d}/f.wav.part"):
        bad.append("a wrong sha256 left a file")
t0 = time.monotonic(); fetch.download("https://example.org/files/tone.wav", f"{d}/g.wav", rate="128K", opener=R)
if time.monotonic() - t0 < 0.4:
    bad.append(f"128K/s for 64 kB took {time.monotonic() - t0:.2f} s")
j = fetch.get_json("https://example.org/api/search?q=knock&license=cc0,by", opener=R)
if j["results"][0]["license"] != "by":
    bad.append(f"get_json: {j}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
