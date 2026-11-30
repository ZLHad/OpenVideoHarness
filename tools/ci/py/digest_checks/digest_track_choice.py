import sys; sys.path.insert(0, "tools"); from scout import digest
P = lambda info, lang=None: (lambda r: (r[0], r[1], bool(r[2])))(digest.pick_track(info, lang))
ok = P({"language": "en-US", "subtitles": {"en": [], "fr": []}}) == ("subtitles", "en", False)        # en-US is en
ok = ok and P({"language": "en", "subtitles": {"en": [], "zh-Hans": []}}, "zh") == ("subtitles", "zh-Hans", True)   # a translation, marked
ok = ok and P({"language": "en", "subtitles": {"en": []}}, "zh") == ("subtitles", "en", True)       # no zh: the words as spoken
ok = ok and P({"subtitles": {"danmaku": [], "ai-zh": []}}) == ("ai", "ai-zh", True)                # Bilibili AI subtitles: machine
ok = ok and P({"language": "en", "automatic_captions": ["en-orig", "en", "zh-Hans"]}) == ("automatic", "en-orig", True)
ok = ok and P({"language": "en", "automatic_captions": ["en-orig", "zh-Hans"]}, "zh")[0] is None    # a machine translation refused
ok = ok and "danmaku" in digest.pick_track({"subtitles": {"danmaku": []}}, None)[2]
sys.exit(0 if ok else 1)
