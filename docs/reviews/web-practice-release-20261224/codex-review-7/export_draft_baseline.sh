#!/usr/bin/env bash
# Run in a checkout containing both refs. Extract to a new temporary directory.
set -euo pipefail
umask 077
out=${1:?new directory required}
mkdir "$out"
git archive f1160de9 -- api services models.py models_followup.py models_reading_study_tasks.py \
  models_task_planner.py practice_tables.py templates static/js static/css static/style.css \
  tests/exam_integrity_e2e_support.py tests/test_mock_exam_typing_browser.py \
  tests/test_mock_exam_last_seconds.py tests/test_mock_exam_arrivals.py \
  tests/arrival_race.py tests/test_mock_exam_paper_copy.py | tar -x -C "$out"
# c49fb3a9 allows the route fixture to use a disposable SQLite file instead of :memory:.
# Borrow its synthetic task and Chromium fixtures. Remove only the references to the new
# in-process ordering cache in setup/import as that service did not exist at f1160de9.
git archive c49fb3a9 -- tests/test_question_type_practice_routes.py \
  tests/test_question_type_draft_browser.py | tar -x -C "$out"
git show c49fb3a9:tests/test_question_type_drafts.py |
  sed '/^from services import question_type_drafts as drafts$/d; /drafts\._orders\.clear()/d' \
  > "$out/tests/test_question_type_drafts.py"
# Synthetic papers have no editorial corrections.
mkdir -p "$out/data/cambridge_content_corrections"
for subject in reading listening; do
    echo '{"tests":{}}' > "$out/data/cambridge_content_corrections/$subject.json"
done
