"""Every place in this repository that reads a service's key goes through tools/keys.py, which takes the environment's
first and else the one saved on this computer (a test of tools/ci.sh's static_checks; not a bin/vh command).

usage: python3 tools/ci/py/static_checks/keyreads.py

Searched: the code under bin/, tools/, engines/, components/ and styles/ (tests, fixtures and node_modules left out, and
showcase/: finished films' own scripts, kept as they were made; and this file, whose examples name keys). env_reads is
first tried on lines that read a key the ways the code once did, so a search that stopped finding them fails too.
Prints how many files it searched (exit 0), or what reads a key some other way (exit 1). It ran with Studio's settings
page until Studio left this repository (v0.11), and came back here.
"""
import re, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
import keys as K   # noqa: E402
SELF = "tools/ci/py/static_checks/keyreads.py"


def env_reads(rel, text, names):
    """The lines of one file that read a service's key from the environment, not through tools/keys.py: a key's name
    read anywhere (os.environ, getenv, "X" in os.environ, process.env, a shell's $X); and, in a file that has anything
    to do with keys (it names one, KEY_NAMES, KEY_OF, imports keys or reads modules.json's "keys"), any read of the
    environment by a name it does not spell, which could be a key's (os.environ.get(k), os.environ[var], getenv(x))."""
    k = "|".join(map(re.escape, names))
    lit = re.compile(r"""environ(?:\.get|\.pop|\.setdefault)?\(\s*["'](?:%s)["']|environ\[\s*["'](?:%s)["']\s*\](?!\s*=[^=])|getenv\(\s*["'](?:%s)["']"""
                     r"""|["'](?:%s)["']\s+(?:not\s+)?in\s+(?:os\.)?environ\b|process\.env(?:\.(?:%s)\b|\[\s*["'](?:%s)["'])"""
                     r"""|\$\{?(?:%s)\b|printenv\s+["']?(?:%s)\b""" % ((k,) * 8))
    shell = rel.endswith(".sh") or rel.startswith("bin/")
    dyn = re.compile(r"""(?:environ\.get|getenv)\(\s*(?!["'\s)])|environ\[\s*(?!["'])(?![^\]]*\]\s*=[^=])|(?<![\w"'])\w+\s+(?:not\s+)?in\s+(?:os\.)?environ\b(?![.\[])"""
                     r"""|process\.env\[\s*(?!["'])""" + (r"""|\$\{!|printenv\s+["$]""" if shell else ""))
    keyish = re.search(r"\b(?:%s|KEY_NAMES|KEY_OF)\b|^\s*(?:import keys|from keys import)\b|\bimport keys as\b|get\(\s*[\"']keys[\"']\s*\)|\[[\"']keys[\"']\]" % k, text, re.M)
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        if lit.search(line) or (keyish and dyn.search(line) and (rel, line.strip()) not in ENV_READS_OK):
            out.append(f"{rel}:{i}")
    return out


# a read of the environment by a name the line does not spell, in a file that has to do with keys, that reads no key
ENV_READS_OK = {
    ("tools/audio/tts.py", "raw = os.environ.get(key)"),   # MINIMAX_TTS_SPEED / _VOL / _PITCH (minimax_settings)
    ("tools/audio/tts.py", 'penv = {k: os.environ.get(k) for k in MINIMAX_ENV} if a.provider == "minimax" else {}'),   # MINIMAX_TTS_MODEL and the three above
    ("tools/doctor.py", 'at = os.environ.get(ck["env"]) if ck.get("env") else None'),   # where a program is (modules.json's check.env)
    ("tools/doctor.py", 'model = os.environ.get(ck["hf_model"].get("env", ""), "") or ck["hf_model"]["default"]'),   # a model's id (QWEN_TTS_MODEL)
    ("tools/doctor.py", 'if p.get("base_env") and os.environ.get(p["base_env"]):'),   # a service's base address (MINIMAX_BASE_URL)
    ("tools/doctor.py", 'b = urllib.parse.urlsplit(os.environ[p["base_env"]])'),
}


TRIES = {   # each must be found
    "tools/doctor.py": 'import keys\n        r["keys"][k] = bool(os.environ.get(k))\n',
    "tools/audio/tts.py": 'KEY_OF = {}\n    key = os.environ.get(KEY_OF[a.provider].split()[0])\n',
    "tools/audio/x.py": 'KEY_OF = {}\nfor var in ("MINIMAX_TOKEN_PLAN_KEY", "MINIMAX_API_KEY"):\n    key = os.environ.get(var)\n',
    "tools/a.py": 'if "GEMINI_API_KEY" in os.environ:\n', "tools/b.py": 'k = os.getenv("DASHSCOPE_API_KEY")\n',
    "tools/c.py": 'k = os.environ["ELEVENLABS_API_KEY"]\n', "tools/c2.py": 'if os.environ["MINIMAX_API_KEY"] == "x": pass\n',
    "tools/d.mjs": 'const k = process.env.GEMINI_API_KEY;\n',
    "tools/e.sh": 'curl -H "x-goog-api-key: ${GEMINI_API_KEY}"\n', "bin/f": 'v=GEMINI_API_KEY; echo "${!v}"\n',
    "tools/g.py": 'from keys import KEY_NAMES\nprint({k: os.environ.get(k) for k in KEY_NAMES})\n',
}


def main():
    names = K.KEY_NAMES
    missed = [f for f, text in TRIES.items() if not env_reads(f, text, names)]
    if missed:
        print(f"the search misses a key read the way these did: {missed}")
        return 1
    try:
        files = subprocess.run(["git", "ls-files", "-z"], cwd=str(ROOT), capture_output=True, text=True, timeout=30, check=True).stdout.split("\0")
    except (OSError, subprocess.SubprocessError):
        files = [str(f.relative_to(ROOT)) for f in ROOT.rglob("*") if f.is_file()]
    bad, seen = [], 0
    for rel in files:
        top = rel.split("/")[0]
        if top not in ("bin", "tools", "engines", "components", "styles") or rel in ("tools/keys.py", SELF):
            continue
        name = rel.rsplit("/", 1)[-1]
        if name.startswith("test_") or "/fixtures/" in rel or "/node_modules/" in rel:
            continue
        if not (top == "bin" or re.search(r"\.(py|sh|bash|js|mjs|cjs|ts)$", name)):
            continue
        try:
            text = (ROOT / rel).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        seen += 1
        bad += env_reads(rel, text, names)
    if seen < 50:
        print(f"only {seen} files searched")
        return 1
    if bad:
        print(f"reads a key without tools/keys.py: {bad}")
        return 1
    print(f"{seen} files searched: every read of a service's key goes through tools/keys.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
