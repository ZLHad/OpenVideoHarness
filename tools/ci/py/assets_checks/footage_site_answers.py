import json, subprocess, sys
sys.path.insert(0, "tools")
from assets import fetch, footage as F
fr, bad = sys.argv[1], []
R = fetch.Replay(fr)
want = {("nasa", "Artemis II launch", 5): {"nasa:KSC-04012026-C4829": "pd", "nasa:KSC ART II Cause Way Launch low angle": "pd"},
        ("archive", "rocket launch", 6): {"archive:youtube-YL-WYByZP7s": "unknown", "archive:e_history_StreamRoot_DH_0145_19571231_01": "unknown"},
        ("archive", "rocket AND collection:(prelinger)", 6): {"archive:NewsMaga00_9": "pd", "archive:0632_Charlies_Atlas_13_50_50_00": "unknown"},
        ("commons", "rocket launch", 6): {"commons:File:Riding on a Sounding Rocket.webm": "pd", "commons:File:Streichholzrakete (SSR-2, Steigflug).webm": "cc-by-sa"},
        ("commons", "launch incategory:CC-BY-4.0", 5): {"commons:File:SpaceX CRS-35 launch and jellyfish cloud.webm": "cc-by"}}
for (site, q, n), w in want.items():
    got = {it["ref"]: it["class"] for it in F.search(site, q, n, "video", R)}
    if got != w:
        bad.append(f"search {site} {q!r}: {got}")
yt = next(x for x in F.search("archive", "rocket launch", 6, "video", R) if x["ref"].startswith("archive:youtube-"))
if "re-upload" not in yt["why"]:
    bad.append(f"a YouTube re-upload on the Archive: {yt['why']}")
art = F.search("nasa", "Artemis II launch", 5, "video", R)
if "CSA" not in " ".join(x["description"] for x in art):
    bad.append("the fixture's Artemis II descriptions name the CSA astronaut (the case the credit rule must not take for a holder)")
for meta, cls in (({"description": "Crew launch. Credit: ESA/ATG medialab"}, "unknown"), ({"description": "© Getty Images"}, "unknown"),
                  ({"description": "Photo credit: NASA/Joel Kowsky"}, "pd"), ({"description": "a CSA astronaut", "photographer": "NASA/Kim Shiflett"}, "pd"),
                  ({"secondary_creator": "SpaceX"}, "unknown")):
    if F.judge("nasa", meta)[0] != cls:
        bad.append(f"nasa {meta}: {F.judge('nasa', meta)}")
for site, meta, cls in (("commons", {"license": "No restrictions"}, "unknown"), ("commons", {"license": "Public domain"}, "pd"),
                        ("archive", {"id": "x", "license_url": "http://creativecommons.org/licenses/publicdomain/"}, "pd"),
                        ("archive", {"id": "x", "collection": ["mirrortube"], "license_url": "http://creativecommons.org/licenses/by/4.0/"}, "unknown"),
                        ("archive", {"id": "x"}, "unknown")):
    if F.judge(site, meta)[0] != cls:
        bad.append(f"{site} {meta}: {F.judge(site, meta)}")
fs = F.files("nasa:KSC-04012026-C4829", R)
if not any(f["name"].endswith("~orig.mp4") for f in fs) or not any(f["name"].endswith(".srt") for f in fs):
    bad.append(f"files nasa: {[f['name'] for f in fs]}")
ia = F.resolve("archive:NewsMaga00_9", R)
if ia["file"] != "50517.MPG" or ia["ext"] != ".mpg" or ia["kind"] != "video" or not ia["notes"]:
    bad.append(f"resolve archive: {ia['file']} {ia['ext']} {ia['notes']}")
wc = F.resolve("commons:File:SpaceX CRS-35 launch and jellyfish cloud.webm", R)
if "utm_" in wc["file_url"] or wc["author"] != "The Eloquent Peasant" or wc["license"] != "CC BY 4.0":
    bad.append(f"resolve commons: {wc['file_url']} {wc['author']} {wc['license']}")
for ref in ("http://example.org/a.mp4", "youtube:abc"):
    try:
        F.parse_ref(ref)
        bad.append(f"{ref} taken as a ref")
    except F.Usage:
        pass
if [F.frame_from(t, 30) for t in (0, 6.85, 4.1, 10.04)] != [0, 206, 123, 302] or F.frame_at(4.1, 30) != 123 or F.frame_at(0.0333, 30) != 0:
    bad.append("frame_from / frame_at: not the edit list's two functions")
from fractions import Fraction as Fr
if [str(F.snap(x)) for x in (Fr(19001, 317), Fr(2997, 100), Fr(25), Fr(144))] != ["60000/1001", "30000/1001", "25", "144"]:
    bad.append("snap: a Matroska copy's 19001/317 is 60000/1001, 29.97 is 30000/1001, an odd rate stays")
r = subprocess.run([sys.executable, "tools/assets/footage.py", "search", "commons", "rocket launch", "--type", "video", "-n", "6", "--json", "--offline", fr],
                   capture_output=True, text=True)
j = json.loads(r.stdout or "{}")
if r.returncode or j.get("version") != 1 or len(j.get("results", [])) != 2 or j["policy"] != "strict" or [x["taken"] for x in j["results"]] != [True, False]:
    bad.append(f"search --json: exit {r.returncode} {r.stdout[:200]} {r.stderr[-200:]}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
