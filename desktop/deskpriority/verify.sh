#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D46" && "$D46" == /Users/REVIEW_USER/Desktop/sage-path-deskpriority-20261230 ]]
[[ "$T46" == /Users/REVIEW_USER/.local/share/studytracker/sage-deskpriority-20261230 ]]
[[ -x "$P" && -x "$CHROME" && -d "$T46/work/tmp" ]]
export D44="$D46" T44="$T46"
export TMPDIR="$(mktemp -d "$T46/work/tmp/verify-desksession.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
unit=desktop/deskpriority
echo "D5.46 private run $TMPDIR"
if grep -Eq '  desktop/(deskpriority|deskexit|desksession|deskroutes)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m ruff check --no-cache "$unit"
"$P" -IB -m ruff format --check --no-cache "$unit"
for file in "$unit"/*.cjs "$unit"/*.js; do node --check "$file"; done
"$P" -IB "$unit/test_priority.py" -v
node --experimental-vm-modules --test "$unit"/*.test.cjs desktop/desksession/exam.test.cjs
node --experimental-vm-modules "$unit/browser.cjs"
