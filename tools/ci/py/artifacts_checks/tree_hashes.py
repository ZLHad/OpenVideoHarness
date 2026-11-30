import hashlib, os, sys
for d, _, fs in sorted(os.walk(sys.argv[1])):
    for f in sorted(fs):
        print(os.path.join(d, f), hashlib.sha256(open(os.path.join(d, f), "rb").read()).hexdigest())
