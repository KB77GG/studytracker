#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D32" && -x "$P" && -x "$CHROME" && -d "$T32/work/tmp" ]]
export TMPDIR="$(mktemp -d "$T32/work/tmp/contexts.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
"$P" -IB -m ruff check --no-cache desktop/{reader,shelf,find,catalog,paragraph,marks,contexts}
"$P" -IB -m ruff format --check --no-cache desktop/{reader,shelf,find,catalog,paragraph,marks,contexts}
for js in desktop/{reader/web/reader.js,shelf/web/shelf.js,marks/web/marks.js,contexts/web/contexts.js,contexts/driver.cjs}; do node --check "$js"; done
if grep -Eq '  desktop/(reader|shelf|find|catalog|paragraph|marks|contexts)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/contexts -v
node desktop/contexts/driver.cjs
