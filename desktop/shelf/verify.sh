#!/bin/zsh
set -euo pipefail
umask 077
[[ "$PWD" == "$D27" && -x "$P" && -x "$CHROME" && -d "$T27/work/tmp" ]]
# Keep D5.26's own harness and its sandbox checks. Redirect its root and scratch space here.
D26="$D27" T26="$T27" zsh desktop/reader/verify.sh
export TMPDIR="$(mktemp -d "$T27/work/tmp/shelf.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
"$P" -IB -m ruff check --no-cache desktop/shelf
"$P" -IB -m ruff format --no-cache --check desktop/shelf
node --check desktop/shelf/web/shelf.js
node --check desktop/shelf/driver.cjs
if grep -q '  desktop/shelf/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/shelf -v
node desktop/shelf/driver.cjs
