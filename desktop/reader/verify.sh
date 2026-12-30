#!/bin/zsh
# Run from the isolated reader tree after sourcing env26.sh.
set -euo pipefail
umask 077
[[ "$PWD" == "$D26" && -x "$P" && -x "$CHROME" && -d "$T26/work/tmp" ]]
export TMPDIR="$(mktemp -d "$T26/work/tmp/run.XXXXXXXX")"
export HOME="$TMPDIR/home" CFFIXED_USER_HOME="$TMPDIR/home"
mkdir "$HOME"
"$P" -IB -m ruff check --no-cache desktop/reader
"$P" -IB -m ruff format --check --no-cache desktop/reader
node --check desktop/reader/web/reader.js
node --check desktop/reader/driver.cjs
if grep -q '  desktop/reader/' desktop/lab/export.sha256; then exit 1; fi
"$P" -IB -m unittest discover -s desktop/reader -v
node desktop/reader/driver.cjs
print "Local captures $TMPDIR/{zh,en}-{1440,390,320}.png and $TMPDIR/long.png"
