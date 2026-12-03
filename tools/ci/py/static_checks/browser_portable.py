"""Cross-platform browser CDP transport & Node path hygiene tests (a test of tools/ci.sh's static_checks).

usage: python3 tools/ci/py/static_checks/browser_portable.py [--with-browser]

1. Static JS guard over tracked .mjs/.js files under tools/:
   - bans `new URL(import.meta.url).pathname` (produces leading '/C:/...' on Windows; use fileURLToPath(import.meta.url)).
2. Node 22 unit & integration tests for tools/textcheck/browser.mjs:
   - parseLoopbackWsUrl, winSystemExe, insideDir (POSIX & Windows drive-root / '..foo' / case-sensitive sibling / UNC);
   - serve(dir) raw HTTP containment (valid, '..notes.txt', unnormalized /%2e%2e/ & /..%2f traversal 404, null byte 400);
   - direct loopback WebSocket CDP stub (immune to HTTP_PROXY / NODE_USE_ENV_PROXY=1): split stderr chunks with CRLF,
     ignored spoofed non-loopback URL, fragmented + 12 MB base64 frame transfer, null-JSON rejection, Browser.close,
     and profile cleanup;
   - stuck WebSocket browser ignoring Browser.close (and on Windows spawning a child process killed by taskkill /T /F);
   - launchTab retry contract under WebSocket transport (retries once on crash, never retries ENOENT).
3. With --with-browser: real headless Chrome/Chromium/Edge WebSocket CDP smoke test (using default transport on win32,
   verifying fixture DOM via Runtime.evaluate and PNG dimensions + header, plus profile cleanup).
"""
import argparse
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools"))
import platform_env   # noqa: E402

BAD_URL_PATHNAME = re.compile(r"new\s+URL\(\s*import\.meta\.url\s*\)\.pathname\b")


def scan_js(rel, text):
    out = []
    for lineno, line in enumerate(text.splitlines(), 1):
        if BAD_URL_PATHNAME.search(line):
            out.append(f"{rel}:{lineno}: new URL(import.meta.url).pathname breaks on Windows (use fileURLToPath(import.meta.url))")
    return out


def check_js_guard():
    assert scan_js("tools/bad.mjs", "const H = path.dirname(new URL(import.meta.url).pathname);\n"), "JS guard self-test failed"
    assert not scan_js("tools/ok.mjs", "const H = path.dirname(fileURLToPath(import.meta.url));\n"), "JS guard false positive"
    r = subprocess.run(["git", "ls-files", "-z", "tools"], cwd=str(ROOT), capture_output=True, text=True, timeout=30, check=True)
    bad, seen = [], 0
    for rel in r.stdout.split("\0"):
        if not rel or not rel.endswith((".mjs", ".js")) or rel.startswith("tools/ci/"):
            continue
        seen += 1
        bad += scan_js(rel, (ROOT / rel).read_text(encoding="utf-8"))
    assert seen >= 15, f"too few JS files scanned: {seen}"
    assert not bad, "non-portable JS patterns found:\n  " + "\n  ".join(bad)
    return seen


def _build_stub_launcher(td, node_exe, stub_mjs):
    """Build an executable stub browser command runnable by spawn() without shell:true on both POSIX and Windows."""
    if sys.platform != "win32":
        sh = Path(td) / f"{Path(stub_mjs).stem}.sh"
        sh.write_text(f"#!/bin/sh\nexec {shlex.quote(node_exe)} {shlex.quote(str(stub_mjs))} \"$@\"\n", encoding="utf-8")
        sh.chmod(0o755)
        return str(sh)
    # Windows ships csc.exe in .NET Framework 4.x; compiling a tiny native .exe lets spawn() launch a real Win32
    # process (which spawns node as a child, also exercising taskkill /T /F multi-process tree cleanup).
    windir = os.environ.get("SystemRoot") or os.environ.get("WINDIR") or r"C:\Windows"
    csc = Path(windir) / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "csc.exe"
    assert csc.is_file(), f"csc.exe not found at {csc}: refusing to silently skip Windows stub lifecycle tests"
    exe = Path(td) / f"{Path(stub_mjs).stem}.exe"
    cs = Path(td) / f"{Path(stub_mjs).stem}.cs"
    node_lit = str(node_exe).replace("\\", "\\\\").replace('"', '\\"')
    script_lit = str(stub_mjs).replace("\\", "\\\\").replace('"', '\\"')
    cs.write_text(
        "using System; using System.Diagnostics; using System.Threading;\n"
        "class StubLauncher {\n"
        "  static int Main(string[] args) {\n"
        f'    var psi = new ProcessStartInfo("{node_lit}", "\\"{script_lit}\\"");\n'
        "    psi.UseShellExecute = false;\n"
        "    psi.RedirectStandardError = true;\n"
        "    var p = Process.Start(psi);\n"
        "    var errIn = p.StandardError.BaseStream;\n"
        "    var errOut = Console.OpenStandardError();\n"
        "    var t = new Thread(() => {\n"
        "      var buf = new byte[1024]; int n;\n"
        "      while ((n = errIn.Read(buf, 0, buf.Length)) > 0) {\n"
        "        errOut.Write(buf, 0, n); errOut.Flush();\n"
        "      }\n"
        "    });\n"
        "    t.IsBackground = true;\n"
        "    t.Start();\n"
        "    p.WaitForExit();\n"
        "    t.Join(2000);\n"
        "    return p.ExitCode;\n"
        "  }\n"
        "}\n",
        encoding="utf-8",
    )
    r = subprocess.run([str(csc), "/nologo", "/optimize+", f"/out:{exe}", str(cs)],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
    assert r.returncode == 0 and exe.is_file(), f"csc.exe failed: {r.stdout} {r.stderr}"
    return str(exe)


WS_STUB_JS = r"""
import crypto from "node:crypto";
import fs from "node:fs";
import http from "node:http";

const mode = process.env.OVH_TEST_STUB_MODE || "normal";
const mark = process.env.OVH_TEST_STUB_MARK || "";
const childPidFile = process.env.OVH_TEST_STUB_CPID || "";
const closeSeenFile = process.env.OVH_TEST_STUB_CLOSE || "";
const hangPort = Number(process.env.OVH_TEST_STUB_HANG_PORT || 0);

if (mode === "crash-once") {
  if (!fs.existsSync(mark)) { fs.writeFileSync(mark, "1"); process.exit(1); }
}
if (mode === "always-crash") {
  process.exit(1);
}
if (mode === "hang-upgrade") {
  process.stderr.write(`DevTools listening on ws://127.0.0.1:${hangPort}/devtools/browser/hang-1\r\n`);
  setTimeout(() => process.exit(1), 250);
  setTimeout(() => process.exit(0), 60000).unref();
}
if (mode === "stuck") {
  try { process.on("SIGTERM", () => {}); } catch {}
}

function encodeFrame(opcode, payload, fin = true) {
  const b0 = (fin ? 0x80 : 0x00) | (opcode & 0x0f);
  let hdr;
  if (payload.length < 126) {
    hdr = Buffer.from([b0, payload.length]);
  } else if (payload.length < 65536) {
    hdr = Buffer.alloc(4);
    hdr[0] = b0; hdr[1] = 126; hdr.writeUInt16BE(payload.length, 2);
  } else {
    hdr = Buffer.alloc(10);
    hdr[0] = b0; hdr[1] = 127; hdr.writeBigUInt64BE(BigInt(payload.length), 2);
  }
  return Buffer.concat([hdr, payload]);
}

function sendFrame(sock, text) {
  sock.write(encodeFrame(0x1, Buffer.from(text, "utf8"), true));
}

function decodeFrames(buf, onMsg) {
  let off = 0;
  while (off + 2 <= buf.length) {
    const opcode = buf[off] & 0x0f;
    const masked = (buf[off + 1] & 0x80) !== 0;
    let len = buf[off + 1] & 0x7f;
    let pos = off + 2;
    if (len === 126) { if (pos + 2 > buf.length) break; len = buf.readUInt16BE(pos); pos += 2; }
    else if (len === 127) { if (pos + 8 > buf.length) break; len = Number(buf.readBigUInt64BE(pos)); pos += 8; }
    const maskLen = masked ? 4 : 0;
    if (pos + maskLen + len > buf.length) break;
    const payload = Buffer.alloc(len);
    if (masked) {
      const mask = buf.subarray(pos, pos + 4);
      const data = buf.subarray(pos + 4, pos + 4 + len);
      for (let i = 0; i < len; i++) payload[i] = data[i] ^ mask[i & 3];
    } else {
      buf.copy(payload, 0, pos, pos + len);
    }
    off = pos + maskLen + len;
    if (opcode === 0x08) { onMsg(null); break; }
    if (opcode === 0x01) onMsg(payload.toString("utf8"));
  }
  return buf.subarray(off);
}

const srv = http.createServer();
srv.on("upgrade", (req, sock) => {
  const key = req.headers["sec-websocket-key"];
  const accept = crypto.createHash("sha1").update(key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").digest("base64");
  if (mode === "bad-ext") {
    sock.write(`HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ${accept}\r\nSec-WebSocket-Extensions: permessage-deflate\r\n\r\n`);
    return;
  }
  if (mode === "bad-conn") {
    sock.write(`HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: not-upgrade\r\nSec-WebSocket-Accept: ${accept}\r\n\r\n`);
    return;
  }
  sock.write(`HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ${accept}\r\n\r\n`);
  let acc = Buffer.alloc(0);
  sock.on("data", (chunk) => {
    acc = decodeFrames(Buffer.concat([acc, chunk]), (text) => {
      if (text === null) {
        if (closeSeenFile) fs.writeFileSync(closeSeenFile, "closed");
        sock.end();
        if (closeSeenFile) srv.close(() => process.exit(0));
        return;
      }
      const m = JSON.parse(text);
      if (m.method === "Browser.close") {
        if (mode === "stuck") return;   // deliberately ignore Browser.close
        sendFrame(sock, JSON.stringify({ id: m.id, result: {} }));
        sock.end();
        srv.close(() => process.exit(0));
        return;
      }
      if (m.method === "Test.sendNull") { sendFrame(sock, "null"); return; }
      if (m.method === "Test.sendArray") { sendFrame(sock, "[]"); return; }
      if (m.method === "Test.sendMasked") {
        // Masked server-to-client frame violates RFC 6455 §5.1.
        sock.write(Buffer.from([0x81, 0x82, 1, 2, 3, 4, 0x7b ^ 1, 0x7d ^ 2]));
        return;
      }
      if (m.method === "Test.sendBadUtf8") {
        sock.write(encodeFrame(0x1, Buffer.from([0xff, 0xfe]), true));
        return;
      }
      if (m.method === "Test.sendOrphanCont") {
        sock.write(encodeFrame(0x0, Buffer.from("{}"), true));
        return;
      }
      if (m.method === "Test.serverClose") {
        sock.write(encodeFrame(0x8, Buffer.from([0x03, 0xe8]), true));
        return;
      }
      if (m.method === "Test.fragmented") {
        // Send a ping + a 2-fragment text response to exercise continuation reassembly & ping/pong.
        sock.write(encodeFrame(0x9, Buffer.from("hi")));
        const full = Buffer.from(JSON.stringify({ id: m.id, result: { ok: "fragmented-ok" } }), "utf8");
        sock.write(encodeFrame(0x1, full.subarray(0, 10), false));
        sock.write(encodeFrame(0x0, full.subarray(10), true));
        return;
      }
      let result = {};
      if (m.method === "Browser.getVersion") result = { product: "StubWS/1.0" };
      else if (m.method === "Target.createTarget") result = { targetId: "t-ws-1" };
      else if (m.method === "Target.attachToTarget") result = { sessionId: "s-ws-1" };
      else if (m.method === "Page.captureScreenshot") result = { data: "A".repeat(12 * 1024 * 1024) };
      sendFrame(sock, JSON.stringify({ id: m.id, result }));
    });
  });
});

if (mode !== "hang-upgrade") {
srv.listen(0, "127.0.0.1", () => {
  if (childPidFile) {
    fs.writeFileSync(childPidFile + ".tmp", String(process.pid));
    fs.renameSync(childPidFile + ".tmp", childPidFile);
  }
  const port = srv.address().port;
  // Emit a spoofed non-loopback endpoint first (must be ignored), then split the real URL across chunks with CRLF.
  process.stderr.write("DevTools listening on ws://evil.example:9222/devtools/browser/spoof\r\n");
  const full = `DevTools listening on ws://127.0.0.1:${port}/devtools/browser/stub-1\r\n`;
  process.stderr.write(full.slice(0, 32));
  setTimeout(() => process.stderr.write(full.slice(32)), 15);
});
setTimeout(() => process.exit(0), 60000).unref();
}
"""


NODE_TESTS_JS = r"""
import assert from "node:assert/strict";
import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { pathToFileURL } from "node:url";

const [browserPath, td, stubExe, realChrome, fixtureDir] = process.argv.slice(2);
const B = await import(pathToFileURL(browserPath).href);

function rawGet(port, reqPath) {
  return new Promise((resolve, reject) => {
    const sock = net.connect({ host: "127.0.0.1", port });
    const chunks = [];
    sock.on("connect", () => sock.write(`GET ${reqPath} HTTP/1.0\r\nHost: 127.0.0.1:${port}\r\n\r\n`));
    sock.on("data", (c) => chunks.push(c));
    sock.on("end", () => {
      const raw = Buffer.concat(chunks).toString("utf8");
      const sep = raw.indexOf("\r\n\r\n");
      const head = raw.slice(0, sep);
      const status = Number((head.match(/^HTTP\/\d\.\d\s+(\d+)/) || [])[1] || 0);
      resolve({ status, body: sep >= 0 ? raw.slice(sep + 4) : "" });
    });
    sock.on("error", reject);
  });
}

// 1. parseLoopbackWsUrl
assert.equal(B.parseLoopbackWsUrl("ws://127.0.0.1:9222/devtools/browser/abc-123"), "ws://127.0.0.1:9222/devtools/browser/abc-123");
assert.equal(B.parseLoopbackWsUrl("ws://[::1]:9222/devtools/browser/abc"), "ws://[::1]:9222/devtools/browser/abc");
assert.equal(B.parseLoopbackWsUrl("ws://localhost:9222/devtools/browser/abc_1.2"), "ws://localhost:9222/devtools/browser/abc_1.2");
for (const bad of [
  "", "http://127.0.0.1:9222/devtools/browser/a", "wss://127.0.0.1:9222/devtools/browser/a",
  "ws://evil.example:9222/devtools/browser/a", "ws://127.0.0.1/devtools/browser/a",
  "ws://user:pass@127.0.0.1:9222/devtools/browser/a", "ws://127.0.0.1:9222/devtools/page/a",
  "ws://127.0.0.1:9222/devtools/browser/../page", "ws://127.0.0.1:9222/devtools/browser/a?x=1",
]) {
  assert.equal(B.parseLoopbackWsUrl(bad), null, `must reject ${bad}`);
}

// 2. winSystemExe
assert.equal(B.winSystemExe("taskkill.exe", { SystemRoot: "C:\\Windows" }), "C:\\Windows\\System32\\taskkill.exe");
assert.equal(B.winSystemExe("taskkill.exe", { SystemRoot: "relative" }), "C:\\Windows\\System32\\taskkill.exe");
for (const bad of ["", ".", "..", "D:\\evil.exe", "..\\evil.exe", "a/b.exe"]) {
  assert.throws(() => B.winSystemExe(bad, { SystemRoot: "C:\\Windows" }), `must reject ${bad}`);
}

// 3. insideDir (POSIX + Windows drive-root + ..foo + case-sensitive NTFS sibling + cross-drive + UNC)
assert.equal(B.insideDir("/tmp/p/a.js", "/tmp/p", path.posix), true);
assert.equal(B.insideDir("/tmp/p/..notes.txt", "/tmp/p", path.posix), true);
assert.equal(B.insideDir("/tmp/p", "/tmp/p", path.posix), false);
assert.equal(B.insideDir("/tmp/p2/a.js", "/tmp/p", path.posix), false);
assert.equal(B.insideDir("/tmp/a.js", "/tmp/p", path.posix), false);
assert.equal(B.insideDir("C:\\a.js", "C:\\", path.win32), true);
assert.equal(B.insideDir("C:\\proj\\..notes.txt", "C:\\proj", path.win32), true);
assert.equal(B.insideDir("C:\\root\\secret.txt", "C:\\Root", path.win32), false, "case-sensitive sibling must be rejected");
assert.equal(B.insideDir("C:\\proj2\\a.js", "C:\\proj", path.win32), false);
assert.equal(B.insideDir("D:\\other\\a.js", "C:\\proj", path.win32), false);
assert.equal(B.insideDir("\\\\server\\share\\a.js", "C:\\proj", path.win32), false);

// 4. serve(dir) live raw HTTP containment (unnormalized paths sent directly via http.request)
const serveDir = path.join(td, "serve");
fs.mkdirSync(serveDir, { recursive: true });
fs.writeFileSync(path.join(serveDir, "ok.txt"), "hello");
fs.writeFileSync(path.join(serveDir, "..notes.txt"), "dotdot");
fs.writeFileSync(path.join(td, "secret.txt"), "nope");
const srv = await B.serve(serveDir);
const srvPort = Number(new URL(srv.url).port);
try {
  const r1 = await rawGet(srvPort, "/ok.txt");
  assert.equal(r1.status, 200);
  assert.equal(r1.body, "hello");
  const r2 = await rawGet(srvPort, "/..notes.txt");
  assert.equal(r2.status, 200);
  assert.equal(r2.body, "dotdot");
  for (const trav of ["/%2e%2e/secret.txt", "/..%2fsecret.txt", "/../secret.txt"]) {
    const r = await rawGet(srvPort, trav);
    assert.equal(r.status, 404, `traversal ${trav} returned ${r.status}`);
  }
  const r4 = await rawGet(srvPort, "/ok.txt%00.js");
  assert.equal(r4.status, 400);
} finally {
  await srv.close();
}

// 5. WebSocket CDP stub tests (proxy-immune, fragmented + 12 MB frame, null JSON, stuck kill, retry, ENOENT)
assert.ok(stubExe, "stub browser launcher must exist on every platform");
const profilesBefore = new Set(fs.readdirSync(os.tmpdir()).filter((n) => n.startsWith("vh-textcheck-")));
// 5a. Normal + fragmented + ping/pong + 12 MB screenshot payload + clean close (under dead HTTP_PROXY + NODE_USE_ENV_PROXY!)
process.env.OVH_TEST_STUB_MODE = "normal";
delete process.env.OVH_TEST_STUB_CPID;
const defaultOpts = process.platform === "win32" ? undefined : { transport: "ws" };
const { browser, sessionId } = await B.launchTab(stubExe, [], ["Page"], defaultOpts);
assert.equal(browser.version, "StubWS/1.0");
assert.equal(sessionId, "s-ws-1");
const frag = await browser.send("Test.fragmented", {}, sessionId);
assert.equal(frag.ok, "fragmented-ok");
const shot = await browser.send("Page.captureScreenshot", { format: "png" }, sessionId);
assert.equal(shot.data.length, 12 * 1024 * 1024, "12 MB WebSocket CDP frame truncated");
await browser.close();

// 5b. Malformed CDP JSON (null / array) and RFC 6455 protocol violations must reject with BrowserGone
for (const method of ["Test.sendNull", "Test.sendArray", "Test.sendMasked", "Test.sendBadUtf8", "Test.sendOrphanCont"]) {
  const bx = await B.launch(stubExe, [], defaultOpts);
  await assert.rejects(() => bx.send(method), (e) => e instanceof B.BrowserGone, `${method} must reject with BrowserGone`);
  await bx.close();
}

// 5b2. Server Close frame receives a flushed client Close reply before socket teardown
const closeSeen = path.join(td, "close-seen.mark");
process.env.OVH_TEST_STUB_CLOSE = closeSeen;
const bClose = await B.launch(stubExe, [], defaultOpts);
await assert.rejects(() => bClose.send("Test.serverClose"), (e) => e instanceof B.BrowserGone);
const closeDeadline = Date.now() + 2000;
while (!fs.existsSync(closeSeen) && Date.now() < closeDeadline) await new Promise((r) => setTimeout(r, 20));
await bClose.close();
delete process.env.OVH_TEST_STUB_CLOSE;
assert.equal(fs.existsSync(closeSeen), true, "server never received client Close reply frame");

// 5b3. Unsolicited Sec-WebSocket-Extensions and Connection: not-upgrade must fail handshake
for (const badMode of ["bad-ext", "bad-conn"]) {
  process.env.OVH_TEST_STUB_MODE = badMode;
  await assert.rejects(() => B.launch(stubExe, [], defaultOpts), (e) => e instanceof B.BrowserGone, `${badMode} must fail handshake`);
}

// 5b4. Non-upgrading TCP peer must be aborted promptly when browser exits (not hang 60s or leak socket)
let peerSawClose = false;
const hangSocks = new Set();
const hangSrv = net.createServer((s) => {
  hangSocks.add(s);
  s.resume();
  s.on("error", () => {});
  s.on("close", () => { hangSocks.delete(s); peerSawClose = true; });
});
await new Promise((r) => hangSrv.listen(0, "127.0.0.1", r));
try {
  process.env.OVH_TEST_STUB_MODE = "hang-upgrade";
  process.env.OVH_TEST_STUB_HANG_PORT = String(hangSrv.address().port);
  const tHang = Date.now();
  await assert.rejects(() => B.launch(stubExe, [], defaultOpts), (e) => e instanceof B.BrowserGone);
  assert.ok(Date.now() - tHang < 5000, `non-upgrading peer hung for ${Date.now() - tHang} ms`);
  const peerDeadline = Date.now() + 2000;
  while (!peerSawClose && Date.now() < peerDeadline) await new Promise((r) => setTimeout(r, 20));
  assert.equal(peerSawClose, true, "client socket leaked open after non-upgrading peer aborted");
} finally {
  delete process.env.OVH_TEST_STUB_HANG_PORT;
  for (const s of hangSocks) s.destroy();
  await new Promise((r) => hangSrv.close(r));
}
process.env.OVH_TEST_STUB_MODE = "normal";

// 5c. Stuck browser ignoring Browser.close & SIGTERM (plus child node process on Windows killed via taskkill /T /F)
const cpidFile = path.join(td, "stub-child.pid");
process.env.OVH_TEST_STUB_MODE = "stuck";
process.env.OVH_TEST_STUB_CPID = cpidFile;
const b2 = await B.launch(stubExe, [], defaultOpts);
const cpid = Number(fs.readFileSync(cpidFile, "utf8").trim());
assert.ok(cpid > 0);
const t0 = Date.now();
await b2.close();
assert.ok(Date.now() - t0 < 15000, "stuck ws browser close took too long");
const deadDeadline = Date.now() + 5000;
let stillAlive = true;
while (Date.now() < deadDeadline) {
  try { process.kill(cpid, 0); await new Promise((r) => setTimeout(r, 50)); }
  catch { stillAlive = false; break; }
}
assert.equal(stillAlive, false, "stuck stub child process still alive after close()");

// 5d. Crash once → launchTab retries once and succeeds; always-crash fails; ENOENT fails without retry
const mark = path.join(td, "crash-once.mark");
process.env.OVH_TEST_STUB_MODE = "crash-once";
process.env.OVH_TEST_STUB_MARK = mark;
delete process.env.OVH_TEST_STUB_CPID;
const t3 = await B.launchTab(stubExe, [], ["Page"], defaultOpts);
assert.equal(t3.sessionId, "s-ws-1");
await t3.browser.close();

process.env.OVH_TEST_STUB_MODE = "always-crash";
await assert.rejects(() => B.launchTab(stubExe, [], ["Page"], defaultOpts), /the browser is gone/);

let enoentErr;
try { await B.launch(path.join(td, "no-such-browser-exe"), [], defaultOpts); }
catch (e) { enoentErr = e; }
assert.ok(enoentErr && enoentErr.notStarted === false, "ENOENT must set notStarted=false so launchTab does not retry");

// 6. Real Chrome/Chromium/Edge WebSocket CDP smoke test (on win32 tests default transport without opts!)
if (realChrome) {
  const fSrv = await B.serve(fixtureDir);
  try {
    // --no-proxy-server keeps Chrome itself from routing its 127.0.0.1 page fetch through test_env's dead ALL_PROXY,
    // while Node's CDP client still proves immunity to NODE_USE_ENV_PROXY + HTTP_PROXY.
    const { browser: rb, sessionId: rs } = await B.launchTab(realChrome, ["--no-proxy-server"], ["Page", "Runtime"], defaultOpts);
    try {
      await rb.send("Emulation.setDeviceMetricsOverride", { width: 320, height: 180, deviceScaleFactor: 1, mobile: false }, rs);
      const loaded = rb.once("Page.loadEventFired", rs);
      await rb.send("Page.navigate", { url: fSrv.url + "index.html" }, rs);
      await loaded;
      const ev = await rb.send("Runtime.evaluate", {
        expression: "window.film.frame(0.5); JSON.stringify({ hasFilm: typeof window.film?.frame === 'function', dur: window.film?.duration, w: document.getElementById('c')?.width, h: document.getElementById('c')?.height })",
        returnByValue: true,
      }, rs);
      const meta = JSON.parse(ev.result.value);
      assert.equal(meta.hasFilm, true, `fixture page did not load window.film: ${ev.result.value}`);
      assert.equal(meta.dur, 3);
      assert.equal(meta.w, 320);
      assert.equal(meta.h, 180);
      const png = await rb.send("Page.captureScreenshot", { format: "png" }, rs);
      const buf = Buffer.from(png.data, "base64");
      assert.equal(buf.subarray(0, 8).toString("hex"), "89504e470d0a1a0a", "real WS screenshot missing PNG header");
      assert.equal(buf.readUInt32BE(16), 320, "PNG width mismatch");
      assert.equal(buf.readUInt32BE(20), 180, "PNG height mismatch");
    } finally {
      await rb.close();
    }
  } finally {
    await fSrv.close();
  }
}

const profilesAfter = fs.readdirSync(os.tmpdir()).filter((n) => n.startsWith("vh-textcheck-") && !profilesBefore.has(n));
assert.equal(profilesAfter.length, 0, `leaked profile dirs: ${profilesAfter}`);
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--with-browser", action="store_true", help="also run real headless Chrome/Edge WebSocket CDP smoke test")
    args = ap.parse_args()
    seen = check_js_guard()
    node = platform_env.which("node")
    assert node, "node (Node 22+) is required on PATH"
    real_chrome = ""
    if args.with_browser:
        real_chrome = platform_env.find_chrome() or ""
        assert real_chrome, "requested --with-browser but no Chrome/Chromium/Edge was found"
    with tempfile.TemporaryDirectory(prefix="vh-c-") as td:
        node_tmp = Path(td) / "t"
        node_tmp.mkdir()
        stub_mjs = Path(td) / "ws_stub.mjs"
        stub_mjs.write_text(WS_STUB_JS, encoding="utf-8")
        stub_exe = _build_stub_launcher(td, node, stub_mjs)
        test_mjs = Path(td) / "run_tests.mjs"
        test_mjs.write_text(NODE_TESTS_JS, encoding="utf-8")
        # Deliberately set a dead HTTP_PROXY + NODE_USE_ENV_PROXY=1 (without NO_PROXY) to prove CDP loopback sockets
        # connect directly and never route through ambient proxy settings; isolate TMPDIR/TMP/TEMP to node_tmp so
        # concurrent browser runs in the shared temp folder never cause false-positive profile leak failures.
        test_env = dict(os.environ, HTTP_PROXY="http://127.0.0.1:1", HTTPS_PROXY="http://127.0.0.1:1",
                        ALL_PROXY="http://127.0.0.1:1", NODE_USE_ENV_PROXY="1",
                        TMPDIR=str(node_tmp), TMP=str(node_tmp), TEMP=str(node_tmp))
        test_env.pop("NO_PROXY", None)
        test_env.pop("no_proxy", None)
        timeout = 210 if args.with_browser else 90
        r = subprocess.run(
            [node, str(test_mjs), str(ROOT / "tools" / "textcheck" / "browser.mjs"), td, stub_exe,
             real_chrome, str(ROOT / "tools" / "film" / "fixture")],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, env=test_env,
        )
        assert r.returncode == 0, f"browser_portable node tests failed (exit {r.returncode}):\n{r.stdout}\n{r.stderr}"
    extra = f" + real {Path(real_chrome).name} WebSocket CDP" if real_chrome else ""
    print(f"{seen} JS files checked; WebSocket CDP transport, path safety and lifecycle passed{extra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
