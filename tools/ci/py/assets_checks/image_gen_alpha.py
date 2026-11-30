import json, subprocess, sys
sys.path.insert(0, "tools")
from assets import budget
p, c, bad = sys.argv[1], json.loads(sys.argv[2]), []
if not (0.14 < c["opaque"] < 0.19) or c["spill"] > 4 or c["record"]["id"] != "sticker.cutout" or c["record"]["derived_from"] != "sticker" or c["record"]["aigc"] is not True:
    bad.append(f"the cutout: {c}")
fmt = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=pix_fmt", "-of", "csv=p=0", f"{p}/assets/genimg/sticker/image.cutout.png"], capture_output=True, text=True).stdout.strip()
if fmt != "rgba":
    bad.append(f"the cutout's pixels: {fmt}")
R = [x["id"] for x in json.load(open(f"{p}/assets/ledger.json", encoding="utf-8"))["assets"]]
if R != ["sq", "sticker", "sticker.cutout", "two-1", "two-2"]:
    bad.append(f"the records: {R}")
if budget.spent(p).get("USD", 0):   # replays: nothing held or spent, a blocked one neither
    bad.append(f"the spend of replays: {budget.spent(p)}")
print("\n".join(bad)); sys.exit(1 if bad else 0)
