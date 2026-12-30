#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D42" && -x "$P" && -x "$CHROME" && -d "$T42/work/tmp" ]]
[[ "$D42" == /Users/REVIEW_USER/Desktop/sage-path-deskpriority-20261230 ]]
[[ "$T42" == /Users/REVIEW_USER/.local/share/studytracker/sage-deskpriority-20261230 ]]
export TMPDIR="$(mktemp -d "$T42/work/tmp/verify-deskentry.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
for file in desktop/deskentry/*.cjs desktop/{deskentry,reader,resume,taskresume,taskreview}/web/*.js static/js/{desktop_desk_nav,desktop_tasks}.js; do
  node --check "$file"
done
if grep -Eq '  desktop/(deskentry|studyflow|taskcare)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m ruff check --no-cache desktop/deskentry
"$P" -IB -m ruff format --check --no-cache desktop/deskentry
"$P" -IB -m unittest discover -s desktop/deskentry -v
node desktop/deskentry/driver.cjs
