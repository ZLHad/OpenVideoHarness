import contextlib, io, os, subprocess, sys, time
code = ("import contextlib, io, sys, time, os; sys.path.insert(0, 'tools/audio'); import firstuse; d = sys.argv[1]; os.makedirs(d, exist_ok=True)\n"
        "with contextlib.redirect_stdout(io.StringIO()):\n"
        "    st = firstuse.show_progress(1.8, every=0.2, folder=d)\n"
        "    for i in range(3): open(os.path.join(d, f'x{i}'), 'wb').write(b'0' * 100_000_000); time.sleep(0.35)\n"
        "    st.set()\n")
r = subprocess.run([sys.executable, "-c", code, sys.argv[1]], capture_output=True, text=True)
print(r.stdout.count("model:"))
