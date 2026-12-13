# shellcheck shell=bash

audit_checks() {   # bin/vh versions audit on cuts made the way patch makes them, with ffmpeg alone: the frames asked for, those drawn
  # again to the keyframes, the rest; sound the same packet for packet, encoded again, moved, gone; a timeline that differs; a
  # revision's copies and one that changed; the packets alone; the failures; and the lines a person reads
  local t p a rc
  if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then skip "bin/vh versions audit" "needs ffmpeg and ffprobe"; return; fi
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); t=$(cd "$t" && pwd)
  if ! p=$(python3 "$ROOT/tools/ci/py/audit_checks/make_cuts.py" "$t" </dev/null 2>&1); then
    bad "versions audit: making the cuts: $(printf '%s' "$p" | tail -c 600)"; rm -rf "$t"; return
  fi
  a=$(python3 "$ROOT/tools/ci/py/audit_checks/audit_cases.py" "$p" </dev/null 2>&1)
  [ "$a" = ok ] && ok "versions audit: a patch's frames changed where asked, the rest of their GOP close and beside it, the GOPs around proven by their packets, the sound packet for packet; a frame beside that changed differs; sound changed in the span is outside unless sound was asked; encoded again is close, moved is told to the ms, gone is gone; a longer cut is not compared second by second; a revision's copies are their versions, and a copy that changed tells nothing; the packets alone leave what differs unchecked; the failures' codes" \
    || bad "versions audit: $(printf '%s' "$a" | tail -c 1500)"
  a=$(vh versions audit "$p" v1 v2 --span 1.4-1.6 2>&1); rc=$?
  case "$rc:$a" in
    0:"audit: v1 → v2 · asked 1.40–1.60 s (picture)"*"picture: unchanged (encoded again in parts): changed where asked"*"drawn again with the keyframes"*"sound: unchanged (exact), the same throughout"*"to look at: 1.33 s (picture), 1.60 s (picture)")
      ok "versions audit: bin/vh says what changed, where, and where to look" ;;
    *) bad "bin/vh versions audit (exit $rc): $(printf '%s' "$a" | tail -c 600)" ;;
  esac
  rm -rf "$t"
}
