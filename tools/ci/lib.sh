# shellcheck shell=bash
# lib.sh: the helpers the groups of tools/ci.sh call (tools/ci/groups/), sourced by tools/ci.sh before them. Only
# functions: each check's time and its ✓, ✗ or skip (on the counters tools/ci.sh sets: fails, skipped, CI_TIMES,
# CI_LAST, CI_NOW), a missing Chrome or WebGL, the tracked files, bin/vh, and what more than one group uses

clock() { local r=${EPOCHREALTIME:-}; if [ -n "$r" ]; then r=${r//[.,]/}; CI_NOW=$((10#$r / 1000)); else CI_NOW=$((SECONDS * 1000)); fi; }
took() { local m=${1%%$'\n'*}; clock; CI_TIMES+=("$((CI_NOW - CI_LAST))	${m:0:110}"); CI_LAST=$CI_NOW; }
ok() { took "$*"; printf '\033[32m✓\033[0m %s\n' "$*"; }
bad() { took "$*"; printf '\033[31m✗\033[0m %s\n' "$*"; fails=$((fails + 1)); }
skip() { took "$1"; printf '\033[33m-\033[0m %s (skipped: %s)\n' "$1" "$2"; skipped="$skipped${skipped:+, }$1"; }
no_chrome() { # no_chrome <what>: what needs a headless Chrome and found none. Here a skip; on CI (CI=true) a failure: every
  # runner has one, and a skip there would pass a run that drew nothing
  if [ "${CI:-}" = true ]; then bad "$1: no Chrome, Chromium or chrome-headless-shell on this CI runner, and the page tools need one"
  else skip "$1" "no Chrome, Chromium or chrome-headless-shell"; fi
}
no_webgl() { # no_webgl <what>: the Three.js layer got no WebGL2, even with --soft-gl. Here a skip; on CI (CI=true) a
  # failure, as no_chrome: GitHub's runners draw it in software, and a skip there would pass a run that drew nothing
  if [ "${CI:-}" = true ]; then bad "$1: no WebGL2 for the Three.js layer on this CI runner, even with --soft-gl"
  else skip "$1" "no WebGL here even with --soft-gl"; fi
}
files() { git ls-files "$@" | grep -v -E '^references/|(^|/)node_modules/|\.min\.js$'; }
stops_line() { # stops_line <project> <value>: the BRIEF's Stops line set to it ("1, 2, 3": a film that stops at its storyboard too)
  python3 -c 'import re, sys; f = sys.argv[1] + "/BRIEF.md"; s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(re.sub(r"(?m)^- Stops: \S+", "- Stops: " + sys.argv[2], s, count=1))' "$1" "$2"
}

vh() { "$VH_BASH" "$ROOT/bin/vh" "$@"; }

hf_standin() { # hf_standin <folder>: an npx that scaffolds as hyperframes init does and an npm with nothing to do, for a check of
  # bin/vh new that needs a scaffold, not the network
  mkdir -p "$1"
  printf '#!/bin/sh\nmkdir -p hf\nprintf "<!doctype html><html></html>" > hf/index.html\nprintf "{}" > hf/hyperframes.json\n' > "$1/npx"
  printf '#!/bin/sh\nexit 0\n' > "$1/npm"
  chmod +x "$1/npx" "$1/npm"
}

px_are() { # px_are <png> <python condition> x,y …: true when the condition holds over P (the points' (r, g, b), in order), w and
  # h, with near(p, q) (each channel within 3); else it says what it saw. An 8-bit PNG as Chrome writes one: no ffmpeg needed
  python3 - "$@" <<'PY'
import struct, sys, zlib
f, cond, pts = sys.argv[1], sys.argv[2], sys.argv[3:]
d = open(f, "rb").read(); i = 8; idat = b""
while i < len(d):
    n, kind = struct.unpack(">I4s", d[i:i + 8]); body = d[i + 8:i + 8 + n]; i += 12 + n
    if kind == b"IHDR": w, h, depth, ctype = struct.unpack(">IIBB", body[:10])
    if kind == b"IDAT": idat += body
bpp = {2: 3, 6: 4}[ctype]; raw = zlib.decompress(idat); stride = w * bpp; rows, prev = [], bytearray(stride)
for y in range(h):   # undo the PNG filters (8-bit, not interlaced)
    flt, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
    for x in range(stride):
        a = line[x - bpp] if x >= bpp else 0; b = prev[x]; c = prev[x - bpp] if x >= bpp else 0
        p = a + b - c; pr = a if abs(p - a) <= abs(p - b) and abs(p - a) <= abs(p - c) else b if abs(p - b) <= abs(p - c) else c
        line[x] = (line[x] + (0, a, b, (a + b) // 2, pr)[flt]) & 255
    rows.append(line); prev = line
P = [tuple(rows[y][x * bpp:x * bpp + 3]) for x, y in (map(int, q.split(",")) for q in pts)]
near = lambda p, q: all(abs(u - v) <= 3 for u, v in zip(p, q))   # noqa: E731
sys.exit(0 if eval(cond, {"P": P, "w": w, "h": h, "near": near}) else f"{f}: {w}x{h}, at {pts}: {P}")
PY
}

film_chrome() {   # film_chrome: whether the page tools find a headless Chrome (asked of a page that is not there: none starts)
  case $(vh frames "$ROOT/tools/film/fixture/no-such-page.html" --at 0 2>&1) in *"needs a headless Chrome"*) return 1 ;; esac
}
