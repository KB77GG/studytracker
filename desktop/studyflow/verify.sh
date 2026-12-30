#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D41" && -x "$P" && -x "$CHROME" && -d "$T41/work/tmp" ]]
[[ "$D41" == /Users/REVIEW_USER/Desktop/sage-path-deskpriority-20261230 ]]
[[ "$T41" == /Users/REVIEW_USER/.local/share/studytracker/sage-deskpriority-20261230 ]]
export TMPDIR="$(mktemp -d "$T41/work/tmp/verify-studyflow.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
for file in desktop/studyflow/*.cjs; do node --check "$file"; done
if grep -Eq '  desktop/(taskcare|studyflow)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m ruff check --no-cache desktop/studyflow
"$P" -IB -m ruff format --check --no-cache desktop/studyflow
"$P" -IB -m unittest discover -s desktop/studyflow -v
node desktop/studyflow/driver.cjs
