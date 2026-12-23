#!/bin/sh
set -eu
umask 077
D=$(cd "$(dirname "$0")" && pwd)
: "${P:?Set P to the absolute Python interpreter path}"
: "${PW:?Set PW to the absolute local playwright package directory}"
: "${CHROME:?Set CHROME to the absolute Chrome for Testing binary path}"
test -x "$P"
test -x "$CHROME"
test -d "$PW"
K=$(mktemp -d "${TMPDIR:-/tmp}/mock-review.XXXXXXXX")
trap 'rm -r -- "$K"' EXIT
mkdir -p "$K/tree" "$K/tmp" "$K/home"
git archive 675e9426 -- app.py models.py 'models_*.py' dictation_answers.py dictation_numeric.py practice_tables.py toefl_practice.py 'api/*.py' 'services/*.py' 'templates/*.html' 'static/js/*.js' 'static/css/*.css' 'tests/*.py' 'tests/*.js' 'data/cambridge_content_corrections/*.json' scripts/create_exam_integrity_tables.py docs/reviews/practice-web-batch1-20261126/run_tests.py > "$K/tree.tar"
tar -xf "$K/tree.tar" -C "$K/tree"
git show c03a0c42:tests/exam_integrity_e2e_support.py > "$K/tree/tests/exam_integrity_e2e_support.py"
cp "$D/test_live_clock.py" "$K/tree/tests/"
cd "$K/tree"
for control in '' 1; do
  env -i PATH="$PATH" HOME="$K/home" TMPDIR="$K/tmp" PYTHONUTF8=1 PW="$PW" CHROME="$CHROME" PY="$P" CONTROL="$control" node "$D/headless.cjs"
done
