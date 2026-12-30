#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D38" && -x "$P" && -x "$CHROME" && -d "$T38/work/tmp" ]]
[[ "$D38" == /Users/REVIEW_USER/Desktop/sage-path-deskpriority-20261230 ]]
[[ "$T38" == /Users/REVIEW_USER/.local/share/studytracker/sage-deskpriority-20261230 ]]
export TMPDIR="$(mktemp -d "$T38/work/tmp/verify-taskresume.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
"$P" -IB -m ruff check --no-cache desktop/{reader,shelf,marks,contexts,resume,retain,notes,taskdesk,taskreview,taskresume}
"$P" -IB -m ruff format --check --no-cache desktop/{reader,shelf,marks,contexts,resume,retain,notes,taskdesk,taskreview,taskresume}
for file in desktop/{reader/web/reader.js,shelf/web/shelf.js,taskresume/web/taskresume.js,taskresume/driver.cjs}; do
  node --check "$file"
done
if grep -Eq '  desktop/(reader|shelf|find|catalog|paragraph|marks|contexts|notes|resume|retain|taskdesk|taskreview|taskresume)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/taskresume -v
node desktop/taskresume/driver.cjs
