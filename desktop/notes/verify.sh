#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D33" && -x "$P" && -x "$CHROME" && -d "$T33/work/tmp" ]]
export TMPDIR="$(mktemp -d "$T33/work/tmp/notes.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
"$P" -IB -m ruff check --no-cache desktop/{reader,shelf,find,catalog,paragraph,marks,contexts,notes}
"$P" -IB -m ruff format --check --no-cache desktop/{reader,shelf,find,catalog,paragraph,marks,contexts,notes}
for js in desktop/{reader/web/reader.js,shelf/web/shelf.js,marks/web/marks.js,contexts/web/contexts.js,notes/web/notes.js,notes/driver.cjs}; do node --check "$js"; done
if grep -Eq '  desktop/(reader|shelf|find|catalog|paragraph|marks|contexts|notes)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/notes -v
node desktop/notes/driver.cjs
