"""bin/vh versions audit on two real patches in place of a film with sound (render_checks' proxy project): each against the
film it came from, then both at once. The frames asked for changed; those drawn again only to reach the keyframes are
beside and close; the rest is proven by its packets; the sound is the film's own, packet for packet. Prints what is not so.

usage: python3 patch_audit.py <project>
"""
import json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
P = sys.argv[1]


def versions(*args):
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "versions.py"), *args, "--json"], capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"versions {' '.join(args)}: exit {r.returncode}: {(r.stderr or r.stdout)[-400:]}")
    return json.loads(r.stdout)


L = versions(P)
patches = [v for v in L["versions"] if v.get("made_by") == "patch" and v.get("film") == "out/final.mp4"]
if len(patches) != 2:
    sys.exit(f"two patches of out/final.mp4, not {[(v['id'], v.get('made_by'), v.get('film')) for v in L['versions']]}")
bad = []


def check(a, b, spans, drawn, name, packets=True):
    args = ["audit", P, a, b] + [x for s, e in spans for x in ("--span", f"{s}-{e}")]
    r = versions(*args)
    pic, snd = r["picture"], r["sound"]
    beside = [g for g in pic["regions"] if g["where"] != "asked"]
    if not (pic["asked"] and pic["asked"]["changed"] is True):
        bad.append(f"{name}: the frames asked for did not change: {pic['asked']}")
    if pic["verdict"] != "unchanged" or any(g["where"] != "beside" or g["kind"] != "close" for g in beside):
        bad.append(f"{name}: outside what was asked, not only frames drawn again and close: {pic['verdict']} {beside}")
    if not pic["redrawn"] or sorted(pic["redrawn"]["frames"]) != sorted(drawn):
        bad.append(f"{name}: the record's windows {pic['redrawn']}, not {drawn}")
    if packets and not any(c["how"] == "packets" for c in pic["checked"]):
        bad.append(f"{name}: nothing proven by its packets: {pic['checked']}")
    if not snd or (snd["verdict"], snd["exact"], snd["checked"][:1] and snd["checked"][0]["how"]) != ("unchanged", True, "packets"):
        bad.append(f"{name}: the sound is not the film's own packet for packet: {snd and (snd['verdict'], snd['exact'], snd['regions'][:3], snd['checked'])}")
    if (r["a"]["version"], r["b"]["version"]) != (a, b) or not r["timeline"]["same"]:
        bad.append(f"{name}: {r['a']['version']} → {r['b']['version']}, timeline {r['timeline']}")


for p in patches:
    check(p["from"], p["id"], p["changed"]["seconds"], p["changed"]["drawn"], f"{p['from']} → {p['id']}")
first, last = patches
if last["from"] != first["id"]:
    bad.append(f"the second patch is from {last['from']}, not {first['id']}")
else:
    check(first["from"], last["id"], first["changed"]["seconds"] + last["changed"]["seconds"],
          first["changed"]["drawn"] + last["changed"]["drawn"], f"{first['from']} → {last['id']} (both patches)",
          packets=False)   # the GOP after the last one drawn again is decoded: an open GOP could lean on the one before
print("\n".join(bad) if bad else "ok")
sys.exit(1 if bad else 0)
