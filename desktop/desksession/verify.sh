#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D44" && "$D44" == /Users/REVIEW_USER/Desktop/sage-path-deskpriority-20261230 ]]
[[ "$T44" == /Users/REVIEW_USER/.local/share/studytracker/sage-deskpriority-20261230 ]]
[[ -x "$P" && -x "$CHROME" && -d "$T44/work/tmp" ]]
export TMPDIR="$(mktemp -d "$T44/work/tmp/verify-desksession.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
unit=desktop/desksession
echo "Private run $TMPDIR"
if grep -Eq '  desktop/(desksession|deskroutes)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m ruff check --no-cache "$unit"
"$P" -IB -m ruff format --check --no-cache "$unit"
for file in "$unit"/*.cjs; do node --check "$file"; done
"$P" -IB "$unit/test_channel.py" -v
"$P" -IB "$unit/test_rehearsal.py" -v
node --experimental-vm-modules --test "$unit"/*.test.cjs
# The inherited D43 driver verifies this prefix and its own D43/T43 variable names.
export TMPDIR="$(mktemp -d "$T44/work/tmp/verify-deskroutes.d44.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
D43="$D44" T43="$T44" node --experimental-vm-modules "$unit/browser.cjs"
