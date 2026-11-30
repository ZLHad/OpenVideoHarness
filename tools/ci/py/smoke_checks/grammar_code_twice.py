import sys; sys.path.insert(0, "tools"); import recipes as R
lib = R.load_library(); p, fm = lib["close-up"]; lib["ci-twin"] = (p.with_name("ci-twin.md"), dict(fm, id="ci-twin"))
print(sum("code 'CU' is" in x for x in R.library_checks(lib)))
lib = R.load_library(); p, fm = lib["close-up"]; lib["close-up"] = (p, dict(fm, name="近写"))
print(sum("the close-up row is" in x for x in R.library_checks(lib)))
