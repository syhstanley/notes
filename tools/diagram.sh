#!/usr/bin/env bash
# Build light + dark PNGs from a diagram source.
# usage: tools/diagram.sh docs/<topic>/images/<name>.src.html
set -euo pipefail
src="$1"
here="$(cd "$(dirname "$0")" && pwd)"
base="${src%.src.html}"
python3 "$here/make-dark.py" "$src"
node "$here/render-diagram.cjs" "$src" "$base.png"
node "$here/render-diagram.cjs" "$base-dark.src.html" "$base-dark.png"
