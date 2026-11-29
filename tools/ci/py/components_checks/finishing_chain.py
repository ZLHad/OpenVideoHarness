import re, sys
s = open(sys.argv[1], encoding="utf-8").read()
m = re.search(r"<!-- finish-chain:[^>]*-->\n```bash\n(.*?)```", s, re.S)
open(sys.argv[2], "w").write(m.group(1) if m else "exit 9\n")
