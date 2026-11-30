import sys; sys.path.insert(0, "tools"); import recipes as R
lib = R.load_library(); p, fm = lib["hold-confirm"]; lib["hold-confirm"] = (p, dict(fm, one_liner=fm["one_liner"] + "，再停一拍"))
print(sum("the hold-confirm row differs from its card in its one-liner" in x for x in R.library_checks(lib)))
text = (R.LIB / "README.md").read_text(encoding="utf-8"); row = next(l for l in text.splitlines() if l.startswith("| [hold-confirm]"))
lib = R.load_library(); rows = lambda new: R.library_checks(lib, text.replace(row, new))
print(sum("the hold-confirm row differs from its card in its spacing (one-liner)" in x for x in rows(row.replace(" | ", " |  ", 1))))
print(sum("the hold-confirm row differs from its card in its one-liner" in x for x in rows(row.replace("按住", "按下", 1) + "  ")))
print(sum("hold-confirm" in x for x in rows(row)))
