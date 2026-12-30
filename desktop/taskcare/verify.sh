#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D40" && -x "$P" && -x "$CHROME" && -d "$T40/work/tmp" ]]
[[ "$D40" == /Users/REVIEW_USER/Desktop/sage-path-deskpriority-20261230 ]]
[[ "$T40" == /Users/REVIEW_USER/.local/share/studytracker/sage-deskpriority-20261230 ]]
export TMPDIR="$(mktemp -d "$T40/work/tmp/verify-taskcare.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
"$P" -IB -m ruff check --no-cache desktop/{reader,shelf,resume,taskresume,taskcare}
"$P" -IB -m ruff format --check --no-cache desktop/{reader,shelf,resume,taskresume,taskcare}
for file in desktop/{reader/web/reader.js,shelf/web/shelf.js,resume/web/resume.js,taskcare/web/taskcare.js,taskcare/driver.cjs}; do
  node --check "$file"
done
if grep -Eq '  desktop/(reader|shelf|find|catalog|paragraph|marks|contexts|notes|resume|retain|taskdesk|taskreview|taskresume|taskcare)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/taskcare -v
node desktop/taskcare/driver.cjs
