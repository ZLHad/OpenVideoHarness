# shellcheck shell=bash

hf_checks() {   # bin/vh hf (tools/hf.py): HyperFrames' registry at the pin's tag, from a synthetic registry recorded under
  # the tag v0.0.0-ci (tools/assets/fixtures/hf-registry; HYPERFRAMES_VERSION points the tool there), no network
  local t p F a b c rc rc2 rc3
  t=$(mktemp -d "${TMPDIR:-/tmp}/vh-ci.XXXXXX"); F="$ROOT/tools/assets/fixtures/hf-registry"
  a=$(HYPERFRAMES_VERSION=0.0.0-ci vh hf catalog --offline "$F" --json 2>/dev/null); rc=$?
  b=$(HYPERFRAMES_VERSION=0.0.0-ci vh hf catalog grain --offline "$F" 2>&1); c=$(HYPERFRAMES_VERSION=0.0.0-ci vh hf catalog --tag texture --type component --offline "$F" 2>&1)
  if [ $rc = 0 ] && python3 -c 'import json,sys; d=json.loads(sys.argv[1]); n=sorted(i["name"] for i in d["items"]); sys.exit(0 if n==["cdn-test","grain-test","title-test"] and d["registry"].endswith("/v0.0.0-ci/registry") and d["pin"]=="0.0.0-ci" else 1)' "$a" \
     && case "$b" in *"title-test"*"grain-test"*"2 of 3"*) true ;; *) false ;; esac \
     && case "$c" in *"cdn-test"*"grain-test"*"2 of 3"*) ! printf '%s' "$c" | grep -q title-test ;; *) false ;; esac
  then ok "hf catalog: the registry at the pin's tag, examples left out; words, --tag and --type filter; --json"
  else bad "hf catalog: $a | $b | $c"; fi
  # the registry read: an item that answers 429 is read once more, then the read is cut short with what it had kept;
  # the next read takes only the rest (a stand-in opener, no network, no pause)
  if a=$(python3 "$ROOT/tools/ci/py/hf_checks/catalog_read_429.py" "$t/cache" </dev/null 2>&1); then ok "hf catalog's read: a 429 is tried once more, a read cut short keeps what it read and the next one reads only the rest"
  else bad "hf registry read with a 429: $a"; fi
  # add: dependencies first, hyperframes.json pointed at the tag, the files on the ledger with the item's licence (the
  # repository's Apache-2.0 when it names none), the scan's warnings; a file from elsewhere with no licence is unknown
  p="$t/p"; mkdir -p "$p"; printf '# BRIEF\n' > "$p/BRIEF.md"; printf '<!doctype html><div data-composition-id="main"></div>\n' > "$p/index.html"
  printf '{"registry": "https://raw.githubusercontent.com/heygen-com/hyperframes/main/registry"}\n' > "$p/hyperframes.json"
  a=$(HYPERFRAMES_VERSION=0.0.0-ci vh hf add "$p" title-test --offline "$F" --json 2>/dev/null); rc=$?
  if [ $rc = 0 ] && python3 "$ROOT/tools/ci/py/hf_checks/hf_add_offline.py" "$p" "$a" </dev/null
  then ok "hf add --offline: its dependency first, hyperframes.json pinned to the tag, each file on the ledger (MIT, or the repository's Apache-2.0, said to be presumed), the clock and network lines warned and noted on the file's record"
  else bad "hf add --offline (exit $rc): $a"; fi
  a=$(HYPERFRAMES_VERSION=0.0.0-ci vh hf add "$p" cdn-test --offline "$F" 2>&1); rc=$?
  b=$(vh assets check "$p" 2>&1); rc2=$?
  case "$rc:$rc2:$a:$b" in 0:1:*"assets/noise.png  unknown"*:*"noise"*"unknown"*) ok "hf add: a file the item fetches from elsewhere, with no licence named, is unknown on the ledger; assets check (strict) fails on it" ;;
    *) bad "hf add of a file from elsewhere ($rc, $rc2): $a | $b" ;; esac
  printf '<!-- edited -->\n' >> "$p/compositions/components/grain-test.html"
  a=$(HYPERFRAMES_VERSION=0.0.0-ci vh hf add "$p" grain-test --offline "$F" 2>&1); rc=$?
  b=$(HYPERFRAMES_VERSION=0.0.0-ci vh hf add "$p" grain-test --offline "$F" --force 2>&1); rc2=$?
  if [ "$rc:$rc2" = "0:0" ] && grep -q edited <<<"$a" && ! grep -q edited "$p/compositions/components/grain-test.html" && python3 "$ROOT/tools/ci/py/hf_checks/hf_add_edited.py" "$p" </dev/null
  then ok "hf add keeps a file edited since it was installed; --force writes it again and updates its record"
  else bad "hf add over an edited file ($rc, $rc2): $a | $b"; fi
  a=$(HYPERFRAMES_VERSION=0.0.0-ci vh hf add "$p" demo-test --offline "$F" 2>&1); rc=$?
  b=$(HYPERFRAMES_VERSION=0.0.0-ci vh hf add "$p" no-such --offline "$F" 2>&1); rc2=$?
  c=$(HYPERFRAMES_VERSION=0.0.0-ci vh hf add "$p" title-test --offline "$F" --vars '{"a": 1}' 2>&1); rc3=$?
  case "$rc:$rc2:$rc3:$a:$b" in 2:2:2:*"an example"*:*"no 'no-such'"*) ok "hf add: an example, a name the registry lacks and --vars offline are usage errors (exit 2)" ;;
    *) bad "hf add refusals ($rc, $rc2, $rc3): $a | $b | $c" ;; esac
  # online, HyperFrames' own add runs: its --json read (a stand-in prints what 0.8.202 prints), its files recorded
  mkdir -p "$p/node_modules/.bin" "$p/node_modules/hyperframes"
  cat > "$p/node_modules/.bin/hyperframes" <<'SH'
#!/bin/sh
mkdir -p compositions/components && printf '<div id="x"></div>\n' > compositions/components/stand-in.html
printf '{"ok":true,"name":"grain-test","type":"hyperframes:component","written":["%s/compositions/components/stand-in.html"],"preserved":[],"installed":["grain-test"],"snippet":"<!-- paste -->","warnings":["a warning of its own"]}\n' "$PWD"
SH
  chmod +x "$p/node_modules/.bin/hyperframes"
  if a=$(cd "$ROOT/tools" && PYTHONPATH="$ROOT/tools" python3 "$ROOT/tools/ci/py/hf_checks/hf_add_online.py" "$p" "$F" </dev/null); then ok "hf add online: HyperFrames' own add runs in the project (its own CLI), its --json is read and what it wrote goes on the ledger"
  else bad "hf add online with a stand-in CLI: $a"; fi
  rm -rf "$t"
}
