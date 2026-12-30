#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D37" && -x "$P" && -x "$CHROME" && -d "$T37/work/tmp" ]]
[[ "$D37" == /Users/REVIEW_USER/Desktop/sage-path-deskpriority-20261230 ]]
[[ "$T37" == /Users/REVIEW_USER/.local/share/studytracker/sage-deskpriority-20261230 ]]
export TMPDIR="$(mktemp -d "$T37/work/tmp/verify-taskreview.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
"$P" -IB -m ruff check --no-cache desktop/{reader,shelf,marks,contexts,resume,retain,notes,taskdesk,taskreview}
"$P" -IB -m ruff format --check --no-cache desktop/{reader,shelf,marks,contexts,resume,retain,notes,taskdesk,taskreview}
for file in desktop/{reader/web/reader.js,shelf/web/shelf.js,taskreview/web/taskreview.js,taskreview/driver.cjs}; do
  node --check "$file"
done
if grep -Eq '  desktop/(reader|shelf|find|catalog|paragraph|marks|contexts|notes|resume|retain|taskdesk|taskreview)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/taskreview -v
node desktop/taskreview/driver.cjs
