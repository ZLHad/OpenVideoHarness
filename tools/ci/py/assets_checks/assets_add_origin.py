import json, sys
o = [json.loads(x)["record"]["source"]["origin"] if "record" in json.loads(x) else json.loads(x)["source"]["origin"] for x in sys.argv[1:4]]
sys.exit(0 if o == ["self", "self", "download"] else 1)
