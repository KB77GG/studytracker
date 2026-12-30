#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D36" && -x "$P" && -x "$CHROME" && -d "$T36/work/tmp" ]]
[[ "$T36" == /Users/REVIEW_USER/.local/share/studytracker/sage-deskpriority-20261230 ]]
export TMPDIR="$(mktemp -d "$T36/work/tmp/verify-taskdesk.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
"$P" -IB -m ruff check --no-cache desktop/{reader,shelf,marks,contexts,resume,retain,notes,taskdesk}
"$P" -IB -m ruff format --check --no-cache desktop/{reader,shelf,marks,contexts,resume,retain,notes,taskdesk}
for file in desktop/{reader/web/reader.js,shelf/web/shelf.js,resume/web/resume.js,retain/web/retain.js,taskdesk/web/taskdesk.js,taskdesk/driver.cjs}; do
  node --check "$file"
done
if grep -Eq '  desktop/(reader|shelf|find|catalog|paragraph|marks|contexts|notes|resume|retain|taskdesk)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/taskdesk -v
node desktop/taskdesk/driver.cjs
