import sys; sys.path.insert(0, "tools"); import speccheck as s
print(s.duration_tag({"DURATION-eng": "00:00:03.000000000"}), s.duration_tag({"ENCODER": "x", "DURATION": "N/A"}))
