#!/usr/bin/env bash
# macOS, detached 5b7820ec checkout with locked desktop dependencies already present.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd -P)
test "$(uname -s)" = Darwin
test "$(git rev-parse HEAD)" = "$(git rev-parse '5b7820ec^{commit}')"
test -x desktop/node_modules/electron/dist/Electron.app/Contents/MacOS/Electron
: "${PRACTICE_PYTHON:?Set the absolute project Python interpreter}"
P=docs/reviews/student-practice-w6-20261218/d1-12
K=$(mktemp -d /private/tmp/sage-review5.XXXXXXXX)
trap 'rm -r -- "$K"' EXIT
cp "$here/prepmac.py" "$K/"
sed -e 's|here=$(cd .*|here="$PWD/'"$P"'/acceptance"|' -e 's|^root=$(mktemp .*|root=$(mktemp -d /private/tmp/sage-qa.XXXXXXXX)|' "$P/acceptance/run.sh" > "$K/launcher.sh"
"$PRACTICE_PYTHON" -IB "$K/prepmac.py"
case "${1:-replaced}" in
 replaced|lost|pausedexam|crossed|crossedwords) bash "$K/headless.sh" desk "${1:-replaced}" ;;
 units|web) bash "$K/launcher.sh" "$@" ;;
 *) exit 2 ;;
esac
