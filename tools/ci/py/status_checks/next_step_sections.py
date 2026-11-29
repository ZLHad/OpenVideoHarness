import sys
sys.path.insert(0, "tools")
import know, status
bad = [t for t in status.READS if (know.show(t)[1] is None if "#" in t else know.show(t)[0] is None)]
print("; ".join(bad))
