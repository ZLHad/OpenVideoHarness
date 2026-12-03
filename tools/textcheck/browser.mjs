// A headless Chrome driven over the DevTools protocol (through --remote-debugging-pipe on POSIX, or a direct
// loopback WebSocket over node:net via --remote-debugging-port=0 on Windows / OVH_CDP_TRANSPORT=ws), and a static
// file server for the composition. No npm dependencies: Node 22's stdlib is enough so it runs in any project and in
// CI without puppeteer, and direct loopback sockets bypass HTTP_PROXY / NODE_USE_ENV_PROXY.
import { spawn, spawnSync } from "node:child_process";
import crypto from "node:crypto";
import fs from "node:fs";
import http from "node:http";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import { StringDecoder } from "node:string_decoder";

export class BrowserGone extends Error {}

const IS_WIN = process.platform === "win32";
const WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";

// Resolve an executable strictly under %SystemRoot%\System32 on Windows (never searches CWD or allows path redirection).
export function winSystemExe(...parts) {
  const env = (parts.length && typeof parts[parts.length - 1] === "object" && parts[parts.length - 1] !== null)
    ? parts.pop() : process.env;
  if (!parts.length) throw new Error("winSystemExe requires at least one relative path component");
  for (const part of parts) {
    const s = String(part);
    if (!s || s === "." || s === ".." || s.includes("/") || s.includes("\\") || s.includes(":")) {
      throw new Error(`invalid System32 path component: ${JSON.stringify(part)}`);
    }
  }
  const rawRoot = env.SystemRoot || env.SYSTEMROOT || env.WINDIR || "C:\\Windows";
  const root = (/^[A-Za-z]:\\/.test(rawRoot) || /^\\\\[^\\]+\\[^\\]+/.test(rawRoot)) ? rawRoot : "C:\\Windows";
  return path.win32.join(root, "System32", ...parts);
}

// Validate a DevTools browser WebSocket endpoint printed by Chrome: strictly loopback ws://.../devtools/browser/<id>.
export function parseLoopbackWsUrl(raw) {
  if (typeof raw !== "string" || !raw) return null;
  let u;
  try { u = new URL(raw.trim()); } catch { return null; }
  if (u.protocol !== "ws:" || u.username || u.password || u.search || u.hash) return null;
  if (u.hostname !== "127.0.0.1" && u.hostname !== "[::1]" && u.hostname !== "localhost") return null;
  const port = Number(u.port);
  if (!u.port || !Number.isInteger(port) || port < 1 || port > 65535) return null;
  if (!/^\/devtools\/browser\/[A-Za-z0-9._-]+$/.test(u.pathname)) return null;
  return u.href;
}

// True when `file` is strictly inside `root` (case-preserving so case-sensitive Windows NTFS sibling dirs never match,
// and safe for Windows drive roots like C:\, names starting with "..", cross-drive paths, and UNC paths).
export function insideDir(file, root, pathMod = path) {
  const f = pathMod.resolve(file);
  const r = pathMod.resolve(root);
  const prefix = r.endsWith(pathMod.sep) ? r : r + pathMod.sep;
  return f.length > prefix.length && f.startsWith(prefix);
}

// Direct RFC 6455 loopback WebSocket client over node:net (immune to HTTP_PROXY / NODE_USE_ENV_PROXY, O(n) for 10+ MB
// screenshots, supports fragmented frames and ping/pong, and tears down synchronously via socket.destroy()).
function encodeClientFrame(opcode, payload) {
  const len = payload.length;
  const mask = crypto.randomBytes(4);
  let hdr;
  if (len < 126) {
    hdr = Buffer.allocUnsafe(6);
    hdr[0] = 0x80 | (opcode & 0x0f);
    hdr[1] = 0x80 | len;
    mask.copy(hdr, 2);
  } else if (len < 65536) {
    hdr = Buffer.allocUnsafe(8);
    hdr[0] = 0x80 | (opcode & 0x0f);
    hdr[1] = 0x80 | 126;
    hdr.writeUInt16BE(len, 2);
    mask.copy(hdr, 4);
  } else {
    hdr = Buffer.allocUnsafe(14);
    hdr[0] = 0x80 | (opcode & 0x0f);
    hdr[1] = 0x80 | 127;
    hdr.writeBigUInt64BE(BigInt(len), 2);
    mask.copy(hdr, 10);
  }
  const masked = Buffer.allocUnsafe(len);
  for (let i = 0; i < len; i++) masked[i] = payload[i] ^ mask[i & 3];
  return Buffer.concat([hdr, masked]);
}

function connectLoopbackWs(wsUrl, onMessage, onClose, onClient) {
  const valid = parseLoopbackWsUrl(wsUrl);
  if (!valid) return Promise.reject(new BrowserGone("invalid loopback WebSocket URL"));
  const u = new URL(valid);
  const host = u.hostname.replace(/^\[|\]$/, "");
  const port = Number(u.port);
  const hostHdr = u.hostname.includes(":") ? `[${host}]:${port}` : `${host}:${port}`;
  const key = crypto.randomBytes(16).toString("base64");
  const wantAccept = crypto.createHash("sha1").update(key + WS_GUID).digest("base64");
  const utf8Fatal = new TextDecoder("utf-8", { fatal: true });

  return new Promise((resolve, reject) => {
    const sock = net.connect({ host, port });
    sock.setNoDelay(true);
    let handshakeDone = false, closed = false, hdrBuf = Buffer.alloc(0);
    let bufs = [], bufLen = 0, fragChunks = null;

    const finishClose = (why, graceful = false) => {
      if (closed) return;
      closed = true;
      if (graceful && !sock.destroyed) {
        const t = setTimeout(() => { try { sock.destroy(); } catch { /* ignore */ } }, 200);
        t.unref();
        sock.once("close", () => clearTimeout(t));
      } else {
        try { sock.destroy(); } catch { /* ignore */ }
      }
      if (!handshakeDone) reject(new BrowserGone(`the browser is gone (${why})`));
      else onClose(why);
    };

    const peek = (n) => {
      const out = Buffer.allocUnsafe(n);
      let off = 0;
      for (const b of bufs) {
        const take = Math.min(b.length, n - off);
        b.copy(out, off, 0, take);
        off += take;
        if (off === n) break;
      }
      return out;
    };

    const consume = (n) => {
      const out = Buffer.allocUnsafe(n);
      let off = 0;
      while (off < n) {
        const b = bufs[0];
        const need = n - off;
        if (b.length <= need) {
          b.copy(out, off);
          off += b.length;
          bufs.shift();
        } else {
          b.copy(out, off, 0, need);
          bufs[0] = b.subarray(need);
          off += need;
        }
      }
      bufLen -= n;
      return out;
    };

    const emitText = (buf) => {
      let msg;
      try { msg = utf8Fatal.decode(buf); } catch { finishClose("websocket invalid utf-8"); return; }
      onMessage(msg);
    };

    const pumpFrames = () => {
      while (!closed && bufLen >= 2) {
        const head = peek(Math.min(bufLen, 10));
        if (head[0] & 0x70) { finishClose("websocket rsv bit set"); return; }
        const fin = (head[0] & 0x80) !== 0;
        const opcode = head[0] & 0x0f;
        const masked = (head[1] & 0x80) !== 0;
        if (masked) { finishClose("websocket masked server frame"); return; }
        let len = head[1] & 0x7f;
        let hdrLen = 2;
        if (opcode >= 0x8 && (!fin || len > 125)) { finishClose("websocket invalid control frame"); return; }
        if (len === 126) {
          if (bufLen < 4) return;
          len = head.readUInt16BE(2);
          hdrLen = 4;
        } else if (len === 127) {
          if (bufLen < 10) return;
          const big = head.readBigUInt64BE(2);
          if (big > BigInt(Number.MAX_SAFE_INTEGER)) { finishClose("websocket frame too large"); return; }
          len = Number(big);
          hdrLen = 10;
        }
        const total = hdrLen + len;
        if (bufLen < total) return;
        const raw = consume(total);
        const payload = raw.subarray(hdrLen);
        if (opcode === 0x8) {
          if (payload.length === 1) { finishClose("websocket invalid close frame"); return; }
          if (payload.length > 2) {
            try { utf8Fatal.decode(payload.subarray(2)); } catch { finishClose("websocket invalid close reason"); return; }
          }
          const code = payload.length >= 2 ? payload.readUInt16BE(0) : 1000;
          try { sock.end(encodeClientFrame(0x8, Buffer.alloc(0))); } catch { /* ignore */ }
          finishClose(`websocket closed (${code})`, true);
          return;
        }
        if (opcode === 0x9) {
          try { sock.write(encodeClientFrame(0xA, payload)); } catch { /* ignore */ }
          continue;
        }
        if (opcode === 0xA) continue;
        if (opcode === 0x1) {
          if (fragChunks) { finishClose("websocket interleaved data frame"); return; }
          fragChunks = [payload];
          if (fin) {
            fragChunks = null;
            emitText(payload);
          }
        } else if (opcode === 0x0) {
          if (!fragChunks) { finishClose("websocket unexpected continuation"); return; }
          fragChunks.push(payload);
          if (fin) {
            const full = Buffer.concat(fragChunks);
            fragChunks = null;
            emitText(full);
          }
        } else {
          finishClose(`websocket unsupported opcode (${opcode})`);
          return;
        }
      }
    };

    const client = {
      get open() { return handshakeDone && !closed && !sock.destroyed; },
      send(text) {
        if (!client.open) throw new BrowserGone("the browser is gone (socket closed)");
        sock.write(encodeClientFrame(0x1, Buffer.from(text, "utf8")));
      },
      close() {
        if (closed) return;
        closed = true;
        if (handshakeDone && !sock.destroyed) {
          try { sock.end(encodeClientFrame(0x8, Buffer.alloc(0))); } catch { /* ignore */ }
          const t = setTimeout(() => { try { sock.destroy(); } catch { /* ignore */ } }, 200);
          t.unref();
          sock.once("close", () => clearTimeout(t));
        } else {
          try { sock.destroy(); } catch { /* ignore */ }
        }
      },
      destroy() {
        try { sock.destroy(); } catch { /* ignore */ }
        finishClose("websocket aborted");
      },
    };
    if (onClient) onClient(client);

    sock.on("connect", () => {
      sock.write(
        `GET ${u.pathname} HTTP/1.1\r\n` +
        `Host: ${hostHdr}\r\n` +
        `Upgrade: websocket\r\n` +
        `Connection: Upgrade\r\n` +
        `Sec-WebSocket-Key: ${key}\r\n` +
        `Sec-WebSocket-Version: 13\r\n\r\n`,
      );
    });

    sock.on("data", (chunk) => {
      if (closed) return;
      if (!handshakeDone) {
        hdrBuf = Buffer.concat([hdrBuf, chunk]);
        const end = hdrBuf.indexOf("\r\n\r\n");
        if (end < 0) {
          if (hdrBuf.length > 16384) finishClose("websocket handshake too large");
          return;
        }
        const headText = hdrBuf.subarray(0, end).toString("latin1");
        const rest = hdrBuf.subarray(end + 4);
        hdrBuf = Buffer.alloc(0);
        const lines = headText.split("\r\n");
        if (!/^HTTP\/1\.1\s+101\b/i.test(lines[0] || "")) { finishClose("websocket upgrade rejected"); return; }
        const hdrs = new Map();
        for (const ln of lines.slice(1)) {
          const i = ln.indexOf(":");
          if (i > 0) {
            const k = ln.slice(0, i).trim().toLowerCase(), v = ln.slice(i + 1).trim();
            hdrs.set(k, hdrs.has(k) ? `${hdrs.get(k)}, ${v}` : v);
          }
        }
        const connTokens = (hdrs.get("connection") || "").split(",").map((s) => s.trim().toLowerCase());
        if ((hdrs.get("upgrade") || "").toLowerCase() !== "websocket"
          || !connTokens.includes("upgrade")
          || hdrs.get("sec-websocket-accept") !== wantAccept
          || hdrs.has("sec-websocket-extensions")
          || hdrs.has("sec-websocket-protocol")) {
          finishClose("websocket handshake invalid");
          return;
        }
        handshakeDone = true;
        resolve(client);
        if (rest.length) { bufs.push(rest); bufLen += rest.length; pumpFrames(); }
        return;
      }
      bufs.push(chunk);
      bufLen += chunk.length;
      pumpFrames();
    });

    sock.on("error", (e) => finishClose(e.code || "websocket error"));
    sock.on("close", () => finishClose("websocket closed"));
  });
}

// Chrome's profile folder goes when the browser is closed, and also when node ends some other way: process.exit (a
// tool's own Ctrl-C handler, as bin/vh render has), or Ctrl-C, SIGTERM or SIGHUP with no handler of the tool's own
// (bin/vh frames, textcheck, determinism, cues, and readcheck's texts step), where Node would otherwise die without
// cleaning up. A tool that
// handles the signal itself keeps it: this one only steps in when it is the only listener, and then re-sends the
// signal so the process still ends the way it would have.
const LIVE = new Set();   // { proc, profile, ws } of every browser not closed yet
const removeSync = (dir) => { try { fs.rmSync(dir, { recursive: true, force: true, maxRetries: IS_WIN ? 10 : 5, retryDelay: 100 }); } catch { /* left in the temp folder */ } };
const procAlive = (pid) => {
  if (!pid || pid <= 0) return false;
  try { process.kill(pid, 0); return true; } catch (e) { return e.code === "EPERM"; }
};

// Windows fallback when the main browser exited early and an orphaned helper (GPU/renderer/crashpad) still locks files
// inside `profile`: match both `--user-data-dir` and `profile` separately so quoted paths with spaces match too.
function killProfileHelpersWin(profile) {
  if (!IS_WIN || !profile || !fs.existsSync(profile)) return;
  try {
    const ps = winSystemExe("WindowsPowerShell", "v1.0", "powershell.exe");
    if (!fs.existsSync(ps)) return;
    const script = "$p=$env:OVH_PROFILE_DIR; if($p){ Get-CimInstance Win32_Process | Where-Object { $_.ProcessId -ne $PID -and $_.CommandLine -and $_.CommandLine.IndexOf('--user-data-dir',[System.StringComparison]::OrdinalIgnoreCase) -ge 0 -and $_.CommandLine.IndexOf($p,[System.StringComparison]::OrdinalIgnoreCase) -ge 0 } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } }";
    spawnSync(ps, ["-NoProfile", "-NonInteractive", "-Command", script], {
      env: { ...process.env, OVH_PROFILE_DIR: profile },
      windowsHide: true, stdio: "ignore", timeout: 8000,
    });
  } catch { /* best-effort sweep */ }
}

// Chrome runs in a process group of its own on POSIX, so its helpers (GPU, renderers) go with it: left alive, they write
// to the profile again after it was removed. On Windows, killGroup runs System32 taskkill /T /F while the main process is
// still live (so its handle keeps the PID reserved and children are reachable in the process tree).
const groupGone = (proc) => {
  if (!proc || !proc.pid) return true;
  if (IS_WIN) return (proc.exitCode !== null || proc.signalCode !== null) && !procAlive(proc.pid);
  try { process.kill(-proc.pid, 0); return false; } catch (e) { return e.code === "ESRCH"; }
};
const killGroup = (proc) => {
  if (!proc || !proc.pid) return;
  if (IS_WIN) {
    // Only invoke taskkill while proc has not exited: once proc exits on Windows its PID can be reused.
    if (proc.exitCode !== null || proc.signalCode !== null) return;
    try {
      const tk = winSystemExe("taskkill.exe");
      if (fs.existsSync(tk)) {
        spawnSync(tk, ["/PID", String(proc.pid), "/T", "/F"], { windowsHide: true, stdio: "ignore", timeout: 5000 });
      }
    } catch { /* fall through */ }
    if (proc.exitCode === null && proc.signalCode === null) {
      try { proc.kill(); } catch { /* gone */ }
    }
    return;
  }
  // the main process gone and its group empty: nothing to kill, and the id may belong to another group later. On Linux
  // the helpers can outlive the main process by a moment, so an exited main process with a live group still gets it
  if ((proc.exitCode !== null || proc.signalCode !== null) && groupGone(proc)) return;
  try { process.kill(-proc.pid, "SIGKILL"); } catch { try { proc.kill("SIGKILL"); } catch { /* gone */ } }
};
const cleanUp = () => {
  if (!LIVE.size) return;
  for (const b of LIVE) {
    if (b.ws) try { b.ws.destroy(); } catch { /* ignore */ }
    killGroup(b.proc);
    try { b.proc.stderr?.destroy(); } catch { /* ignore */ }
  }
  Atomics.wait(new Int32Array(new SharedArrayBuffer(4)), 0, 0, 200);
  for (const b of LIVE) {
    removeSync(b.profile);
    if (IS_WIN && fs.existsSync(b.profile)) {
      killProfileHelpersWin(b.profile);
      removeSync(b.profile);
    }
  }
  LIVE.clear();
};
// A JS signal listener defers the signal to the event loop (Node's own handling ends the process at once), so these
// listeners live only while a browser does: after the last close, a Ctrl-C during synchronous work (determinism's
// comparisons) still ends the process at once. process.on, not once: a signal the tool handles itself uses nothing up
const SIGNALS = IS_WIN ? ["SIGINT", "SIGTERM", "SIGBREAK"] : ["SIGINT", "SIGTERM", "SIGHUP"];
const onSignal = (sig) => {
  if (process.listenerCount(sig) > 1) return;            // the tool has its own handler: it ends the process, "exit" cleans up
  disarm(); cleanUp();
  if (IS_WIN) { process.exit(sig === "SIGINT" ? 130 : 143); }
  process.kill(process.pid, sig);                        // no listener left, so the signal does what it does by default
};
const handlers = new Map(SIGNALS.map((sig) => [sig, () => onSignal(sig)]));
let armed = false, exitHooked = false;
function arm() {
  if (!exitHooked) { exitHooked = true; process.on("exit", cleanUp); }
  if (armed) return;
  armed = true;
  for (const [sig, h] of handlers) process.on(sig, h);
}
function disarm() {
  if (!armed) return;
  armed = false;
  for (const [sig, h] of handlers) process.removeListener(sig, h);
}

function chooseTransport(opts = {}) {
  const req = (opts.transport || process.env.OVH_CDP_TRANSPORT || "").toLowerCase();
  if (IS_WIN) return "ws";
  return req === "ws" ? "ws" : "pipe";
}

// launch(exe, flags, opts) → { send(method, params, sessionId), once(event, sessionId), on(event, fn), close(), version }
export async function launch(exe, flags = [], opts = {}) {
  const transport = chooseTransport(opts);
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), "vh-textcheck-"));
  // --use-mock-keychain: a throwaway profile's cookies need no key from the macOS login keychain, and reaching it can raise
  // system dialogs (a missing one even offers to reset it). Every tool's browser comes from here; elsewhere Chrome ignores it
  const cdpFlag = transport === "ws" ? "--remote-debugging-port=0" : "--remote-debugging-pipe";
  const args = ["--headless", cdpFlag, "--no-first-run", "--no-default-browser-check", `--user-data-dir=${profile}`,
    "--hide-scrollbars", "--mute-audio", "--force-color-profile=srgb", "--use-mock-keychain", ...flags, "about:blank"];
  const spawnOpts = transport === "ws"
    ? { stdio: ["ignore", "ignore", "pipe"], detached: !IS_WIN, windowsHide: IS_WIN }
    : { stdio: ["ignore", "ignore", "pipe", "pipe", "pipe"], detached: true };   // its own group: see killGroup
  const proc = spawn(exe, args, spawnOpts);
  const live = { proc, profile, ws: null };
  LIVE.add(live); arm();
  let stderr = "", lineBuf = "";
  const dec = new StringDecoder("utf8");
  const pending = new Map(), waiters = [], listeners = [];
  let chunks = [], id = 0, dead = null, started = false, unspawned = false;
  let ws = null, wsUrlResolve = null, wsUrlReject = null;

  // a browser that exits or crashes fails every call still waiting, so nothing hangs until the watchdog
  const gone = (why, fromWs = false) => {
    if (dead) return;
    // its last log lines say why it would not start; once running, they are mostly noise
    dead = new BrowserGone(`the browser is gone (${why})${!started && stderr.trim() ? ": " + stderr.trim().split(/\r?\n/).slice(-3).join(" | ") : ""}`);
    if (wsUrlReject) { const r = wsUrlReject; wsUrlResolve = wsUrlReject = null; r(dead); }
    // When triggered by ws's own onClose callback, finishClose already destroyed or scheduled a graceful drain of sock.
    if (ws && !fromWs) try { ws.destroy(); } catch { /* ignore */ }
    for (const p of pending.values()) p.reject(dead);
    pending.clear();
    for (const w of waiters.splice(0)) w.reject(dead);
  };

  const dispatch = (raw) => {
    let m;
    try { m = JSON.parse(raw); } catch { gone("malformed CDP message"); return; }
    if (!m || typeof m !== "object" || Array.isArray(m)) { gone("malformed CDP message"); return; }
    if (m.id !== undefined && pending.has(m.id)) {
      const p = pending.get(m.id); pending.delete(m.id);
      if (m.error) p.reject(new Error(`${p.method}: ${m.error.message}${m.error.data ? " (" + m.error.data + ")" : ""}`));
      else p.resolve(m.result);
    } else if (m.method) {
      for (const w of waiters.slice()) if (w.method === m.method && (!w.session || w.session === m.sessionId)) { waiters.splice(waiters.indexOf(w), 1); w.resolve(m.params); }
      for (const l of listeners) if (l.method === m.method) l.fn(m.params);
    }
  };

  const scanLine = (line) => {
    if (!wsUrlResolve) return;
    const m = line.match(/DevTools listening on (ws:\/\/[^\s\r\n]+)/);
    if (!m) return;
    const valid = parseLoopbackWsUrl(m[1]);
    if (valid) {
      const r = wsUrlResolve; wsUrlResolve = wsUrlReject = null; r(valid);
    }
  };

  proc.stderr.on("data", (d) => {
    const s = dec.write(d);
    stderr = (stderr + s).slice(-4000);
    if (transport === "ws" && wsUrlResolve) {
      lineBuf += s;
      const lines = lineBuf.split(/\r?\n/);
      lineBuf = lines.pop().slice(-4096);
      for (const line of lines) scanLine(line);
    }
  });
  proc.stderr.on("end", () => {
    const tail = dec.end();
    if (tail) stderr = (stderr + tail).slice(-4000);
    if (transport === "ws" && wsUrlResolve && (lineBuf + tail)) scanLine(lineBuf + tail);
  });

  const exited = new Promise((res) => {
    proc.on("exit", (code, sig) => { gone(sig || `exit ${code}`); res(); });
    proc.on("error", (e) => { stderr += String(e); unspawned = true; gone(e.code || "error"); res(); });   // no such program, not runnable
  });

  const out = transport === "pipe" ? proc.stdio[3] : null;
  const inp = transport === "pipe" ? proc.stdio[4] : null;
  if (transport === "pipe") {
    out.on("error", (e) => gone(e.code || "pipe error"));
    inp.on("error", (e) => gone(e.code || "pipe error"));
    // a message ends at a NUL and can span 150+ chunks of 64 KB (a 4K PNG screenshot is 10 MB of base64): the chunks of
    // the one still arriving wait in a list and only each new chunk is searched, so a message is copied once, not per chunk
    inp.on("data", (d) => {
      let from = 0;
      for (let i; (i = d.indexOf(0, from)) >= 0; from = i + 1) {
        chunks.push(d.subarray(from, i));
        const raw = Buffer.concat(chunks).toString("utf8");
        chunks = [];
        dispatch(raw);
      }
      if (from < d.length) chunks.push(d.subarray(from));
    });
  }

  const send = (method, params = {}, sessionId) => new Promise((resolve, reject) => {
    if (dead) return reject(dead);
    const i = ++id;
    const payload = JSON.stringify({ id: i, method, params, ...(sessionId ? { sessionId } : {}) });
    pending.set(i, { resolve, reject, method });
    if (transport === "ws") {
      if (!ws || !ws.open) {
        pending.delete(i);
        return reject(dead || new BrowserGone("the browser is gone (socket closed)"));
      }
      try { ws.send(payload); } catch (e) { pending.delete(i); gone(e.code || "socket write error"); return reject(dead); }
      return;
    }
    try { out.write(payload + "\0"); } catch (e) { pending.delete(i); gone(e.code || "pipe write error"); return reject(dead); }
  });
  const once = (method, session) => new Promise((resolve, reject) => (dead ? reject(dead) : waiters.push({ method, session, resolve, reject })));
  const on = (method, fn) => listeners.push({ method, fn });
  // a race against a timer that is always cleared, so a pending timer never keeps node alive
  const within = (p, ms, onTimeout) => {
    let timer;
    return Promise.race([p, new Promise((res, rej) => { timer = setTimeout(() => (onTimeout ? rej(onTimeout()) : res()), ms); })]).finally(() => clearTimeout(timer));
  };
  // the profile folder: Chrome's helper processes can still be writing to it just after the main one exits (Linux/Windows),
  // so retry, and never let a leftover temp folder turn into an error
  // the profile goes while the signal listeners are still in place: with them gone, a Ctrl-C during the removal would
  // end node half way through it and leave part of the folder behind. The last browser gone, the listeners go too,
  // before close() returns: first a turn of the event loop (a Ctrl-C that came during the removal reaches onSignal
  // then, which ends the process), then disarm, so synchronous work after the close can still be stopped at once. A
  // Ctrl-C in the instant between that turn and the disarm is dropped (nothing is left behind, a second one ends it)
  const removeProfile = () => {
    LIVE.delete(live);
    removeSync(profile);
    if (IS_WIN && fs.existsSync(profile)) {
      killProfileHelpersWin(profile);
      removeSync(profile);
    }
  };
  const close = async () => {
    if (!dead) try { await within(send("Browser.close"), 3000); } catch { /* already gone */ }
    if (ws) try { ws.close(); } catch { /* already closed */ }
    if (IS_WIN) {
      // Wait briefly for Browser.close to wind down Chrome's helper tree before taskkill /T /F; never call proc.kill()
      // first, which would terminate only the parent process and orphan GPU/renderer helpers.
      await within(exited, 3000);
      if (!groupGone(proc)) {
        killGroup(proc);
        await within(exited, 3000);
      }
      try { proc.stderr?.destroy(); } catch { /* ignore */ }
    } else {
      // a Chrome stuck on its way out (a GPU process that stopped answering) can ignore SIGTERM: 3 s, then the group gets
      // SIGKILL below, so a tool never waits on it until its own watchdog
      if (proc.pid) try { proc.kill(); } catch { /* gone */ }
      await within(exited, 3000);
      // Linux: the GPU and renderer helpers can still write into the profile just after the main process exits, and a
      // folder removed under them comes back. Wait for the whole group (up to 2 s), then kill what is left; the profile
      // stays registered meanwhile, so a Ctrl-C now still removes it
      for (let i = 0; i < 40 && !groupGone(proc); i++) await new Promise((res) => setTimeout(res, 50));
      killGroup(proc); await within(exited, 2000);
      try { proc.stderr?.destroy(); } catch { /* ignore */ }
    }
    removeProfile();
    if (!LIVE.size) await new Promise((res) => setImmediate(() => setImmediate(res)));   // the second turn's poll reads a signal
    if (!LIVE.size) disarm();
  };

  let version;
  try {
    const boot = async () => {
      if (transport === "ws") {
        const wsUrl = await new Promise((resolve, reject) => {
          if (dead) return reject(dead);
          wsUrlResolve = resolve;
          wsUrlReject = reject;
        });
        if (dead) throw dead;
        ws = await connectLoopbackWs(wsUrl, dispatch, (why) => gone(why, true), (c) => { ws = c; live.ws = c; });
        if (dead) { ws.destroy(); throw dead; }
      }
      const ver = await send("Browser.getVersion");
      if (!ver || typeof ver.product !== "string") throw new BrowserGone("the browser returned an invalid version");
      return ver;
    };
    // 60 s: a cold start on a busy CI runner has taken over 30 (a rerun of the same code passed)
    version = await within(boot(), 60000, () => new Error("the browser did not answer within 60 s"));
    started = true;
  } catch (e) {   // a Chrome that never answered may ignore SIGTERM
    if (ws) try { ws.destroy(); } catch { /* ignore */ }
    killGroup(proc); await within(exited, 3000);
    try { proc.stderr?.destroy(); } catch { /* ignore */ }
    removeProfile(); if (!LIVE.size) disarm();
    e.notStarted = !unspawned;   // it ran but never answered, or was gone first: launchTab starts another, once
    throw e;
  }
  return { send, once, on, close, version: version.product };
}

// launchTab(exe, flags, domains) → { browser, sessionId }: a browser with a new tab, those domains enabled on it.
// Full Chrome on macOS can stop answering for good as its tab comes up: its main thread blocks in RunningBoard
// (rbs_acquire_appnap_assertion). On an M-series Mac in 2026-11: 6 of 278 launches when two start together, 1 of 518 one
// at a time, none of 3550 for chrome-headless-shell. Then not even a browser-wide command answers, and only a new browser
// helps. Without a limit here a tool with no watchdog of its own (render's workers) would wait for ever.
const TAB_TRIES = 3;
// A browser that did not start (no answer to its first command within 60 s, or gone before one) is started once more:
// a busy CI runner's cold start has missed the 60 s once where the next start answered at once
const START_TRIES = 2;
class NoAnswer extends Error {}
export async function launchTab(exe, flags, domains, opts) {
  const TAB_ANSWER_S = Math.max(30, Number(process.env.OVH_PAGE_TIMEOUT) || 0);   // a slow machine's way to give it longer, never less
  for (let n = 1; ; n++) {
    let browser;
    for (let k = 1; ; k++) {
      try { browser = await launch(exe, flags, opts); break; }
      catch (e) {
        if (!e.notStarted || k === START_TRIES) throw e;
        console.error(`the browser did not start (${e.message}): starting another`);
      }
    }
    const answer = (method, params, session) => {
      let timer;
      return Promise.race([browser.send(method, params, session), new Promise((_, no) => { timer = setTimeout(() => no(new NoAnswer(`${method} had no answer within ${TAB_ANSWER_S} s`)), TAB_ANSWER_S * 1000); })]).finally(() => clearTimeout(timer));
    };
    try {
      const { targetId } = await answer("Target.createTarget", { url: "about:blank" });
      const { sessionId } = await answer("Target.attachToTarget", { targetId, flatten: true });
      for (const d of domains) await answer(`${d}.enable`, {}, sessionId);
      return { browser, sessionId };
    } catch (e) {
      await browser.close();
      if (!(e instanceof NoAnswer)) throw e;
      if (n === TAB_TRIES) throw new Error(`the browser stopped answering ${n} times in a row as its tab came up (${e.message})`);
      console.error(`the browser stopped answering as its tab came up (${e.message}): starting another`);
    }
  }
}

const TYPES = { ".html": "text/html; charset=utf-8", ".htm": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css",
  ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp", ".avif": "image/avif",
  ".svg": "image/svg+xml", ".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf", ".wav": "audio/wav", ".mp3": "audio/mpeg",
  ".m4a": "audio/mp4", ".mp4": "video/mp4", ".webm": "video/webm", ".mov": "video/quicktime", ".wasm": "application/wasm", ".glsl": "text/plain", ".txt": "text/plain" };

// serve(dir) → { url, close() }: the folder on 127.0.0.1 (so module scripts, fetch and fonts work as they do in
// HyperFrames' own preview, which file:// would block); no path out of it
export async function serve(dir) {
  const root = fs.realpathSync(dir);
  const server = http.createServer((req, res) => {
    let rawPath;
    try { rawPath = decodeURIComponent(new URL(req.url, "http://x").pathname); } catch { res.writeHead(400); return res.end(); }
    if (rawPath.includes("\0")) { res.writeHead(400); return res.end(); }
    if (IS_WIN && (rawPath.includes("\\") || /^\/+[A-Za-z]:/.test(rawPath))) { res.writeHead(404); return res.end(); }
    const f = path.resolve(root, "." + rawPath);
    // inside the folder by its path (a symlinked node_modules or assets folder is followed, as HyperFrames' preview does)
    let ok = false;
    try { ok = insideDir(f, root) && fs.statSync(f).isFile(); } catch { /* missing */ }
    if (!ok) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { "content-type": TYPES[path.extname(f).toLowerCase()] || "application/octet-stream", "cache-control": "no-store" });
    fs.createReadStream(f).pipe(res);
  });
  await new Promise((res) => server.listen(0, "127.0.0.1", res));
  return { url: `http://127.0.0.1:${server.address().port}/`, close: () => new Promise((res) => server.close(res)) };
}
