import os, sys, tempfile
sys.path.insert(0, "tools")
from assets import fetch
d = tempfile.mkdtemp()
try:
    fetch.Record(d).open("https://example.org/f.wav?X-Amz-Signature=abc")
    print("a signed URL was recorded")
except fetch.FetchError as e:
    print("" if "not recorded" in str(e) and "abc" not in str(e) and not os.listdir(d) else f"Record: {e} {os.listdir(d)}")
except OSError as e:
    print(f"Record went to the network: {e}")
