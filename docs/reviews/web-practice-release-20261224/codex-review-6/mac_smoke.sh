#!/usr/bin/env bash
# For a dedicated Mac checkout with the locked Electron dependencies installed.
# Runs isolated synthetic background checks only. No proof of a native close-button click.
set -eu -o pipefail
umask 077
test "$(uname -s)" = Darwin
test -x desktop/node_modules/electron/dist/Electron.app/Contents/MacOS/Electron
test "$(cat desktop/node_modules/electron/dist/version)" = '45.8.2'
: "${PRACTICE_PYTHON:?Use an absolute path to the project Python}"
D=docs/reviews/student-practice-w6-20261218/d1-12/acceptance
here=$(cd "$(dirname "$0")" && pwd -P)
K=$(mktemp -d /private/tmp/sage-review6.XXXXXXXX)
trap 'rm -r -- "$K"' EXIT
sed -e 's|here=$(cd .*|here="$PWD/'"$D"'"|' -e 's|^root=$(mktemp .*|root=$(mktemp -d /private/tmp/sage-qa.XXXXXXXX)|' "$D/run.sh" > "$K/launcher.sh"
"$PRACTICE_PYTHON" -IB "$here/mac_adapter.py" "$K"
unset D112_OUT D112_TREE D112_ELECTRON D112_CHROMIUM NODE_PATH
for scenario in replaced paused pausedexam crossed crossedwords; do
    bash "$K/headless.sh" desk "$scenario" > "$K/result"
    grep -E '^(LAB_OK |D112_CLEAN_EXIT)' "$K/result"
done
