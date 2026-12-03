# shellcheck shell=bash

# bin/vh frames (tools/film): frames drawn through the page contract (engines/CONTRACT.md) on its fixtures, with
# whatever headless Chrome the machine has; determinism on them, the frame timeouts, a browser stuck on its way out.
# render_checks and film_engine_checks take the page tools further (three groups, so the shards can share them out)
film_checks() {
  local t a rc
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  a=$(vh frames tools/film/fixture --at 0.5,2.5 --out "$t/a" 2>&1); rc=$?
  case "$rc:$a" in 2:*"needs a headless Chrome"*) no_chrome "frames"; rm -rf "$t"; return ;; esac
  vh frames tools/film/fixture --at 2.5 --out "$t/b" >/dev/null 2>&1
  if [ $rc = 0 ] && cmp -s "$t/a/index-t0002.500.png" "$t/b/index-t0002.500.png" && printf '%s' "$a" | grep -q "read Math.random" \
     && python3 -c "import struct, sys; d = open(sys.argv[1], 'rb').read(); sys.exit(0 if struct.unpack('>II', d[16:24]) == (320, 180) else 1)" "$t/b/index-t0002.500.png"
  then ok "frames: a page's frame at t is the same after another frame or alone (the clock holds Math.random at t, and says so), at its meta viewport size; ready is called as a method"
  else bad "frames on its fixture (exit $rc): $(printf '%s' "$a" | tail -c 800)"; fi
  # a page project (bin/vh new --engine page) draws at its own frame, and textcheck checks it at that size: the page's
  # viewport and window.film, as the host takes them (not HyperFrames' data-width alone)
  vh new short pgf --engine page --dir "$t" >/dev/null 2>&1; p=$(ls -d "$t"/*-pgf 2>/dev/null)
  a=$(vh frames "$p" --at 1 --out "$t/pgf" 2>&1); rc=$?
  b=$(vh textcheck "$p" 2>&1); rc2=$?
  if [ $rc = 0 ] && [ $rc2 = 0 ] && printf '%s' "$b" | grep -q 'film.html · 1080x1920 ·' \
     && python3 -c "import struct, sys; d = open(sys.argv[1], 'rb').read(); sys.exit(0 if struct.unpack('>II', d[16:24]) == (1080, 1920) else 1)" "$t/pgf/film-t0001.000.png"
  then ok "a page project draws at its own frame (1080x1920), and textcheck checks it at that size"
  else bad "a page project: frames exit $rc ($(printf '%s' "$a" | tail -c 300)), textcheck exit $rc2 ($(printf '%s' "$b" | head -c 300))"; fi
  a=$(vh frames tools/film/fixture/throws.html --at 1,2.5 --out "$t/c" 2>&1); rc=$?
  case "$rc:$a" in 1:*"t=2.5 s"*"no picture after 2 s"*) ok "frames: a frame that throws exits 1 and names its t" ;; *) bad "frames on a throwing page: exit $rc: $(printf '%s' "$a" | tail -c 600)" ;; esac
  a=$(vh frames tools/film/fixture/late.html --at 1,2.5 --out "$t/c2" 2>&1); rc=$?
  case "$rc:$a" in 1:*"a late error"*) ok "frames: an error a frame leaves behind (a timer) still fails the run" ;; *) bad "frames on a late error: exit $rc: $(printf '%s' "$a" | tail -c 600)" ;; esac
  a=$(vh frames tools/film/fixture/loaderr.html --at 1 --out "$t/c3" 2>&1); rc=$?
  case "$rc:$a" in 1:*"while loading: failed to load missing.png"*) ok "frames: a request that fails while loading fails the run" ;; *) bad "frames on a failed load: exit $rc: $(printf '%s' "$a" | tail -c 600)" ;; esac
  a=$(vh frames tools/film/fixture/nofilm.html --at 1 --out "$t/d" 2>&1); rc=$?
  case "$rc:$a" in 2:*"no window.film"*) ok "frames: a page without window.film exits 2" ;; *) bad "frames on a page without the contract: exit $rc: $(printf '%s' "$a" | tail -c 600)" ;; esac
  # a frame that never comes back (from 1 s on its promise never settles) stops the run at --frame-timeout, naming its t,
  # with the frames before it written: not at the whole run's --timeout (600 s)
  mkdir -p "$t/hang" && sed 's|if (t >= 2) throw new Error("no picture after 2 s");|if (t >= 1) return new Promise(() => {});|' tools/film/fixture/throws.html > "$t/hang/index.html"
  s0=$SECONDS; a=$(vh frames "$t/hang" --at 0.5,1.5 --frame-timeout 5 --out "$t/hang/o" 2>&1); rc=$?
  case "$rc:$a" in 2:*"t=1.5 s: no picture after 5 s (--frame-timeout)"*) [ -s "$t/hang/o/index-t0000.500.png" ] && [ $((SECONDS - s0)) -lt 120 ] \
      && ok "frames: a frame that never returns stops the run at --frame-timeout (exit 2), naming its t, the frames before it kept" \
      || bad "frames on a frame that never returns: $((SECONDS - s0)) s, $(ls "$t/hang/o" 2>&1)" ;;
    *) bad "frames on a frame that never returns: exit $rc: $(printf '%s' "$a" | tail -c 600)" ;; esac
  # a raised --timeout raises a frame's cap with it (a page whose frames are that slow), unless --frame-timeout says otherwise
  a=$(vh frames tools/film/fixture --at 0.5 --timeout 300 --out "$t/ft" 2>&1); b=$(vh frames tools/film/fixture --at 0.5 --timeout 300 --frame-timeout 7 --out "$t/ft" 2>&1)
  case "$a|$b" in *"a frame may take 300 s (--timeout)"*"|"*"a frame may take 7 s (--frame-timeout)"*) ok "frames: --timeout alone is a frame's cap too; --frame-timeout wins" ;;
    *) bad "frames: a frame's cap from --timeout: $(printf '%s' "$a" | head -1) | $(printf '%s' "$b" | head -1)" ;; esac
  # the other page tools stop at --frame-timeout too (exit 2, naming the t), not at their whole run's --timeout: fonts,
  # determinism and textcheck on the page above, whose frames never return from 1 s on; cues on a page whose cues getter
  # never returns (its script stuck in a loop)
  printf '%s\n' '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=160, height=90"></head><body><script>' \
    'window.film = { duration: 3, frame() {}, get cues() { for (;;) {} } };</script></body></html>' > "$t/hang/cues.html"
  s0=$SECONDS
  a=$(vh fonts check "$t/hang" --frame-timeout 3 --out "$t/hang/f" 2>&1); r1=$?
  b=$(vh determinism "$t/hang" --at 0.5,1.5 --frame-timeout 3 --out "$t/hang/d" 2>&1); r2=$?
  c=$(vh textcheck "$t/hang" --frame-timeout 3 --out "$t/hang/tc" 2>&1); r3=$?
  d=$(vh cues "$t/hang/cues.html" --frame-timeout 3 2>&1); r4=$?
  case "$r1:$r2:$r3:$r4|$a|$b|$c|$d" in "2:2:2:2|"*"t=1.25 s: no picture after 3 s (--frame-timeout)"*"|"*"A t=1.5 s: no picture after 3 s (--frame-timeout)"*"|"*"t=1.5 s: no picture after 3 s (--frame-timeout)"*"|"*"reading window.film.cues: no answer after 3 s (--frame-timeout)"*)
      [ $((SECONDS - s0)) -lt 150 ] && ok "fonts, determinism, textcheck and cues stop at --frame-timeout (exit 2), naming the frame or the read" \
        || bad "frame timeouts of fonts, determinism, textcheck, cues took $((SECONDS - s0)) s" ;;
    *) bad "frame timeouts (exit $r1:$r2:$r3:$r4): $(printf '%s' "$a" | tail -c 200) | $(printf '%s' "$b" | tail -c 200) | $(printf '%s' "$c" | tail -c 200) | $(printf '%s' "$d" | tail -c 200)" ;; esac
  # a browser stuck on its way out (it answers, then ignores Browser.close and SIGTERM: a stand-in on the DevTools pipe)
  # is killed: close() returns within seconds, so no tool waits on it until its watchdog
  printf '%s\n' 'import json, os, signal, time' 'signal.signal(signal.SIGTERM, signal.SIG_IGN); buf = b""' \
    'while b"Browser.getVersion" not in buf: buf += os.read(3, 65536)' \
    'm = json.loads(buf.split(b"\0")[0]); os.write(4, json.dumps({"id": m["id"], "result": {"product": "Stub/1"}}).encode() + b"\0")' \
    'while True: time.sleep(1)' > "$t/stuck.py"
  printf '#!/bin/sh\nexec python3 "%s"\n' "$t/stuck.py" > "$t/stuck"; chmod +x "$t/stuck"
  a=$(node --input-type=module -e 'import { launch } from "./tools/textcheck/browser.mjs";
const b = await launch(process.argv[1]); const t0 = Date.now();
const r = await Promise.race([b.close().then(() => "closed"), new Promise((ok) => setTimeout(() => ok("hung"), 30000))]);
console.log(r, Math.round((Date.now() - t0) / 1000)); process.exit(0);' "$t/stuck" 2>&1)
  case "$a" in "closed "[0-9]|"closed 1"[0-9]) ok "browser: one that ignores Browser.close and SIGTERM is killed, and close() returns ($a s)" ;; *) bad "browser close on a stuck browser: $a" ;; esac
  # a browser that did not start (gone before its first answer here; no answer within 60 s on a busy runner) is started
  # once more, said; one that never starts fails after the second; a program that is not there is not tried again
  printf '%s\n' 'import json, os, sys' 'mark = sys.argv[1]' \
    'if not os.path.exists(mark): open(mark, "w").close(); sys.exit(1)' \
    'buf = b""' 'while True:' '    d = os.read(3, 65536)' '    if not d: break' '    buf += d' \
    '    while b"\0" in buf:' '        raw, buf = buf.split(b"\0", 1); m = json.loads(raw)' \
    '        r = {"Browser.getVersion": {"product": "Stub/1"}, "Target.createTarget": {"targetId": "t1"}, "Target.attachToTarget": {"sessionId": "s1"}}.get(m["method"], {})' \
    '        os.write(4, json.dumps({"id": m["id"], "result": r}).encode() + b"\0")' \
    '        if m["method"] == "Browser.close": sys.exit(0)' > "$t/late.py"
  printf '#!/bin/sh\nexec python3 "%s" "%s"\n' "$t/late.py" "$t/late.started" > "$t/late"; printf '#!/bin/sh\nexit 1\n' > "$t/never"; chmod +x "$t/late" "$t/never"
  a=$(node --input-type=module -e 'import { launchTab } from "./tools/textcheck/browser.mjs";
for (const exe of process.argv.slice(1)) {
  try { const { browser, sessionId } = await launchTab(exe, [], ["Page"]); console.log("TAB", sessionId); await browser.close(); }
  catch (e) { console.log("FAILED", e.message.slice(0, 60)); }
}' "$t/late" "$t/never" "$t/no-such-browser" 2>&1)
  # (counted, not in order: the lines come on stdout and stderr; the reason is the platform's: exit 1, or EPIPE/ECONNRESET on Linux)
  if [ "$(printf '%s\n' "$a" | grep -c '^the browser did not start (the browser is gone (.*)): starting another$')" = 2 ] \
    && ! printf '%s\n' "$a" | grep -q 'ENOENT.*starting another' && [ "$(printf '%s\n' "$a" | grep -cx 'TAB s1')" = 1 ] \
    && [ "$(printf '%s\n' "$a" | grep -c '^FAILED the browser is gone (')" = 2 ] && [ "$(printf '%s\n' "$a" | grep -c '^FAILED the browser is gone (ENOENT)')" = 1 ]
  then ok "browser: one that did not start is started once more (said), one that never starts fails after the second, a program not there is not tried again"
  else bad "browser start, once more: $a"; fi
  a=$(vh frames tools/film/fixture --at 5 --out "$t/e" 2>&1); rc=$?
  case "$rc:$a" in 2:*"outside the film"*) ok "frames: a time outside the film exits 2" ;; *) bad "frames outside the film: exit $rc: $(printf '%s' "$a" | tail -c 600)" ;; esac
  # WebSocket CDP transport (--remote-debugging-port=0, default on Windows): real headless browser draws the same frame
  a=$(OVH_CDP_TRANSPORT=ws vh frames tools/film/fixture --at 0.5 --out "$t/ws" 2>&1); rc=$?
  if [ "$rc" = 0 ] && [ -s "$t/ws/index-t0000.500.png" ]; then ok "browser (ws): headless Chrome draws a frame over loopback WebSocket CDP"
  else bad "browser (ws) frame (exit $rc): $(printf '%s' "$a" | tail -c 400)"; fi
  if command -v ffmpeg >/dev/null; then
    a=$(vh frames tools/film/fixture --strip 1:1.5 --fps 10 --out "$t/f" 2>&1); rc=$?
    if [ $rc = 0 ] && [ -s "$t/f/index-strip-1-1.5.jpg" ] && [ "$(ls "$t/f/index-strip-1-1.5" | wc -l | tr -d ' ')" = 5 ]; then ok "frames --strip: every frame of a span and one picture of them"
    else bad "frames --strip (exit $rc): $(printf '%s' "$a" | tail -c 600)"; fi
  fi
  a=$(vh determinism tools/film/fixture --samples 2 --out "$t/g" 2>&1); rc=$?
  case "$rc:$a" in 0:*"without the host's clock the frames differ"*"holds, every frame identical"*) ok "determinism: a page that reads Math.random holds under the host's clock, and is told it leans on it" ;;
    *) bad "determinism on its fixture: exit $rc: $(printf '%s' "$a" | tail -c 700)" ;; esac
  a=$(vh determinism tools/film/fixture/stateful.html --samples 2 --out "$t/h" 2>&1); rc=$?
  case "$rc:$a" in 1:*"does not hold"*) ok "determinism: a frame that depends on the frames before it does not hold (exit 1)" ;;
    *) bad "determinism on a stateful page: exit $rc: $(printf '%s' "$a" | tail -c 700)" ;; esac
  # --json: the verdict as a record on stdout, the lines on stderr: the stateful page's differences, the fixture's clock warning
  a=$(vh determinism tools/film/fixture/stateful.html --samples 2 --out "$t/h" --json 2>&1 >"$t/h.json"); rc=$?
  b=$(vh determinism tools/film/fixture --samples 2 --out "$t/g" --json 2>/dev/null >"$t/g.json"; python3 "$ROOT/tools/ci/py/film_checks/determinism_json.py" "$t/g.json" </dev/null 2>&1)
  c=$(python3 "$ROOT/tools/ci/py/film_checks/determinism_json.py" "$t/h.json" </dev/null 2>&1)
  if [ "$rc" = 1 ] && [ "$c" = "1 fail determinism.differs 2" ] && [ "$b" = "0 pass determinism.clock 2" ] && case "$a" in *"does not hold"*) true ;; *) false ;; esac
  then ok "determinism --json: the record on stdout (a stateful page's differences fail, a page on the host's clock warns), the lines on stderr"
  else bad "determinism --json (exit $rc): [$c] [$b] $(printf '%s' "$a" | tail -c 300)"; fi
  rm -rf "$t"
}
