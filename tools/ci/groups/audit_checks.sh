# shellcheck shell=bash

audit_checks() {   # bin/vh versions audit on cuts made the way patch makes them, with ffmpeg alone: the frames asked for, those drawn
  # again to the keyframes, the rest, also when B was saved as another file; sound the same packet for packet, encoded again,
  # moved, gone, changed in or beside a span, channels swapped, 40 ms short, another track played first; a picture shown
  # turned, tagged otherwise, at uneven times; a timeline that differs; revisions made as a client makes them, and ones that
  # name a version, that changed, that say they are another; the packets alone; the failures; and the lines a person reads.
  # Then bin/vh versions keep on the same cuts
  local t p a rc
  if ! command -v ffmpeg >/dev/null || ! command -v ffprobe >/dev/null; then skip "bin/vh versions audit" "needs ffmpeg and ffprobe"; return; fi
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); t=$(cd "$t" && pwd)
  if ! p=$(python3 "$ROOT/tools/ci/py/audit_checks/make_cuts.py" "$t" </dev/null 2>&1); then
    bad "versions audit: making the cuts: $(printf '%s' "$p" | tail -c 600)"; rm -rf "$t"; return
  fi
  a=$(python3 "$ROOT/tools/ci/py/audit_checks/audit_cases.py" "$p" </dev/null 2>&1)
  [ "$a" = ok ] && ok "versions audit: a patch's frames changed where asked, the rest of their GOP close and beside it (saved over the film or as another file), the GOPs around proven by their packets, the sound packet for packet; a frame beside that changed differs; sound changed in the span is outside unless sound was asked, and what the codec carries past it is beside, unverified; each channel told (swapped differs), the end only one has gone, a change before the span outside; another sound track played first is compared, one after is unverified; a picture turned or tagged otherwise is not unchanged, uneven frame times unverified; encoded again is close, moved is told to the ms, gone is gone; a longer cut is not compared second by second; a revision's copies are their versions by their bytes or the versions they name, a copy whose bytes or time changed tells nothing, a record that says it is another is refused; the packets alone leave what differs unchecked; the failures' codes" \
    || bad "versions audit: $(printf '%s' "$a" | tail -c 1500)"
  [ -f "$p/cuts/turned.mp4" ] || skip "versions audit: a picture turned by its display matrix" "this ffmpeg cannot set one (-display_rotation)"
  # tools/film/tracks.mjs, how bin/vh patch checks the tracks it puts back: a copy's sound is the film's own; the same bytes
  # a quarter second later, a sound encoded again, one changed in a span are not, each told as what it is
  if command -v node >/dev/null; then
    a=$(cd "$ROOT" && node --input-type=module -e '
      import { compareTracks, hashPackets } from "./tools/film/tracks.mjs";
      const p = process.argv[1], film = hashPackets(p + "/out/versions/v1/film.mp4", ["0:1"]);
      for (const c of ["copy", "moved", "reencoded", "sound_in_span"])
        console.log(c + ": " + compareTracks(film, hashPackets(p + "/cuts/" + c + ".mp4", ["0:1"]), ["sound track"]).join(" | "));' "$p" 2>&1)
    case "$a" in
      "copy: "$'\n'"moved: the sound track: every packet the film's bytes, but 0.2"[45]?*" s later"*"play out of step"$'\n'"reencoded: the sound track: "*"packets are not the film's bytes"*$'\n'"sound_in_span: the sound track: "*"packets are not the film's bytes"*)
        ok "patch's track check: a copy's sound is the film's own; the same bytes a quarter second later, a sound encoded again, one changed in a span are each told" ;;
      *) bad "tools/film/tracks.mjs: $(printf '%s' "$a" | tail -c 900)" ;;
    esac
  else skip "patch's track check" "needs node"; fi
  a=$(vh versions audit "$p" v1 v2 --span 1.4-1.6 2>&1); rc=$?
  case "$rc:$a" in
    0:"audit: v1 → v2 · asked 1.40–1.60 s (picture)"*"picture: unchanged (small differences in parts): changed where asked"*"drawn again with the keyframes"*"sound: unchanged (exact), the same throughout"*"to look at: 1.33 s (picture), 1.60 s (picture)")
      ok "versions audit: bin/vh says what changed, where, and where to look" ;;
    *) bad "bin/vh versions audit (exit $rc): $(printf '%s' "$a" | tail -c 600)" ;;
  esac
  # bin/vh versions keep (last: it ends with a keeps record that cannot be read): added, listed, held against each cut, the
  # versions they hold kept from pruning, a full disk and bin/vh clean, ended, and the failures
  a=$(python3 "$ROOT/tools/ci/py/audit_checks/keeps_cases.py" "$p" </dev/null 2>&1)
  [ "$a" = ok ] && ok "versions keep: a span of picture or the sound as one version has it, with the person's words; audit holds each open keep of the film against B (held, held_close, broken where it changed, unverified when it cannot tell), a patch saved as another file and a review's copies too, and says when which keeps hold cannot be told; the version a keep holds stays through OVH_KEEP_VERSIONS=0 and bin/vh clean, the current film beside another final too; round-over does not end a keep for the film; ended keeps stay in the record and hold nothing; a record that is not whole stops add, end, patch, pruning and clean, and audit says it cannot tell" \
    || bad "versions keep: $(printf '%s' "$a" | tail -c 1500)"
  rm -rf "$t"
}
