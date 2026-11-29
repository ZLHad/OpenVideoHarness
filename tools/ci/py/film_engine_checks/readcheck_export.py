import json, pathlib, shlex, subprocess, sys
bash, root, tmp = sys.argv[1:]
p = pathlib.Path(tmp) / "readcheck args"; p.mkdir()
(p / "film.html").write_text('<!doctype html><head><meta name="viewport" content="width=320,height=180"></head><script>'
    'window.film={duration:4,frame(){},texts:[{id:"label",text:"CLAUDE.md router",start:0,end:1.6},'
    '{id:"short",text:"Too short",start:2,end:2.3}]};</script>', encoding="utf-8")
(p / "BRIEF.md").write_text("# BRIEF\n- Pace: relaxed\n", encoding="utf-8")
(p / "out").mkdir(); default = p / "out" / "texts.json"
manual = '[{"text":"hand edited","start":0,"end":3}]'; default.write_text(manual, encoding="utf-8")
cmd = [bash, str(pathlib.Path(root) / "bin" / "vh"), "readcheck"]
def run(args, code):
    r = subprocess.run(cmd + list(map(str, args)), capture_output=True, text=True)
    assert r.returncode == code, (args, r.returncode, r.stdout, r.stderr)
    return r.stdout + r.stderr
def exported(file):
    assert [i["id"] for i in json.loads(file.read_text(encoding="utf-8"))] == ["label", "short"], file
out = run([p], 1)
assert "WARN label" in out and "FAIL short" in out and "Pace in" in out, out
assert default.read_text(encoding="utf-8") == manual
run([p, "--export"], 2)
assert default.read_text(encoding="utf-8") == manual
out = run(["--export", p, "--force"], 0); exported(default)
assert "exported; check it with" in out and "FAIL short" not in out and "--pace" not in out, out
outside = pathlib.Path(tmp) / "outside export.json"
out = run([p, "--export", "--out", outside], 0); exported(outside)
hint = out.split("check it with ")[1].strip()
assert hint == "bin/vh readcheck " + shlex.quote(str(outside)) + " --pace relaxed", out
out = run(shlex.split(hint)[2:], 1)
assert "pace relaxed, --pace" in out and "WARN label" in out, out
r = subprocess.run([sys.executable, str(pathlib.Path(root) / "tools" / "readcheck.py"), "--browser", "", str(p)], capture_output=True, text=True)
assert r.returncode == 2 and "CHROME_PATH" in r.stderr and "run it as bin/vh" not in r.stderr, (r.returncode, r.stderr)
bare = pathlib.Path(tmp) / "readcheck no texts"; bare.mkdir()
(bare / "film.html").write_text('<!doctype html><head><meta name="viewport" content="width=320,height=180"></head><script>'
    'window.film={duration:2,frame(){}};</script>', encoding="utf-8")
out = run([bare], 2)
assert "gives no window.film.texts" in out and "NOT CHECKED" in out, out
saved = default.read_bytes()
custom = pathlib.Path(tmp) / "outside project.json"
out = run(["--out", custom, p], 1); exported(custom)
assert "Pace in" in out and "WARN label" in out, out
out = run([p, "--out", custom], 2)
assert "exists" in out and "--force" in out, out
run([p / "film.html", "--out", custom, "--force", "--pace", "brisk"], 1)
folder = pathlib.Path(tmp) / "export folder"; folder.mkdir()
run(["--out=" + str(folder), "--export", p], 0); exported(folder / "texts.json")
invalid = p / "invalid.json"
run([p, "--export", "--out", invalid, "--pace", "fast"], 2)
assert not invalid.exists()
# Two distinct outputs stay distinct; two writers to the same output have one success and one refusal (exclusive create).
for names, codes in ((["one.json", "two.json"], [0, 0]), (["shared.json", "shared.json"], [0, 2])):
    procs = [(p / name, subprocess.Popen(cmd + [str(p), "--export", "--out", str(p / name)],
             stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)) for name in names]
    got = []
    for f, proc in procs:
        stdout, stderr = proc.communicate(); got.append(proc.returncode)
        assert proc.returncode in codes, (stdout, stderr)
        exported(f)
    assert sorted(got) == codes, got
assert default.read_bytes() == saved
print("canvas-film readcheck: export/check, custom outputs, original Pace (in the export hint too), --force, concurrent writers, a page with no texts, no browser")
