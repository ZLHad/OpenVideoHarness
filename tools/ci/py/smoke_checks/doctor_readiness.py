import sys; sys.path.insert(0, "tools"); import doctor as d
ok = lambda n, **k: dict({"name": n, "state": "ok", "install": f"get {n}"}, **k)
mods = [ok("node"), ok("ffmpeg"), ok("python3"), ok("uv"), ok("chrome"), ok("chrome-headless-shell", state="missing"), ok("claude-code"), ok("codex", state="missing"),
        ok("qwen3-tts", state="missing"), ok("mlx-audio")]
nob = [{"name": "browser", "state": "missing"}]; nofont = nob + [{"name": "fonts", "state": "missing"}]
r = []
r.append(d.first_film(mods, nob, "darwin-arm64"))                                                     # the first render brings its own Chrome
mods2 = [dict(m, state="missing") if m["name"] in ("uv", "claude-code") else m for m in mods]
r.append(d.first_film(mods2, nofont, "linux-arm64", libs=([], True)))                                 # no uv, no browser, no agent
r.append(d.first_film(mods, nofont, "linux-x86_64", env={"LANG": "zh_CN.UTF-8"}, libs=([], True)))  # zh, no Chinese font
r.append(d.first_film(mods, nofont, "linux-x86_64", env={"LANG": "en_US.UTF-8"}, libs=([], True)))  # en: said, still ready
r.append(d.first_film(mods, nob, "linux-x86_64", env={}, libs=(["libnss3.so", "libnspr4.so"], True)))
r.append(d.first_film(mods, nob, "linux-x86_64", env={}, libs=([], False)))
mods3 = [dict(m, state="outdated", version="1.0") if m["name"] == "claude-code" else m for m in mods]
r.append(d.first_film(mods3, nob, "darwin-arm64"))
print(" ".join(st for _, st in r))
for lines, _ in r: print("\n".join(lines)); print("--")
