#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D30" && -x "$P" && -x "$CHROME" && -d "$T30/work/tmp" ]]
export TMPDIR="$(mktemp -d "$T30/work/tmp/paragraph.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
"$P" -IB -m ruff check --no-cache desktop/{paragraph,reader,shelf,catalog}
"$P" -IB -m ruff format --check --no-cache desktop/{paragraph,reader,shelf,catalog}
for file in desktop/{reader/web/reader.js,shelf/web/shelf.js,paragraph/driver.cjs}; do node --check "$file"; done
if grep -Eq '  desktop/(reader|shelf|find|catalog|paragraph)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/paragraph -v
node desktop/paragraph/driver.cjs
