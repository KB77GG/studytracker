#!/bin/sh
set -eu
umask 077
D=$(cd "$(dirname "$0")" && pwd)
: "${P:?Set P to the absolute project Python interpreter path}"
test -x "$P"
K=$(mktemp -d "${TMPDIR:-/tmp}/duplicate-review.XXXXXXXX")
trap 'rm -r -- "$K"' EXIT
mkdir -p "$K/tree" "$K/tmp" "$K/home"
git archive 5b7820ec -- app.py models.py 'models_*.py' dictation_answers.py dictation_numeric.py practice_tables.py toefl_practice.py 'api/*.py' 'services/*.py' 'templates/*.html' 'static/js/*.js' 'static/css/*.css' 'tests/*.py' 'tests/*.js' 'data/cambridge_content_corrections/*.json' scripts/create_mock_exam_paper_tables.py scripts/create_exam_integrity_tables.py scripts/create_mock_exam_replacement_table.py scripts/check_listening_recordings.py docs/reviews/practice-web-batch1-20261126/run_tests.py > "$K/tree.tar"
tar -xf "$K/tree.tar" -C "$K/tree"
cp "$D/test_duplicate_probes.py" "$K/tree/tests/"
cd "$K/tree"
env -i PATH="$PATH" HOME="$K/home" TMPDIR="$K/tmp" PYTHONUTF8=1 "$P" -IB docs/reviews/practice-web-batch1-20261126/run_tests.py tests.test_duplicate_probes.DuplicateProbes
