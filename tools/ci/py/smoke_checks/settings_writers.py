import json, os, subprocess, sys, time
sys.path.insert(0, "tools"); import settings
first = ("import sys, time; sys.path.insert(0, 'tools'); import settings\n"
         "with settings.locked():\n    d = settings.load(); open(sys.argv[1], 'w').close(); time.sleep(1.0); d['a'] = 1; settings._write(d)\n")
flag = os.path.join(os.environ["XDG_CONFIG_HOME"], "held"); os.makedirs(os.environ["XDG_CONFIG_HOME"], exist_ok=True)
pa = subprocess.Popen([sys.executable, "-c", first, flag])
while not os.path.exists(flag): time.sleep(0.01)
settings.update({"b": 1}); pa.wait()
d = json.load(open(settings.path())); out = [d.get("a"), d.get("b")]
settings.update({"mirror": "cn"}); settings.update({"mirror": None, "studio_theme": "dark"}); d = json.load(open(settings.path()))
out += [d.get("mirror"), d.get("studio_theme"), d.get("version")]
mine = settings.set_mirror("cn", "a test"); subprocess.run([sys.executable, "tools/settings.py", "mirror", "off"], capture_output=True)
cmd_off = {k: v for k, v in json.load(open(settings.path())).items() if k.startswith("mirror")}
settings.set_mirror("off"); fn_off = {k: v for k, v in json.load(open(settings.path())).items() if k.startswith("mirror")}
out += [mine.get("mirror"), cmd_off == fn_off]
p = settings.path(); p.write_text('{"mirror": "cn", "studio_theme": "da'); r = subprocess.run([sys.executable, "tools/settings.py", "mirror", "auto"], capture_output=True, text=True)
out += [p.with_name("settings.json.bad").read_text().startswith('{"mirror": "cn"'), "kept as settings.json.bad" in r.stderr, settings.mirror()]
p.write_text('{"version": 2, "mirror": "off"}'); r = subprocess.run([sys.executable, "tools/settings.py", "mirror", "cn"], capture_output=True, text=True)
out += [r.returncode, json.loads(p.read_text())["version"], "newer" in r.stderr]
p.write_text('{"version": 1, "x": {"mirror": "cn"}}'); out += [subprocess.run(["bash", "bin/vh", "settings", "mirror", "--get"], capture_output=True, text=True).stdout.strip()]
clean = {k: v for k, v in os.environ.items() if k not in ("OVH_MIRROR", *(r["variable"] for r in settings.mirrors() if r["variable"]))}
out += [all(v is None for v in json.loads(subprocess.run(["bash", "bin/vh", "settings", "--json"], capture_output=True, text=True, env=clean).stdout)["environment"].values())]
out += [str(settings.path()).startswith(os.environ["XDG_CONFIG_HOME"]),
        subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'tools'); import settings; print(settings.path())"],
                       capture_output=True, text=True, env=dict(os.environ, XDG_CONFIG_HOME="rel")).stdout.strip() == os.path.join(os.environ["HOME"], ".config/ovh/settings.json")]
ro = os.path.join(os.environ["XDG_CONFIG_HOME"], "..", "ro2"); os.makedirs(ro); os.chmod(ro, 0o555)
r = subprocess.run([sys.executable, "tools/settings.py", "mirror", "cn"], capture_output=True, text=True, env=dict(os.environ, XDG_CONFIG_HOME=os.path.abspath(ro)))
os.chmod(ro, 0o755); out += [r.returncode, "Traceback" in r.stderr, "could not be kept" in r.stderr]
print(*out)
