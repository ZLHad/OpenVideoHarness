#!/bin/sh
ROOT=$(CDPATH='' cd "$(dirname "$0")/../.." && pwd) || exit 1
exec python3 "$ROOT/tools/swatch_render.py" "$@"
