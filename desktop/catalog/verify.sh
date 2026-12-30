#!/bin/zsh
# Source env29.sh and run from the isolated D5.29 root only.
set -euo pipefail
umask 077
[[ "$PWD" == "$D29" && -x "$P" && -x "$CHROME" && -d "$T29/work/tmp" ]]
export TMPDIR="$(mktemp -d "$T29/work/tmp/catalog.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
"$P" -IB -m ruff check --no-cache desktop/{reader,shelf,find,catalog}
"$P" -IB -m ruff format --no-cache --check desktop/{reader,shelf,find,catalog}
for js in desktop/{reader/web/reader.js,shelf/web/shelf.js,catalog/driver.cjs}; do node --check "$js"; done
if grep -Eq '  desktop/(reader|shelf|find|catalog)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/catalog -v
node desktop/catalog/driver.cjs
