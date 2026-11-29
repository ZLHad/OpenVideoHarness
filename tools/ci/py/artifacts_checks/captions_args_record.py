import json, sys
p = sys.argv[1]
args = json.load(open(f"{p}/audio/captions.args.json"))
caps = json.load(open(f"{p}/audio/captions.json"))
sys.exit(0 if args["version"] == 1 and args["timeline"] == "audio/timeline.zh.json" and len(args["timeline_sha256"]) == 64 and args["zh_max"] == 16 and isinstance(caps, list) and "version" not in caps[0] else 1)
