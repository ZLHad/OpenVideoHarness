// jsonout: --json for the page tools that check (bin/vh textcheck, bin/vh determinism): the record on stdout, every line a
// person reads on stderr, and a failure in tools/jsonerr.py's shape, {"version": 1, "error": {"code", "message", "hint"}},
// once. Import it before anything prints: with --json among the arguments, console.log goes to stderr from then on.
// A run that ends with neither its record nor a failure said (exit 1–127) says its last stderr line, with the code marked
// last (mark), else "usage" for exit 2 and "failed" for the others, as tools/jsonerr.py's guard does.
import fs from "node:fs";

export const JSON_OUT = process.argv.slice(2).includes("--json");
let said = false, last = "", marked = null;
// written at once, as one line: a process.exit right after it loses nothing, whatever kind of stream stdout is; a pipe the
// reader has not emptied yet (EAGAIN on a non-blocking one) is tried again until it takes the rest
const put = (obj) => {
  said = true;
  const b = Buffer.from(JSON.stringify(obj) + "\n");
  for (let off = 0; off < b.length;) {
    try { off += fs.writeSync(1, b, off); } catch (e) { if (e.code !== "EAGAIN") throw e; }
  }
};

if (JSON_OUT) {
  console.log = (...a) => console.error(...a);
  const write = process.stderr.write.bind(process.stderr);
  process.stderr.write = (chunk, ...rest) => {
    const line = String(chunk).split("\n").map((x) => x.replace(/\x1b\[[0-9;]*m/g, "").trim()).filter(Boolean).pop();   // eslint-disable-line no-control-regex
    if (line) last = line;
    return write(chunk, ...rest);
  };
  process.on("exit", (code) => {
    const c = marked || (code === 2 ? "usage" : "failed");
    if (!said && code > 0 && code < 128) put({ version: 1, error: { code: c, message: last || `exit ${code}`, hint: c === "usage" ? "bin/vh <command> -h prints its usage" : null } });
  });
}

// the record, on stdout (with --json only)
export function record(obj) { if (JSON_OUT && !said) put(obj); }

// a failure in the error's shape, now (with --json only); the line a person reads is the caller's
export function failure(code, message, hint = null) { if (JSON_OUT && !said) put({ version: 1, error: { code, message, hint } }); }

// what the failure now coming is, when its words are printed elsewhere (tools/jsonerr.py's codes)
export function mark(code) { marked = code; }
