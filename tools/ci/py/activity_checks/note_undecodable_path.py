import os, sys; sys.path.insert(0, "tools"); import activity
activity.note("made", [os.fsdecode(os.fsencode(sys.argv[1]) + b"/out/x\xff.wav")])
