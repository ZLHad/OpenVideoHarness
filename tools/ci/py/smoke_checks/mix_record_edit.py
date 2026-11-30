import json, os, sys
sys.path.insert(0, os.path.join(os.environ["ROOT"], "tools")); from audio import mixstate as M
d = sys.argv[1]; mix = os.path.join(d, "mix.wav"); inputs = [{"path": "audio/voiceover.zh.wav", "sha256": M.digest(os.path.join(d, "audio/voiceover.zh.wav"))}]
args = ["voice=audio/voiceover.zh.wav", "edit=edit.json"]
json.dump({"version": 1, "status": "complete", "args": args, "args_sha256": M.json_hash(args), "inputs": inputs, "inputs_sha256": M.json_hash(inputs),
           "output_sha256": M.digest(mix)}, open(mix + ".mix.json", "w"))
