import hashlib, json, sys
fp, want = sys.argv[1], hashlib.sha256(open(sys.argv[2], "rb").read()).hexdigest()
got = [json.load(open(f"{fp}/assets/footage/{c}/clip.json", encoding="utf-8"))["from"]["sha256"] for c in ("cam-x", "cam-y")]
sys.exit(0 if got == [want, want] else 1)
