import os, sys, time
for f, d in zip(sys.argv[1:], (10, 20, 20)): os.utime(f, (time.time() + d,) * 2)
