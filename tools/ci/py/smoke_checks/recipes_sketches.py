import sys; sys.path.insert(0, "tools"); import recipes as R
lib = R.load_library(); p, fm = lib["button-to-player"]
lib["button-to-player"] = (p, {**fm, "sketch_sha": "000000000000"})
R.SHEET_MAX_KB = 1
probs = R.library_checks(lib)
print("stale" if any("button-to-player.md: its sketch changed since its sheet" in x for x in probs) else "no stale", "big" if any("button-to-player.jpg" in x and "at most 1 kB" in x for x in probs) else "no big")
