# shellcheck shell=bash

audit_checks() {   # bin/vh versions audit on cuts made the way patch makes them, with ffmpeg alone: the frames asked for, those drawn
  # again to the keyframes, the rest; sound the same packet for packet, encoded again, moved, gone; a timeline that differs; a
  # revision's copies and one that changed; the packets alone; the failures; and the lines a person reads. Then bin/vh
  # versions keep on the same cuts
  local t p a rc
  if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then skip "bin/vh versions audit" "needs ffmpeg and ffprobe"; return; fi
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); t=$(cd "$t" && pwd)
  if ! p=$(python3 "$ROOT/tools/ci/py/audit_checks/make_cuts.py" "$t" </dev/null 2>&1); then
    bad "versions audit: making the cuts: $(printf '%s' "$p" | tail -c 600)"; rm -rf "$t"; return
  fi
  a=$(python3 "$ROOT/tools/ci/py/audit_checks/audit_cases.py" "$p" </dev/null 2>&1)
  [ "$a" = ok ] && ok "versions audit: a patch's frames changed where asked, the rest of their GOP close and beside it, the GOPs around proven by their packets, the sound packet for packet; a frame beside that changed differs; sound changed in the span is outside unless sound was asked; encoded again is close, moved is told to the ms, gone is gone; a longer cut is not compared second by second; a revision's copies are their versions, and a copy that changed tells nothing; the packets alone leave what differs unchecked; the failures' codes" \
    || bad "versions audit: $(printf '%s' "$a" | tail -c 1500)"
  # tools/film/tracks.mjs, how bin/vh patch checks the tracks it puts back: a copy's sound is the film's own; the same bytes
  # a quarter second later, a sound encoded again, one changed in a span are not, each told as what it is
  if command -v node >/dev/null; then
    a=$(cd "$ROOT" && node --input-type=module -e '
      import { compareTracks, hashPackets } from "./tools/film/tracks.mjs";
      const p = process.argv[1], film = hashPackets(p + "/out/versions/v1/film.mp4", ["0:1"]);
      for (const c of ["copy", "moved", "reencoded", "sound_in_span"])
        console.log(c + ": " + compareTracks(film, hashPackets(p + "/cuts/" + c + ".mp4", ["0:1"]), ["sound track"]).join(" | "));' "$p" 2>&1)
    case "$a" in
      "copy: "$'\n'"moved: the sound track: every packet the film's bytes, but 0.2"[45]?*" s later"*"play out of step"$'\n'"reencoded: the sound track: "*"packets are not the film's bytes"*$'\n'"sound_in_span: the sound track: "*"packets are not the film's bytes (the first at 1."*)
        ok "patch's track check: a copy's sound is the film's own; the same bytes a quarter second later, a sound encoded again, one changed in a span are each told" ;;
      *) bad "tools/film/tracks.mjs: $(printf '%s' "$a" | tail -c 900)" ;;
    esac
  else skip "patch's track check" "needs node"; fi
  a=$(vh versions audit "$p" v1 v2 --span 1.4-1.6 2>&1); rc=$?
  case "$rc:$a" in
    0:"audit: v1 → v2 · asked 1.40–1.60 s (picture)"*"picture: unchanged (encoded again in parts): changed where asked"*"drawn again with the keyframes"*"sound: unchanged (exact), the same throughout"*"to look at: 1.33 s (picture), 1.60 s (picture)")
      ok "versions audit: bin/vh says what changed, where, and where to look" ;;
    *) bad "bin/vh versions audit (exit $rc): $(printf '%s' "$a" | tail -c 600)" ;;
  esac
  # bin/vh versions keep (last: it ends with a keeps record that cannot be read): added, listed, held against each cut, the
  # versions they hold kept from pruning, a full disk and bin/vh clean, ended, and the failures
  a=$(python3 "$ROOT/tools/ci/py/audit_checks/keeps_cases.py" "$p" </dev/null 2>&1)
  [ "$a" = ok ] && ok "versions keep: a span of picture or the sound as one version has it, with the person's words; audit holds each open keep against B (held, held_close, broken where it changed, unverified when it cannot tell); the version a keep holds stays through OVH_KEEP_VERSIONS=0 and bin/vh clean; ended keeps stay in the record and hold nothing; a record that cannot be read stops audit and pruning, not the listing" \
    || bad "versions keep: $(printf '%s' "$a" | tail -c 1500)"
  rm -rf "$t"
}
