import re
css = open("tools/review_ui/ui.css", encoding="utf-8").read()
js = open("tools/review_ui/ui.js", encoding="utf-8").read()
def block(sel):
    m = re.search(re.escape(sel) + r"\{(.*?)\}", css, re.S)
    return dict((k, v.strip()) for k, v in re.findall(r"--([\w-]+):([^;}]+)", m.group(1))) if m else {}
base = block(":root,:root[data-theme=darkfield]")
themes = {"darkfield": base, "prism": dict(base, **block(":root[data-theme=prism]")), "bridge": dict(base, **block(":root[data-theme=bridge]"))}
def rgb(v, t, bg=None):
    v = v.strip()
    m = re.fullmatch(r"var\(--([\w-]+)\)", v)
    if m: return rgb(t[m.group(1)], t, bg)
    if v.startswith("#"):
        h = v[1:] if len(v) > 4 else "".join(c * 2 for c in v[1:])
        return [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    m = re.fullmatch(r"rgba\((\d+),(\d+),(\d+),([\d.]+)\)", v.replace(" ", ""))
    c, a = [int(x) / 255 for x in m.groups()[:3]], float(m.group(4))
    return [x * a + y * (1 - a) for x, y in zip(c, bg)]
def lum(c):
    c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
low = []
for name, t in themes.items():
    if not t or "bg" not in t:
        low.append(f"no {name} block"); continue
    for k, ground in [(k, "bg") for k in ("ink", "ink-2", "ink-3", "you", "agent", "live", "wait", "ok")] + [("on-pic", "pic")]:
        g = rgb(t[ground], t, rgb(t["bg"], t))
        a, b = sorted((lum(rgb(t[k], t, g)), lum(g)))
        r = (b + 0.05) / (a + 0.05)
        if r < 4.5: low.append(f"{name} --{k} {r:.2f}:1")
if 'DEFAULT_THEME = "darkfield"' not in js or 'THEMES = ["darkfield", "prism", "bridge"]' not in js:
    low.append("ui.js: THEMES and DEFAULT_THEME")
stray = []
for f, text in (("ui.css", css),):
    rules = re.sub(r"/\*.*?\*/", "", re.sub(r":root(,:root)?(\[data-theme=\w+\])?\{.*?\}", "", text, flags=re.S), flags=re.S)
    stray += [f"{f} {x}" for x in re.findall(r"#[0-9a-fA-F]{3,8}\b|rgba?\([^)]*\)", rules)]
print("; ".join(low + ([f"{len(stray)} colour(s) outside the variables: {', '.join(stray[:4])}"] if stray else [])))
