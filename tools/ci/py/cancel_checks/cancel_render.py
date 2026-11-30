import json, sys
rec = json.loads(sys.argv[1])
r = rec["runs"][0]
end = [json.loads(x) for x in open(sys.argv[2], encoding="utf-8") if '"end"' in x][-2]   # (the last: this cancel's own)
sys.exit(0 if r["state"] == "cancelled" and r["exit"] == 130 and "chunks are kept" in (r["kept"] or "") and end["cmd"] == "render" and end["cancelled"] is True and end["exit"] == 130 else 1)
