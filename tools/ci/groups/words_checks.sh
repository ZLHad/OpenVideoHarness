# shellcheck shell=bash

words_checks() {   # bin/vh words (tools/words.py): a report on a script's sentence shapes, never an edit. A made-up project
  # whose SCRIPT.md narration column hits each check on a known line; what is not one (是不是, 要不是, a colon before speech
  # or a quotation, two items with one 顿号, a possessive 的) stays quiet; the project's STYLE.md allows a check by its name
  # and one sentence by quoting it; audio/script.txt is read as spoken (@id, [direction], || English out); English text
  # gets no counts; exit 0 with hits, and nothing in the project is written
  local t
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX")
  if python3 "$ROOT/tools/ci/py/words_checks/script_words.py" "$t" "$VH_BASH" </dev/null
  then ok "words: each check on its line of a SCRIPT.md narration column (template rows, comments and a chapter's title row left out), what only looks like one quiet (labels, speech and quotation colons, names before 的); the narration column before the caption one, every table of a script, --col with spaces; STYLE.md's 允许的句式 allows by name (a note after a comma too) and by quoted sentence (only what lies inside it), an item it cannot read is said; audio/script.txt read as tts reads it (@speakers labels, @pronounce); English gets no counts; exit 0 with hits, nothing written; no text exits 1, a usage error 2"
  else bad "bin/vh words"; fi
  rm -rf "$t"
}
