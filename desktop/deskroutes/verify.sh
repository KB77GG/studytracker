#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D43" && -x "$P" && -x "$CHROME" && -d "$T43/work/tmp" ]]
[[ "$D43" == /Users/REVIEW_USER/Desktop/sage-path-deskpriority-20261230 ]]
[[ "$T43" == /Users/REVIEW_USER/.local/share/studytracker/sage-deskpriority-20261230 ]]
export TMPDIR="$(mktemp -d "$T43/work/tmp/verify-deskroutes.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
for file in desktop/deskroutes/*.cjs desktop/deskroutes/web/*.js desktop/deskentry/web/deskentry.js; do
  node --check "$file"
done
if grep -Eq '  desktop/(deskroutes|deskentry|studyflow|taskcare)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m ruff check --no-cache desktop/deskroutes
"$P" -IB -m ruff format --check --no-cache desktop/deskroutes
"$P" -IB -m unittest discover -s desktop/deskroutes -v
node desktop/deskroutes/driver.cjs
