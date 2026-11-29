import json, subprocess, sys
t = sys.argv[1]
sys.path.insert(0, "tools"); import styles
shell = open("styles/_swatch/index.html", encoding="utf-8").read()
def page(folder, aspect):
    sp = styles.spec_of(json.load(open(f"{folder}/tokens.json", encoding="utf-8")), aspect)
    return json.loads(dict(l.split("=", 1) for l in styles.spec_shell(sp).splitlines())["PAGE_SPEC"].strip("'"))
one = styles.stage_page(shell, "demo", page("styles/ink-wash", "landscape"))
bad = []
if [l for l in one.splitlines() if "__swatchSpec" not in l] != shell.splitlines(): bad.append("a spec-1 page differs from the shell by more than the spec line")
two = styles.stage_page(shell, "demo", page("styles/_swatch/demo", "portrait"))
for want in ('data-width="1080" data-height="1920"', 'data-duration="8"', "width: 1080px; height: 1920px", '<canvas id="c" width="1080" height="1920">', '"aspect":"portrait"'):
    if want not in two: bad.append(f"the portrait page has no {want}")
open(f"{t}/spec.json", "w").write(json.dumps(page("styles/_swatch/demo", "portrait")))
print("; ".join(bad))
sys.exit(1 if bad else 0)
