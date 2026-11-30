import json, subprocess, sys
f = sys.argv[1]
st = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=codec_name,profile,nb_frames,pix_fmt,color_space",
                                "-of", "json", f], capture_output=True, text=True).stdout)["streams"][0]
px = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vf", "select=eq(n\\,30)", "-frames:v", "1", "-f", "rawvideo", "-pix_fmt", "rgba", "-"], capture_output=True).stdout
at = lambda x, y: tuple(px[(y * 320 + x) * 4:(y * 320 + x) * 4 + 4])   # noqa: E731
side = json.load(open(f + ".render.json"))
ok = (st["codec_name"], st["profile"], st["nb_frames"], st["color_space"]) == ("prores", "4444", "75", "bt709") and st["pix_fmt"].startswith("yuva444p")
ok = ok and at(5, 5)[3] == 0 and at(150, 80)[3] == 255 and abs(at(150, 80)[0] - 0xdc) <= 2 and side.get("alpha") is True and side["encoder"]["codec"] == "prores_ks"
ok = ok and "crf" not in side["encoder"] and "preset" not in side["encoder"]   # x264's settings do not apply to ProRes
ok = ok and side["encoder"]["qscale"] == 6 and side["encoder"]["alpha_bits"] == 8   # without these, prores_ks gives colour 20 times its budget and alpha 16 lossless bits
sys.exit(0 if ok else 1)
