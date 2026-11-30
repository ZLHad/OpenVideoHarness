import os, sys
sys.path.insert(0, os.path.join(os.environ["ROOT"], "tools")); from audio import qa
o, _, _ = qa.scan("cut-mix.wav", {}, 1.0, None, alone={"voice": "audio/voiceover.zh.wav", "changed": []})
print(next(x for x in o if x.startswith("[2] dropouts")))
