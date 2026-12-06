"""Source checks for direct API key reads, shared by Core CI and content packs."""
import re

SECRET_NAME = re.compile(r"\b[A-Z][A-Z0-9_]*_(?:API_KEY|ACCESS_TOKEN|AUTH_TOKEN|SECRET_KEY)\b")


def env_reads(rel, text, names, *, allowed=()):
    """The lines of one file that read a service's key from the environment, not through tools/keys.py: a key's name
    read anywhere (os.environ, getenv, "X" in os.environ, process.env, a shell's $X); and, in a file that has anything
    to do with keys (it names one, KEY_NAMES, KEY_OF, imports keys or reads modules.json's "keys"), any read of an
    environment variable whose name is computed."""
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
        if lit.search(line) or (keyish and dyn.search(line) and (rel, line.strip()) not in allowed):
            out.append(f"{rel}:{i}")
    return out
