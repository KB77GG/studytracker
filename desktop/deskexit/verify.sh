#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D45" && "$D45" == /Users/REVIEW_USER/Desktop/sage-path-deskpriority-20261230 ]]
[[ "$T45" == /Users/REVIEW_USER/.local/share/studytracker/sage-deskpriority-20261230 ]]
[[ -x "$P" && -x "$CHROME" && -d "$T45/work/tmp" ]]
# native.cjs validates the D44 variable and prefix. Keep its checks intact.
export D44="$D45" T44="$T45"
export TMPDIR="$(mktemp -d "$T45/work/tmp/verify-desksession.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
unit=desktop/deskexit
echo "D5.45 private run $TMPDIR"
if grep -Eq '  desktop/(deskexit|desksession|deskroutes)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m ruff check --no-cache "$unit"
"$P" -IB -m ruff format --check --no-cache "$unit"
for file in "$unit"/*.cjs "$unit"/*.js; do node --check "$file"; done
"$P" -IB "$unit/test_bridge.py" -v
node --experimental-vm-modules --test "$unit"/*.test.cjs
node --experimental-vm-modules "$unit/browser.cjs"
