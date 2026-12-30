#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D34" && -x "$P" && -x "$CHROME" && -d "$T34/work/tmp" ]]
export TMPDIR="$(mktemp -d "$T34/work/tmp/resume.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
"$P" -IB -m ruff check --no-cache desktop/{reader,shelf,resume}
"$P" -IB -m ruff format --check --no-cache desktop/{reader,shelf,resume}
for file in desktop/{reader/web/reader.js,shelf/web/shelf.js,resume/web/resume.js,resume/driver.cjs}; do
  node --check "$file"
done
if grep -Eq '  desktop/(reader|shelf|find|catalog|paragraph|marks|contexts|notes|resume)/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/resume -v
node desktop/resume/driver.cjs
