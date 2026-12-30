#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D31" && -x "$P" && -x "$CHROME" && -d "$T31/work/tmp" ]]
export TMPDIR="$(mktemp -d "$T31/work/tmp/marks.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
"$P" -IB -m ruff check --no-cache desktop/{reader,shelf,catalog,paragraph,marks}
"$P" -IB -m ruff format --check --no-cache desktop/{reader,shelf,catalog,paragraph,marks}
for file in desktop/{reader/web/reader.js,shelf/web/shelf.js,marks/web/marks.js,marks/driver.cjs}; do node --check "$file"; done
if grep -Eq '  desktop/(reader|shelf|find|catalog|paragraph|marks)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/marks -v
node desktop/marks/driver.cjs
