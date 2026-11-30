import json, sys
now = [l["tempo"] for l in json.load(open(sys.argv[1]))["pace"]["lines"]]; last = [float(v) for v in sys.argv[2].split()]
sys.exit(0 if all(abs(n - min(1.18, l * 1.1)) < 1e-3 for n, l in zip(now, last)) else 1)
