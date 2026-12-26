#!/usr/bin/env bash
# Browser on a local intercepted origin, talking to a child test client over stdin only.
set -eu -o pipefail
umask 077
D=$(cd "$(dirname "$0")" && pwd -P)
: "${PRACTICE_PYTHON:?Absolute project Python path}"
: "${PW:?Absolute path to an existing playwright package directory}"
: "${CHROME:?Absolute path to a Chrome for Testing executable}"
test -x "$PRACTICE_PYTHON" && test -x "$CHROME" && test -d "$PW" || exit 2
K=$(mktemp -d "${TMPDIR:-/tmp}/draft-review6.XXXXXXXX")
K=$(cd "$K" && pwd -P)
trap 'rm -r -- "$K"' EXIT
mkdir -p "$K/tree/old" "$K/tmp" "$K/home"
ref=${2:-2f389aa2}
case "$1" in
  order) old=f1160de9; cases="order" ;;
  legacy) old=675e9426; cases="keep current restore edit" ;;
  *) echo 'usage: bash drafts.sh {order|legacy} [commit]' >&2; exit 2 ;;
esac
git archive "$ref" -- app.py models.py 'models_*.py' dictation_answers.py dictation_numeric.py practice_tables.py toefl_practice.py 'api/*.py' 'services/*.py' 'templates/*.html' 'static/js/*.js' 'static/css/*.css' 'tests/*.py' 'tests/*.js' scripts/create_mock_exam_paper_tables.py scripts/create_exam_integrity_tables.py docs/reviews/practice-web-batch1-20261126/run_tests.py | tar -xf - -C "$K/tree"
git archive "$old" templates static/js static/css | tar -xf - -C "$K/tree/old"
cp "$D/bridge.py" "$K/tree/tests/test_migration.py"
cd "$K/tree"
mkdir -p data/cambridge_content_corrections
for name in listening reading listening_answers; do
  echo '{"tests":{}}' > "data/cambridge_content_corrections/$name.json"
done
rc=0
for subject in listening reading; do
  for action in $cases; do
    env -i PATH="$PATH" HOME="$K/home" TMPDIR="$K/tmp" PYTHONUTF8=1 PW="$PW" CHROME="$CHROME" PY="$PRACTICE_PYTHON" SUBJECT="$subject" CONTROL="$action" node "$D/drafts.cjs" || rc=1
  done
done
exit "$rc"
