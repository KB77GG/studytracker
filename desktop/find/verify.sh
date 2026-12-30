#!/bin/zsh
# Run from the isolated D5.28 worktree after sourcing env28.sh.
set -euo pipefail
umask 077
[[ "$PWD" == "$D28" && -x "$P" && -x "$CHROME" && -d "$T28/work/tmp" ]]
export TMPDIR="$(mktemp -d "$T28/work/tmp/find.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
"$P" -IB -m ruff check --no-cache desktop/{reader,shelf,find}
"$P" -IB -m ruff format --no-cache --check desktop/{reader,shelf,find}
for js in desktop/{reader/web/reader.js,shelf/web/shelf.js,find/driver.cjs}; do node --check "$js"; done
if grep -Eq '  desktop/(reader|shelf|find)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/find -v
node desktop/find/driver.cjs
